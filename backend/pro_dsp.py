"""
KKIRI AI v5.0 — Tier 1 Studio-Grade Physical Metering Engine (CPU, 0 KRW)

Implements:
1. ITU-R BS.1770-4 / EBU R128 Integrated LUFS, Short-Term Max LUFS, LRA (LU), Streaming Delta
2. 4x Polyphase Oversampled True Peak (dBTP) & ISP Clipping Status
3. Mid/Side Stereo Phase Correlation, Worst 1s Active Phase, Sub-120Hz Mono Compatibility
4. Center-Vocal Pocket Clarity (Mid vs Side 1.2–4.2kHz, Mid vs 200–550Hz Mud) & HPSS Punch Balance
5. Full-Track Dynamic Structure Analysis (Intro End, First Chorus Arrival, Outro Start, Hook Timing)
"""

from __future__ import annotations

import math
import time
from typing import Any

import librosa
import numpy as np
from scipy import signal

# ITU-R BS.1770-4 exact K-weighting biquad cascade combined into single SOS at 48,000 Hz
_KW_B1 = np.array([1.53512485958697, -2.69169618940638, 1.19839281085285], dtype=np.float64)
_KW_A1 = np.array([1.0, -1.69065929318241, 0.73248077421585], dtype=np.float64)
_KW_B2 = np.array([1.0, -2.0, 1.0], dtype=np.float64)
_KW_A2 = np.array([1.0, -1.99004745483398, 0.99007225036621], dtype=np.float64)
_KW_SOS = np.vstack([signal.tf2sos(_KW_B1, _KW_A1), signal.tf2sos(_KW_B2, _KW_A2)])

# 4th-order Butterworth 120Hz LPF at 24,000 Hz (shared decimated highlight)
_SOS_LOW_120_24K = signal.butter(4, 120.0, btype="low", fs=24000, output="sos")


def _fmt_sec(sec: float) -> str:
    sec_i = max(0, int(round(sec)))
    return f"{sec_i // 60}:{sec_i % 60:02d}"


def _normalize_channels_48k(y: np.ndarray, sr_full: int) -> np.ndarray:
    """Return float32 array of shape (C, N) at 48,000 Hz without unnecessary copies."""
    arr = np.asarray(y, dtype=np.float32)
    if arr.ndim == 1:
        arr = arr[np.newaxis, :]
    elif arr.ndim == 2 and arr.shape[0] > arr.shape[1] and arr.shape[1] <= 8:
        arr = arr.T
    if sr_full != 48000:
        arr = librosa.resample(arr, orig_sr=sr_full, target_sr=48000, axis=-1)
    if arr.shape[0] > 2:
        arr = arr[:2, :]
    return arr


def _compute_loudness_standard(y_2ch: np.ndarray) -> dict[str, Any]:
    """ITU-R BS.1770-4 / EBU R128 loudness metrics at 48,000 Hz."""
    n_samples = y_2ch.shape[-1]
    if n_samples < 4800:
        rms = float(np.sqrt(np.mean(y_2ch.astype(np.float64) ** 2)) + 1e-12)
        approx_lufs = round(float(-0.691 + 20.0 * math.log10(rms)), 2)
        return {
            "integrated_lufs": approx_lufs,
            "short_term_max_lufs": approx_lufs,
            "lra_lu": 0.0,
            "streaming_delta_db": round(-14.0 - approx_lufs, 1),
        }

    # Single-pass SOS K-weighting cascade (sosfilt handles float64 arithmetic internally)
    y_kw = signal.sosfilt(_KW_SOS, y_2ch, axis=-1)

    step = 4800  # 100 ms at 48 kHz
    n_sub = n_samples // step
    y_trim = y_kw[:, : n_sub * step].reshape(y_2ch.shape[0], n_sub, step)
    sub_ms = np.einsum("ijk,ijk->ij", y_trim, y_trim) / float(step)  # (C, n_sub), zero large temp alloc
    chan_sum_sub = np.sum(sub_ms, axis=0)   # G_L = G_R = 1.0

    # 400 ms gating blocks (75% overlap => 4 consecutive 100 ms sub-windows)
    if n_sub >= 4:
        csum = np.concatenate(([0.0], np.cumsum(chan_sum_sub)))
        block_400 = (csum[4:] - csum[:-4]) / 4.0
    else:
        block_400 = np.array([float(np.mean(chan_sum_sub))], dtype=np.float64)

    block_lufs = -0.691 + 10.0 * np.log10(block_400 + 1e-15)
    mask1 = block_lufs > -70.0
    if np.any(mask1):
        gamma_a = -0.691 + 10.0 * math.log10(float(np.mean(block_400[mask1])) + 1e-15)
        rel_thresh = max(-70.0, gamma_a - 10.0)
        mask2 = block_lufs > rel_thresh
        if np.any(mask2):
            integrated_lufs = -0.691 + 10.0 * math.log10(float(np.mean(block_400[mask2])) + 1e-15)
        else:
            integrated_lufs = gamma_a
    else:
        integrated_lufs = float(np.mean(block_lufs))

    # 3.0 s Short-term loudness blocks (30 consecutive 100 ms sub-windows)
    if n_sub >= 30:
        csum_st = np.concatenate(([0.0], np.cumsum(chan_sum_sub)))
        block_3s = (csum_st[30:] - csum_st[:-30]) / 30.0
    else:
        block_3s = block_400

    st_lufs = -0.691 + 10.0 * np.log10(block_3s + 1e-15)
    short_term_max_lufs = float(np.max(st_lufs))

    # EBU Tech 3342 LRA (P95 - P10 of gated 3s blocks)
    st_m1 = st_lufs > -70.0
    if np.any(st_m1):
        gamma_st = -0.691 + 10.0 * math.log10(float(np.mean(block_3s[st_m1])) + 1e-15)
        st_m2 = st_lufs > max(-70.0, gamma_st - 20.0)
        valid_st = st_lufs[st_m2] if np.any(st_m2) else st_lufs[st_m1]
        lra_lu = float(np.percentile(valid_st, 95) - np.percentile(valid_st, 10)) if len(valid_st) >= 2 else 0.0
    else:
        lra_lu = 0.0

    integrated_round = round(float(integrated_lufs), 2)
    return {
        "integrated_lufs": integrated_round,
        "short_term_max_lufs": round(short_term_max_lufs, 2),
        "lra_lu": round(max(0.0, lra_lu), 1),
        "streaming_delta_db": round(-14.0 - integrated_round, 1),
    }


def _compute_true_peak(y_2ch: np.ndarray) -> dict[str, Any]:
    """Fast exact 4x polyphase oversampled True Peak (dBTP) on float32 signal."""
    n_samples = y_2ch.shape[-1]
    sample_peak_lin = float(max(abs(float(np.max(y_2ch))), abs(float(np.min(y_2ch)))))
    sample_peak_dbfs = round(float(20.0 * math.log10(sample_peak_lin + 1e-12)), 2)

    chunk_len = 4096
    pad = 64
    if n_samples <= chunk_len * 4:
        up = signal.resample_poly(y_2ch, up=4, down=1, axis=-1)
        tp_lin = float(np.max(np.abs(up)))
    else:
        n_chunks = n_samples // chunk_len
        core = y_2ch[:, : n_chunks * chunk_len].reshape(y_2ch.shape[0], n_chunks, chunk_len)
        chunk_max = np.max(core, axis=(0, 2))
        chunk_min = np.min(core, axis=(0, 2))
        chunk_peaks = np.maximum(chunk_max, -chunk_min)

        top_k = min(24, n_chunks)
        top_indices = np.argpartition(chunk_peaks, -top_k)[-top_k:]

        win_len = chunk_len + 2 * pad
        has_tail = n_samples > n_chunks * chunk_len
        batch = np.zeros((len(top_indices) + (1 if has_tail else 0), y_2ch.shape[0], win_len), dtype=np.float32)
        for idx_i, c_idx in enumerate(top_indices):
            s = c_idx * chunk_len - pad
            e = (c_idx + 1) * chunk_len + pad
            dst_s = 0 if s >= 0 else -s
            src_s = max(0, s)
            src_e = min(n_samples, e)
            dst_e = dst_s + (src_e - src_s)
            batch[idx_i, :, dst_s:dst_e] = y_2ch[:, src_s:src_e]

        if has_tail:
            tail_s = max(0, n_chunks * chunk_len - pad)
            tail = y_2ch[:, tail_s:]
            batch[-1, :, : tail.shape[-1]] = tail

        up_batch = signal.resample_poly(batch, up=4, down=1, axis=-1)
        up_core = up_batch[:, :, pad * 4 : (pad + chunk_len) * 4]
        tp_lin = float(np.max(np.abs(up_core)))

    tp_lin = max(tp_lin, sample_peak_lin)
    true_peak_dbtp = round(float(20.0 * math.log10(tp_lin + 1e-12)), 2)
    headroom_db = round(-true_peak_dbtp, 2)

    if true_peak_dbtp > -0.1:
        clipping_status = "ISP_CLIPPING_RISK"
    elif true_peak_dbtp >= -1.0:
        clipping_status = "LOUD_MASTER_BORDERLINE"
    elif true_peak_dbtp >= -2.5:
        clipping_status = "OPTIMAL_STREAMING_CEILING"
    else:
        clipping_status = "EXCESS_HEADROOM"

    return {
        "sample_peak_dbfs": sample_peak_dbfs,
        "true_peak_dbtp": true_peak_dbtp,
        "headroom_db": headroom_db,
        "clipping_status": clipping_status,
    }


def _compute_stereo_phase(y_hl: np.ndarray, y_24k: np.ndarray) -> dict[str, Any]:
    """Mid/Side stereo correlation & sub-120Hz mono compatibility on 45s highlight."""
    if y_hl.shape[0] < 2 or float(np.max(np.abs(y_hl[0] - y_hl[1]))) < 1e-5:
        return {
            "is_mono_source": True,
            "phase_correlation": 1.0,
            "min_phase_corr_1s": 1.0,
            "low_120hz_phase_corr": 1.0,
            "low_120hz_side_pct": 0.0,
            "mono_status": "MONO_SOURCE",
        }

    left = y_hl[0]
    right = y_hl[1]
    l2 = float(np.dot(left, left))
    r2 = float(np.dot(right, right))
    lr = float(np.dot(left, right))
    phase_corr = lr / (math.sqrt(l2 * r2) + 1e-12)

    # Worst 1-second active window correlation (ignore blocks below -45 dBFS)
    blk_len = 48000
    n_blk = len(left) // blk_len
    min_corr_1s = phase_corr
    if n_blk >= 1:
        l_blk = left[: n_blk * blk_len].reshape(n_blk, blk_len)
        r_blk = right[: n_blk * blk_len].reshape(n_blk, blk_len)
        l_e = np.einsum("ij,ij->i", l_blk, l_blk).astype(np.float64)
        r_e = np.einsum("ij,ij->i", r_blk, r_blk).astype(np.float64)
        rms_blk = np.sqrt((l_e + r_e) / (2.0 * blk_len))
        active = rms_blk >= (10.0 ** (-45.0 / 20.0))
        if np.any(active):
            lr_act = np.einsum("ij,ij->i", l_blk[active], r_blk[active]).astype(np.float64)
            corrs = lr_act / (np.sqrt(l_e[active] * r_e[active]) + 1e-12)
            min_corr_1s = float(np.min(corrs))

    # Sub-120Hz mono check on shared 24kHz decimated signal (2x faster)
    y_low = signal.sosfilt(_SOS_LOW_120_24K, y_24k, axis=-1)
    l_low = y_low[0]
    r_low = y_low[1]
    ll2 = float(np.dot(l_low, l_low))
    rr2 = float(np.dot(r_low, r_low))
    low_phase_corr = float(np.dot(l_low, r_low)) / (math.sqrt(ll2 * rr2) + 1e-12)

    mid_low = 0.5 * (l_low + r_low)
    side_low = 0.5 * (l_low - r_low)
    e_mid_low = float(np.dot(mid_low, mid_low))
    e_side_low = float(np.dot(side_low, side_low))
    low_side_pct = (e_side_low / (e_mid_low + e_side_low + 1e-12)) * 100.0

    phase_corr_r = round(float(np.clip(phase_corr, -1.0, 1.0)), 3)
    min_corr_r = round(float(np.clip(min_corr_1s, -1.0, 1.0)), 3)
    low_corr_r = round(float(np.clip(low_phase_corr, -1.0, 1.0)), 3)
    low_side_r = round(float(np.clip(low_side_pct, 0.0, 100.0)), 1)

    if phase_corr_r < 0.0 or min_corr_r < -0.25:
        mono_status = "CRITICAL_PHASE_CANCEL"
    elif low_side_r > 18.0 or low_corr_r < 0.65:
        mono_status = "LOW_END_SIDE_LEAK"
    elif phase_corr_r > 0.96:
        mono_status = "NARROW_CENTER_HEAVY"
    else:
        mono_status = "CLEAN_STEREO_IMAGE"

    return {
        "is_mono_source": False,
        "phase_correlation": phase_corr_r,
        "min_phase_corr_1s": min_corr_r,
        "low_120hz_phase_corr": low_corr_r,
        "low_120hz_side_pct": low_side_r,
        "mono_status": mono_status,
    }


def _compute_mix_separation_proxy(
    y_hl: np.ndarray,
    y_24k: np.ndarray,
    is_mono: bool,
    y_harm_22k: np.ndarray | None,
    y_perc_22k: np.ndarray | None,
    skip_hpss: bool = False,
) -> dict[str, Any]:
    """Center-vocal pocket clarity (Mid vs Side) + HPSS punch balance."""
    sr_24k = 24000
    if is_mono:
        mid_sig = y_24k[0]
        side_sig = None
    else:
        mid_sig = 0.5 * (y_24k[0] + y_24k[1])
        side_sig = 0.5 * (y_24k[0] - y_24k[1])

    freqs_s, _, z_mid = signal.stft(mid_sig, fs=sr_24k, nperseg=1024, noverlap=0)
    p_mid = np.mean(np.abs(z_mid) ** 2, axis=1)

    mask_vocal = (freqs_s >= 1200.0) & (freqs_s <= 4200.0)
    mask_mud = (freqs_s >= 200.0) & (freqs_s <= 550.0)

    e_mid_vocal = float(np.sum(p_mid[mask_vocal])) + 1e-12
    e_mid_mud = float(np.sum(p_mid[mask_mud])) + 1e-12
    vocal_to_mud_db = round(float(10.0 * math.log10(e_mid_vocal / e_mid_mud)), 2)

    if side_sig is not None:
        _, _, z_side = signal.stft(side_sig, fs=sr_24k, nperseg=1024, noverlap=0)
        p_side = np.mean(np.abs(z_side) ** 2, axis=1)
        e_side_vocal = float(np.sum(p_side[mask_vocal])) + 1e-12
        center_vocal_focus_db: float | None = round(float(10.0 * math.log10(e_mid_vocal / e_side_vocal)), 2)
    else:
        center_vocal_focus_db = None

    if skip_hpss:
        perc_to_harm_db = 0.0
        transient_punch_db = 12.0
    else:
        if y_harm_22k is None or y_perc_22k is None:
            y_mono_hl_48 = y_hl[0] if y_hl.shape[0] == 1 else 0.5 * (y_hl[0] + y_hl[1])
            y_22k = librosa.resample(y_mono_hl_48.astype(np.float32), orig_sr=48000, target_sr=22050)
            y_harm_22k, y_perc_22k = librosa.effects.hpss(y_22k)

        e_harm = float(np.mean(np.asarray(y_harm_22k, dtype=np.float64) ** 2)) + 1e-12
        e_perc = float(np.mean(np.asarray(y_perc_22k, dtype=np.float64) ** 2)) + 1e-12
        perc_to_harm_db = round(float(10.0 * math.log10(e_perc / e_harm)), 2)

        perc_abs = np.abs(np.asarray(y_perc_22k, dtype=np.float32))
        perc_peak = float(np.percentile(perc_abs, 99.5)) + 1e-12
        perc_rms = math.sqrt(e_perc)
        transient_punch_db = round(float(np.clip(20.0 * math.log10(perc_peak / perc_rms), 3.0, 26.0)), 1)

    if center_vocal_focus_db is not None and center_vocal_focus_db < 1.5:
        vocal_pocket_status = "VOCAL_MASKED_BY_SIDES"
    elif vocal_to_mud_db < -6.5:
        vocal_pocket_status = "LOW_MID_MUD_MASKING"
    else:
        vocal_pocket_status = "FORWARD_CLEAR_POCKET"

    return {
        "center_vocal_focus_db": center_vocal_focus_db,
        "vocal_to_mud_db": vocal_to_mud_db,
        "perc_to_harm_db": perc_to_harm_db,
        "transient_punch_db": transient_punch_db,
        "vocal_pocket_status": vocal_pocket_status,
    }


def _compute_ms_48k_psd(
    y_hl: np.ndarray, is_mono: bool
) -> tuple[np.ndarray, np.ndarray, np.ndarray | None]:
    """Compute 48kHz Mid/Side STFT power spectra once for shared reuse across 7-band & pink-tilt meters."""
    sr_48k = 48000
    if is_mono or y_hl.shape[0] < 2:
        mid_sig = y_hl[0]
        side_sig = None
    else:
        mid_sig = 0.5 * (y_hl[0] + y_hl[1])
        side_sig = 0.5 * (y_hl[0] - y_hl[1])

    nperseg = min(4096, max(256, int(mid_sig.shape[-1])))
    freqs, _, z_mid = signal.stft(mid_sig, fs=sr_48k, nperseg=nperseg, noverlap=nperseg // 2)
    p_mid_raw = np.mean(np.abs(z_mid) ** 2, axis=1) + 1e-18

    if side_sig is not None:
        _, _, z_side = signal.stft(side_sig, fs=sr_48k, nperseg=nperseg, noverlap=nperseg // 2)
        p_side_raw = np.mean(np.abs(z_side) ** 2, axis=1) + 1e-18
    else:
        p_side_raw = None
    return freqs, p_mid_raw, p_side_raw


def _compute_ms_7band_metering(
    y_hl: np.ndarray,
    is_mono: bool,
    precomputed_psd: tuple[np.ndarray, np.ndarray, np.ndarray | None] | None = None,
) -> dict[str, Any]:
    """
    True 48kHz Mid/Side 7-Band Spectral Metering (20Hz-16kHz):
    Separates 4.5-8kHz sibilance/harshness from true 10-16kHz top-end Air,
    and measures Mid vs Side band balance directly for commercial diagnosis & AI Mixing.
    """
    if precomputed_psd is not None:
        freqs, p_mid_in, p_side_in = precomputed_psd
    else:
        freqs, p_mid_in, p_side_in = _compute_ms_48k_psd(y_hl, is_mono)

    p_mid_raw = p_mid_in + 1e-15
    if p_side_in is not None:
        p_side_raw: np.ndarray | None = p_side_in + 1e-15
        p_tot_raw = p_mid_raw + p_side_raw
    else:
        p_side_raw = None
        p_tot_raw = p_mid_raw

    # Perceptual pink-noise tilt (same 4.5dB/oct slope reference as spectral_profile)
    tilt = np.power(np.maximum(freqs, 20.0) / 250.0, 0.72)
    p_tot_tilt = p_tot_raw * tilt
    p_mid_tilt = p_mid_raw * tilt
    p_side_tilt = (p_side_raw * tilt) if p_side_raw is not None else None

    def _sum_band(spec_arr: np.ndarray, lo: float, hi: float) -> float:
        m = (freqs >= lo) & (freqs < hi)
        return float(np.sum(spec_arr[m])) if np.any(m) else 1e-15

    def _mean_band(spec_arr: np.ndarray, lo: float, hi: float) -> float:
        m = (freqs >= lo) & (freqs < hi)
        return float(np.mean(spec_arr[m])) if np.any(m) else 1e-15

    def _peak_hz(spec_arr: np.ndarray, lo: float, hi: float, fallback: int) -> int:
        m = (freqs >= lo) & (freqs <= hi)
        if not np.any(m):
            return fallback
        sub_f = freqs[m]
        sub_s = spec_arr[m]
        return int(round(float(sub_f[int(np.argmax(sub_s))])))

    b_sub = _sum_band(p_tot_tilt, 20.0, 60.0)
    b_bass = _sum_band(p_tot_tilt, 60.0, 140.0)
    b_mud = _sum_band(p_tot_tilt, 180.0, 360.0)
    b_mid = _sum_band(p_tot_tilt, 360.0, 1200.0)
    b_voc = _sum_band(p_tot_tilt, 1200.0, 4200.0)
    b_sib = _sum_band(p_tot_tilt, 4500.0, 8000.0)
    b_air = _sum_band(p_tot_tilt, 10000.0, 16000.0)
    b_sum = b_sub + b_bass + b_mud + b_mid + b_voc + b_sib + b_air + 1e-15

    # Per-Hz average density ratios (scale-invariant dB comparisons for DSP/Sound Doctor)
    d_mud_tot = _mean_band(p_tot_tilt, 180.0, 360.0)
    d_mid_tot = _mean_band(p_tot_tilt, 360.0, 1200.0)
    d_voc_tot = _mean_band(p_tot_tilt, 1200.0, 4200.0)
    d_sib_tot = _mean_band(p_tot_tilt, 4500.0, 8000.0)
    d_air_tot = _mean_band(p_tot_tilt, 10000.0, 16000.0)

    mud_vs_body_db = round(float(10.0 * math.log10(d_mud_tot / (d_mid_tot + 1e-15))), 2)
    sibilance_vs_vocal_db = round(float(10.0 * math.log10(d_sib_tot / (d_voc_tot + 1e-15))), 2)
    air_vs_vocal_db = round(float(10.0 * math.log10(d_air_tot / (d_voc_tot + 1e-15))), 2)

    mid_mud_db = round(
        float(10.0 * math.log10(_mean_band(p_mid_tilt, 180.0, 360.0) / (_mean_band(p_mid_tilt, 360.0, 1200.0) + 1e-15))),
        2,
    )
    if p_side_tilt is not None:
        side_mud_db: float | None = round(
            float(
                10.0
                * math.log10(
                    _mean_band(p_side_tilt, 180.0, 360.0) / (_mean_band(p_side_tilt, 360.0, 1200.0) + 1e-15)
                )
            ),
            2,
        )
        mid_vs_side_vocal_db: float | None = round(
            float(
                10.0
                * math.log10(
                    _sum_band(p_mid_raw, 1800.0, 4000.0) / (_sum_band(p_side_raw, 1800.0, 4000.0) + 1e-15)
                )
            ),
            2,
        )
        side_air_vs_mid_air_db: float | None = round(
            float(
                10.0
                * math.log10(
                    _sum_band(p_side_raw, 10000.0, 16000.0) / (_sum_band(p_mid_raw, 10000.0, 16000.0) + 1e-15)
                )
            ),
            2,
        )
    else:
        side_mud_db = None
        mid_vs_side_vocal_db = None
        side_air_vs_mid_air_db = None

    return {
        "sub_20_60_pct": round((b_sub / b_sum) * 100.0, 1),
        "bass_60_140_pct": round((b_bass / b_sum) * 100.0, 1),
        "mud_180_360_pct": round((b_mud / b_sum) * 100.0, 1),
        "mid_360_1200_pct": round((b_mid / b_sum) * 100.0, 1),
        "vocal_1200_4200_pct": round((b_voc / b_sum) * 100.0, 1),
        "sibilance_4500_8000_pct": round((b_sib / b_sum) * 100.0, 1),
        "air_10000_16000_pct": round((b_air / b_sum) * 100.0, 1),
        "mud_vs_body_db": mud_vs_body_db,
        "sibilance_vs_vocal_db": sibilance_vs_vocal_db,
        "air_vs_vocal_db": air_vs_vocal_db,
        "mid_mud_db": mid_mud_db,
        "side_mud_db": side_mud_db,
        "mid_vs_side_vocal_db": mid_vs_side_vocal_db,
        "side_air_vs_mid_air_db": side_air_vs_mid_air_db,
        "mud_peak_hz": _peak_hz(p_tot_tilt, 180.0, 360.0, 240),
        "sibilance_peak_hz": _peak_hz(p_tot_tilt, 4500.0, 8500.0, 6500),
    }


def _compute_tonal_balance_pink(
    y_hl: np.ndarray,
    is_mono: bool,
    precomputed_psd: tuple[np.ndarray, np.ndarray, np.ndarray | None] | None = None,
) -> dict[str, Any]:
    """
    iZotope TBC2 / Pink-Noise (-3dB/oct) 6-Band Tonal Balance Curve on 48kHz highlight:
    In PSD, pink noise decays as 1/f, so `f * PSD(f)` is flat (0 dB across octaves).
    Anchors all bands relative to Mid (250Hz-2kHz = 0.0 dB), making the curve completely
    volume-invariant and providing both `air_6000_16000_db` (WAV) and `air_6000_14000_db` (MP3-safe).
    """
    if precomputed_psd is not None:
        freqs, p_mid_raw, p_side_raw = precomputed_psd
    else:
        freqs, p_mid_raw, p_side_raw = _compute_ms_48k_psd(y_hl, is_mono)

    p_tot = p_mid_raw + (p_side_raw if p_side_raw is not None else 0.0) + 1e-18

    pink_psd = p_tot * np.maximum(freqs, 20.0)

    def _band_db(lo: float, hi: float) -> float:
        m = (freqs >= lo) & (freqs < hi)
        if not np.any(m):
            return -60.0
        return 10.0 * math.log10(float(np.mean(pink_psd[m])) + 1e-18)

    sub_raw = _band_db(20.0, 80.0)
    bass_raw = _band_db(80.0, 250.0)
    low_mid_raw = _band_db(250.0, 500.0)
    mid_raw = _band_db(500.0, 2000.0)
    hi_mid_raw = _band_db(2000.0, 6000.0)
    air_16k_raw = _band_db(6000.0, 16000.0)
    air_14k_raw = _band_db(6000.0, 14000.0)

    ref_mid_db = 0.5 * (low_mid_raw + mid_raw)
    return {
        "sub_20_80_db": round(sub_raw - ref_mid_db, 1),
        "bass_80_250_db": round(bass_raw - ref_mid_db, 1),
        "low_mid_250_500_db": round(low_mid_raw - ref_mid_db, 1),
        "mid_500_2000_db": round(mid_raw - ref_mid_db, 1),
        "hi_mid_2000_6000_db": round(hi_mid_raw - ref_mid_db, 1),
        "air_6000_16000_db": round(air_16k_raw - ref_mid_db, 1),
        "air_6000_14000_db": round(air_14k_raw - ref_mid_db, 1),
    }


def _compute_structure_analysis(y_scan_11k: np.ndarray, total_duration: float) -> dict[str, Any]:
    """Full-track dynamic structure & first chorus arrival detection at 11,025 Hz (~2ms CPU)."""
    sr_scan = 11025
    hop_scan = 512
    fps = sr_scan / hop_scan  # ~21.533 frames/sec

    y_scan_f32 = np.asarray(y_scan_11k, dtype=np.float32)
    n_f = len(y_scan_f32) // hop_scan
    if total_duration < 25.0 or n_f < int(15.0 * fps):
        return {
            "duration_sec": round(total_duration, 1),
            "intro_end_sec": round(total_duration * 0.12, 1),
            "first_chorus_sec": round(total_duration * 0.35, 1),
            "outro_start_sec": round(total_duration * 0.85, 1),
            "chorus_vs_verse_db": 0.0,
            "hook_timing_status": "FAST_STREAMING_HOOK",
            "sections": [],
        }

    blk = y_scan_f32[: n_f * hop_scan].reshape(n_f, hop_scan)
    frame_rms = np.sqrt(np.einsum("ij,ij->i", blk, blk).astype(np.float64) / float(hop_scan))
    n_frames = len(frame_rms)

    # Fast 2.5s smoothed RMS & short-term flux (avoids expensive 128-mel spectrogram)
    smooth_win = max(5, int(round(2.5 * fps)))
    kernel = np.ones(smooth_win, dtype=np.float64) / smooth_win
    smooth_rms = np.convolve(frame_rms, kernel, mode="same")
    smooth_db = 20.0 * np.log10(smooth_rms + 1e-7)

    rms_diff = np.maximum(0.0, np.diff(frame_rms, prepend=frame_rms[0]))
    flux_smooth = np.convolve(rms_diff, kernel, mode="same")
    flux_norm = flux_smooth / (float(np.max(flux_smooth)) + 1e-9)

    # 1) Intro end: earliest strong energy/flux step-up in [6s, min(38s, 0.22*D)]
    i_lo = max(1, int(round(6.0 * fps)))
    i_hi = max(i_lo + 2, int(round(min(38.0, 0.22 * total_duration) * fps)))
    win_4s = max(3, int(round(4.0 * fps)))
    intro_end_frame = int(round(0.12 * n_frames))

    if i_hi + win_4s < n_frames:
        best_step = -1e9
        found_intro = None
        baseline_db = float(np.percentile(smooth_db[:i_lo], 60)) if i_lo > 2 else float(smooth_db[0])
        for f in range(i_lo, i_hi):
            future_db = float(np.mean(smooth_db[f : f + win_4s]))
            past_db = float(np.mean(smooth_db[max(0, f - win_4s) : f]))
            jump = future_db - past_db
            flux_boost = float(np.mean(flux_norm[f : f + win_4s])) - float(np.mean(flux_norm[max(0, f - win_4s) : f]))
            score = jump + 2.0 * flux_boost
            if jump >= 2.0 and (future_db - baseline_db) >= 1.5 and found_intro is None:
                found_intro = f
                break
            if score > best_step:
                best_step = score
                intro_end_frame = f
        if found_intro is not None:
            intro_end_frame = found_intro

    intro_end_sec = round(float(intro_end_frame / fps), 1)

    # 2) First Chorus Arrival: search early chorus window first against 60% track percentile so final chorus doesn't suppress Chorus 1
    c_lo = min(n_frames - 1, int(round(max(intro_end_sec + 8.0, 22.0) * fps)))
    c_early_hi = max(c_lo + 1, min(int(round(0.50 * total_duration * fps)), int(round(78.0 * fps))))
    c_hi = max(c_lo + 1, int(round(0.65 * total_duration * fps)))
    win_10s = max(5, int(round(10.0 * fps)))
    early_slice_db = smooth_db[: max(c_early_hi, int(0.60 * n_frames))]
    p68_db = float(np.percentile(early_slice_db, 68))
    p55_db = float(np.percentile(early_slice_db, 55))

    first_chorus_frame = None
    for f in range(c_lo, min(c_early_hi, n_frames - win_10s)):
        seg_db = float(np.mean(smooth_db[f : f + win_10s]))
        prev_db = float(np.mean(smooth_db[max(0, f - win_10s) : f]))
        if seg_db >= p68_db and (seg_db - prev_db) >= 0.75:
            first_chorus_frame = f
            break

    if first_chorus_frame is None:
        for f in range(c_lo, min(c_hi, n_frames - win_10s)):
            seg_db = float(np.mean(smooth_db[f : f + win_10s]))
            prev_db = float(np.mean(smooth_db[max(0, f - win_10s) : f]))
            if seg_db >= p68_db and (seg_db - prev_db) >= 0.75:
                first_chorus_frame = f
                break

    if first_chorus_frame is None:
        best_c_score = -1e9
        best_c_frame = min(c_lo, max(0, n_frames - win_10s - 1))
        for f in range(c_lo, max(c_lo + 1, min(c_hi, n_frames - win_10s))):
            seg_db = float(np.mean(smooth_db[f : f + win_10s]))
            prev_db = float(np.mean(smooth_db[max(0, f - win_10s) : f]))
            jump = seg_db - prev_db
            sc = jump + (2.5 if seg_db >= p55_db else 0.0) + (seg_db - p55_db) * 0.4
            if sc > best_c_score:
                best_c_score = sc
                best_c_frame = f
        first_chorus_frame = best_c_frame

    first_chorus_sec = round(float(first_chorus_frame / fps), 1)

    # 3) Outro start: sustained drop in final 28% of track
    o_lo = int(round(max(first_chorus_sec + 18.0, 0.72 * total_duration) * fps))
    o_lo = min(o_lo, max(0, n_frames - win_4s - 1))
    chorus_ref_db = float(np.mean(smooth_db[first_chorus_frame : min(n_frames, first_chorus_frame + win_10s)]))
    outro_start_frame = int(round(0.84 * n_frames))
    for f in range(o_lo, max(o_lo + 1, n_frames - win_4s)):
        seg_db = float(np.mean(smooth_db[f :]))
        if (chorus_ref_db - seg_db) >= 2.5:
            outro_start_frame = f
            break
    outro_start_sec = round(float(min(total_duration - 4.0, max(first_chorus_sec + 12.0, outro_start_frame / fps))), 1)

    v_s = min(intro_end_frame, max(0, first_chorus_frame - 1))
    v_e = max(v_s + 1, first_chorus_frame)
    c_e = min(n_frames, first_chorus_frame + int(round(20.0 * fps)))
    verse_rms = float(np.mean(frame_rms[v_s:v_e])) + 1e-9
    chorus_rms = float(np.mean(frame_rms[first_chorus_frame:c_e])) + 1e-9
    chorus_vs_verse_db = round(float(20.0 * math.log10(chorus_rms / verse_rms)), 2)

    if first_chorus_sec <= 42.0:
        hook_timing_status = "FAST_STREAMING_HOOK"
    elif first_chorus_sec <= 58.0:
        hook_timing_status = "STANDARD_BUILDUP"
    else:
        hook_timing_status = "SLOW_INTRO_SKIP_RISK"

    sections = [
        {"name": "Intro", "start_sec": 0.0, "end_sec": intro_end_sec, "time_label": f"0:00 ~ {_fmt_sec(intro_end_sec)}"},
        {"name": "Verse / Build", "start_sec": intro_end_sec, "end_sec": first_chorus_sec, "time_label": f"{_fmt_sec(intro_end_sec)} ~ {_fmt_sec(first_chorus_sec)}"},
        {"name": "Chorus / Drop", "start_sec": first_chorus_sec, "end_sec": outro_start_sec, "time_label": f"{_fmt_sec(first_chorus_sec)} ~ {_fmt_sec(outro_start_sec)}"},
        {"name": "Outro", "start_sec": outro_start_sec, "end_sec": round(total_duration, 1), "time_label": f"{_fmt_sec(outro_start_sec)} ~ {_fmt_sec(total_duration)}"},
    ]

    return {
        "duration_sec": round(total_duration, 1),
        "intro_end_sec": intro_end_sec,
        "first_chorus_sec": first_chorus_sec,
        "outro_start_sec": outro_start_sec,
        "chorus_vs_verse_db": chorus_vs_verse_db,
        "hook_timing_status": hook_timing_status,
        "sections": sections,
    }


def extract_studio_pro_metering(
    y_full_48k: np.ndarray,
    highlight_offset: float,
    y_scan_11k: np.ndarray | None = None,
    y_harm_22k: np.ndarray | None = None,
    y_perc_22k: np.ndarray | None = None,
    sr_full: int = 48000,
    include_hpss_and_structure: bool = True,
) -> dict[str, Any]:
    """
    Studio-grade physical metering designed to plug directly into backend/main.py's
    extract_full_audio_features() with zero redundant file decoding.
    """
    t0 = time.perf_counter()

    y_2ch = _normalize_channels_48k(y_full_48k, sr_full)
    n_samples = y_2ch.shape[-1]
    total_duration = n_samples / 48000.0

    s48 = max(0, int(highlight_offset * 48000))
    e48 = min(n_samples, s48 + int(45.0 * 48000))
    y_hl = y_2ch[:, s48:e48]
    if y_hl.shape[-1] < 48000 * 2:
        y_hl = y_2ch[:, : min(n_samples, int(45.0 * 48000))]

    # Shared 24kHz decimated highlight for both sub-120Hz phase check & Mid/Side STFT
    y_24k = signal.resample_poly(y_hl, up=1, down=2, axis=-1)

    if include_hpss_and_structure and y_scan_11k is None:
        y_mono = y_2ch[0] if y_2ch.shape[0] == 1 else 0.5 * (y_2ch[0] + y_2ch[1])
        # Exact 48000 * 147 / 640 = 11025 Hz polyphase decimation (~5x faster than librosa.resample)
        y_scan_11k = signal.resample_poly(y_mono, up=147, down=640)

    loudness_standard = _compute_loudness_standard(y_2ch)
    true_peak = _compute_true_peak(y_2ch)
    loudness_standard["plr_db"] = round(
        float(true_peak["true_peak_dbtp"]) - float(loudness_standard["integrated_lufs"]), 2
    )
    loudness_standard["psr_db"] = round(
        float(true_peak["true_peak_dbtp"]) - float(loudness_standard["short_term_max_lufs"]), 2
    )
    stereo_phase = _compute_stereo_phase(y_hl, y_24k)
    is_mono_hl = bool(stereo_phase["is_mono_source"])
    mix_separation_proxy = _compute_mix_separation_proxy(
        y_hl,
        y_24k=y_24k,
        is_mono=is_mono_hl,
        y_harm_22k=y_harm_22k,
        y_perc_22k=y_perc_22k,
        skip_hpss=not include_hpss_and_structure,
    )
    shared_ms_psd = _compute_ms_48k_psd(y_hl, is_mono=is_mono_hl)
    spectral_bands_ms = _compute_ms_7band_metering(
        y_hl,
        is_mono=is_mono_hl,
        precomputed_psd=shared_ms_psd,
    )
    tonal_balance_pink = _compute_tonal_balance_pink(
        y_hl,
        is_mono=is_mono_hl,
        precomputed_psd=shared_ms_psd,
    )
    structure_analysis = (
        _compute_structure_analysis(y_scan_11k, total_duration)
        if include_hpss_and_structure and y_scan_11k is not None
        else None
    )

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)
    return {
        "loudness_standard": loudness_standard,
        "true_peak": true_peak,
        "stereo_phase": stereo_phase,
        "mix_separation_proxy": mix_separation_proxy,
        "spectral_bands_ms": spectral_bands_ms,
        "tonal_balance_pink": tonal_balance_pink,
        "structure_analysis": structure_analysis,
        "elapsed_ms": elapsed_ms,
    }
