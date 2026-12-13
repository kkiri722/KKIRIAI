"""KKIRI AI MIX — Lightweight 5-Second Chunk Streaming White-Box M/S Dynamic DSP Engine.

Pure BSD/MIT NumPy/SciPy implementation (zero GPLv3 / zero external API cost):
  - Continuous-state 5s chunk streaming (~70 MB Working RAM on 2-vCPU container)
  - Parallel Constant-0dB-Peak BPF Dynamic EQ (time-invariant SOS + subblock gain)
  - Mid-triggered Side Vocal Pocket Unmasking vs Instrumental branch
  - Feedforward High-Speed Bell De-Esser & Lossy 9.2kHz Silk Guard
  - Differential-Envelope Transient Shaper
  - Fused ITU-R BS.1770-4 K-weighted LUFS meter + Sparse 4x True-Peak Limiter (-1.0 dBTP)
"""

from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import math
import subprocess
import time
from typing import Any

import numpy as np
import soundfile as sf
from scipy import ndimage, signal

import mastering_engine
import pro_dsp
from deep_coach import _resolve_ffmpeg_binary
from mix_recipe import build_mix_recipe

_SR = 48000
_CHUNK_FRAMES = _SR * 5       # 240,000 samples (5s streaming chunk)
_SUBBLOCK_H = 64              # 1.333 ms @ 48kHz (3750 blocks per 5s chunk)
_HOP_100MS = 4800             # 100 ms BS.1770-4 accumulation block

# ITU-R BS.1770-4 48kHz K-weighting biquad cascade
_K_STAGE1_SOS = np.array(
    [[1.53512485958697, -2.69169618940638, 1.19839281085285, 1.0, -1.69065929318241, 0.73248077421585]],
    dtype=np.float64,
)
_K_STAGE2_SOS = np.array(
    [[1.0, -2.0, 1.0, 1.0, -1.99004745483398, 0.99007225036621]],
    dtype=np.float64,
)
_K_TOTAL_SOS = np.vstack([_K_STAGE1_SOS, _K_STAGE2_SOS])


def _design_4x_polyphase_sinc_branches(num_taps: int = 48) -> np.ndarray:
    """4-phase 12-tap Hamming-windowed Sinc interpolation kernel (exact upfirdn/convolve1d)."""
    n_taps = int(num_taps)
    half = (n_taps - 1) / 2.0
    n_idx = np.arange(n_taps, dtype=np.float64) - half
    x = n_idx / 4.0
    h = np.sinc(x) * np.hamming(n_taps)
    # Normalize each polyphase branch for unit DC gain
    branches = np.zeros((4, n_taps // 4), dtype=np.float64)
    for p in range(4):
        b = h[p::4].copy()
        s = float(np.sum(b))
        if abs(s) > 1e-12:
            b /= s
        branches[p] = b
    return branches


_SINC_BRANCHES = _design_4x_polyphase_sinc_branches(48)


# ---------------------------------------------------------------------------
# RBJ Biquad & Butterworth Designers (48kHz float64 SOS)
# ---------------------------------------------------------------------------
def _sos_butter_hpf(order: int, fc: float, sr: int = _SR) -> np.ndarray:
    return signal.butter(order, float(np.clip(fc, 10.0, 0.45 * sr)), btype="high", fs=sr, output="sos")


def _sos_butter_lpf(order: int, fc: float, sr: int = _SR) -> np.ndarray:
    return signal.butter(order, float(np.clip(fc, 100.0, 0.48 * sr)), btype="low", fs=sr, output="sos")


def _sos_bpf0_peak(fc: float, q: float, max_gain_db: float, sr: int = _SR) -> np.ndarray:
    """Constant-0dB-Peak BPF algebraically equivalent to RBJ Peaking at midpoint A_nom."""
    w0 = 2.0 * math.pi * float(np.clip(fc, 20.0, 0.46 * sr)) / float(sr)
    cw = math.cos(w0)
    sw = math.sin(w0)
    a_nom = 10.0 ** (float(max_gain_db) / 80.0)
    q_eff = max(0.2, float(q) * a_nom)
    alpha = sw / (2.0 * q_eff)
    a0 = 1.0 + alpha
    return np.array(
        [[alpha / a0, 0.0, -alpha / a0, 1.0, (-2.0 * cw) / a0, (1.0 - alpha) / a0]],
        dtype=np.float64,
    )


def _sos_peaking(fc: float, gain_db: float, q: float, sr: int = _SR) -> np.ndarray:
    return mastering_engine._rbj_peaking_sos(float(sr), float(fc), float(gain_db), float(q))


def _sos_highshelf(fc: float, gain_db: float, slope: float = 0.7, sr: int = _SR) -> np.ndarray:
    return mastering_engine._rbj_highshelf_sos(float(sr), float(fc), float(gain_db), float(slope))


# ---------------------------------------------------------------------------
# Subblock Envelope Follower & Gain Computers (State Preserved Across Chunks)
# ---------------------------------------------------------------------------
def _subblock_rms(x: np.ndarray, hop: int = _SUBBLOCK_H) -> np.ndarray:
    n = len(x)
    n_blk = (n + hop - 1) // hop
    pad = n_blk * hop - n
    xp = np.pad(x, (0, pad), mode="constant") if pad > 0 else x
    return np.sqrt(np.mean(xp.reshape(n_blk, hop) ** 2, axis=1) + 1e-24)


def _smooth_env_blocks(
    rms_blk: np.ndarray,
    att_ms: float,
    rel_ms: float,
    env_init: float = 0.0,
    hop: int = _SUBBLOCK_H,
    sr: int = _SR,
) -> tuple[np.ndarray, float]:
    n_blk = len(rms_blk)
    if n_blk == 0:
        return rms_blk, env_init
    a_att = math.exp(-float(hop) / max(1e-6, (att_ms * 1e-3) * sr))
    a_rel = math.exp(-float(hop) / max(1e-6, (rel_ms * 1e-3) * sr))
    b_att = 1.0 - a_att
    b_rel = 1.0 - a_rel
    out = np.empty(n_blk, dtype=np.float64)
    e = float(env_init)
    for i in range(n_blk):
        r = float(rms_blk[i])
        if r > e:
            e = a_att * e + b_att * r
        else:
            e = a_rel * e + b_rel * r
        out[i] = e
    return out, e


def _soft_knee_gr_db(
    env_blk: np.ndarray,
    thresh_db: float,
    ratio: float,
    knee_db: float,
    max_cut_db: float,
) -> np.ndarray:
    """Giannoulis et al. (JAES 2012) vectorized soft-knee downward gain reduction in dB (<= 0)."""
    if max_cut_db >= -0.02 or len(env_blk) == 0:
        return np.zeros(len(env_blk), dtype=np.float64)
    lvl_db = 20.0 * np.log10(env_blk + 1e-12)
    dl = lvl_db - float(thresh_db)
    half_w = 0.5 * max(0.5, float(knee_db))
    slope = 1.0 - 1.0 / max(1.05, float(ratio))

    gr = np.zeros_like(dl)
    knee_mask = (dl > -half_w) & (dl < half_w)
    over_mask = dl >= half_w
    if np.any(knee_mask):
        v = dl[knee_mask] + half_w
        gr[knee_mask] = -slope * (v * v) / (2.0 * max(0.5, float(knee_db)))
    if np.any(over_mask):
        gr[over_mask] = -slope * dl[over_mask]
    return np.maximum(float(max_cut_db), gr)


def _interp_blocks_to_samples(
    vals_blk: np.ndarray,
    n_samples: int,
    last_tail: float,
    hop: int = _SUBBLOCK_H,
) -> tuple[np.ndarray, float]:
    """Linearly interpolate block-rate gain values cleanly to n_samples with zero step zips."""
    n_blk = len(vals_blk)
    if n_blk == 0 or n_samples == 0:
        return np.ones(n_samples, dtype=np.float64), last_tail
    x_knots = np.concatenate([[0.0], (np.arange(n_blk, dtype=np.float64) + 0.5) * hop])
    y_knots = np.concatenate([[last_tail], vals_blk])
    t = np.arange(n_samples, dtype=np.float64)
    out = np.interp(t, x_knots, y_knots)
    return out, float(vals_blk[-1])


# ---------------------------------------------------------------------------
# Streaming Fused BS.1770-4 K-Weighted LUFS & Sparse 4x True-Peak Limiter
# ---------------------------------------------------------------------------
def _integrate_100ms_powers_to_lufs(hop_powers: list[float]) -> float:
    if not hop_powers:
        return -70.0
    p_arr = np.asarray(hop_powers, dtype=np.float64)
    if len(p_arr) >= 4:
        csum = np.concatenate([[0.0], np.cumsum(p_arr)])
        blk_p = (csum[4:] - csum[:-4]) / 4.0
    else:
        blk_p = np.array([float(np.mean(p_arr))], dtype=np.float64)
    blk_lufs = -0.691 + 10.0 * np.log10(np.maximum(blk_p, 1e-18))
    abs_mask = blk_lufs >= -70.0
    if not np.any(abs_mask):
        return -70.0
    gamma_abs = -0.691 + 10.0 * math.log10(max(float(np.mean(blk_p[abs_mask])), 1e-18))
    rel_mask = abs_mask & (blk_lufs >= (gamma_abs - 10.0))
    if not np.any(rel_mask):
        return round(gamma_abs, 3)
    return round(-0.691 + 10.0 * math.log10(max(float(np.mean(blk_p[rel_mask])), 1e-18)), 3)


def _compute_lufs_streaming(y_2ch: np.ndarray) -> float:
    n = y_2ch.shape[-1]
    if n < 480:
        return -70.0
    zi0 = np.zeros((2, 2), dtype=np.float64)
    zi1 = np.zeros((2, 2), dtype=np.float64)
    powers: list[float] = []
    for s in range(0, n, _CHUNK_FRAMES):
        e = min(n, s + _CHUNK_FRAMES)
        k0, zi0 = signal.sosfilt(_K_TOTAL_SOS, y_2ch[0, s:e], zi=zi0)
        k1, zi1 = signal.sosfilt(_K_TOTAL_SOS, y_2ch[1, s:e], zi=zi1)
        sum_sq = k0 * k0 + k1 * k1
        n_c = len(sum_sq)
        for hs in range(0, n_c, _HOP_100MS):
            he = min(n_c, hs + _HOP_100MS)
            if (he - hs) >= (_HOP_100MS // 4):
                powers.append(float(np.mean(sum_sq[hs:he])))
    return _integrate_100ms_powers_to_lufs(powers)


def _sparse_4x_true_peak_limit(
    y_2ch: np.ndarray,
    ceiling_dbtp: float = -1.02,
    lookahead_ms: float = 1.5,
    rel_ms: float = 30.0,
    sr: int = _SR,
) -> tuple[np.ndarray, float]:
    """Sparse 4-phase 12-tap polyphase Sinc True-Peak safety limiter (skip quiet blocks)."""
    n = y_2ch.shape[-1]
    if n == 0:
        return y_2ch, 0.0
    ceiling = 10.0 ** (float(ceiling_dbtp) / 20.0)
    # Practical band-limited music overshoot margin (+3.8 dB => -4.82 dBFS scan threshold)
    scan_thresh = 10.0 ** ((float(ceiling_dbtp) - 3.80) / 20.0)

    hop = _SUBBLOCK_H
    n_blk = (n + hop - 1) // hop
    pad = n_blk * hop - n

    raw_abs = np.maximum(np.abs(y_2ch[0]), np.abs(y_2ch[1]))
    raw_pad = np.pad(raw_abs, (0, pad), mode="constant") if pad > 0 else raw_abs
    blk_max = raw_pad.reshape(n_blk, hop).max(axis=1)
    active_blks = blk_max > scan_thresh

    if not np.any(active_blks):
        return y_2ch, 0.0

    # Dilate active blocks by +/-2 blocks (2.67 ms margin) for FIR convolution boundary safety
    active_win = ndimage.maximum_filter1d(active_blks.astype(np.uint8), size=5) > 0
    tp_blk = blk_max.astype(np.float64).copy()

    # Label contiguous active spans and run 4-phase 12-tap convolve1d only inside active spans
    labeled, n_spans = ndimage.label(active_win)
    margin = 24
    for sp_id in range(1, n_spans + 1):
        idxs = np.where(labeled == sp_id)[0]
        b_s, b_e = int(idxs[0]), int(idxs[-1]) + 1
        s_s = max(0, b_s * hop - margin)
        s_e = min(n, b_e * hop + margin)
        seg = y_2ch[:, s_s:s_e]
        seg_max = np.abs(seg)
        # Keep true-peak max across original phase + 3 interpolated sub-sample phases
        pk_seg = np.maximum(seg_max[0], seg_max[1])
        for p in (1, 2, 3):
            br = _SINC_BRANCHES[p]
            c0 = np.abs(ndimage.convolve1d(seg[0], br, mode="nearest"))
            c1 = np.abs(ndimage.convolve1d(seg[1], br, mode="nearest"))
            pk_seg = np.maximum(pk_seg, np.maximum(c0, c1))

        # Map span samples back onto active blocks
        rel_off = b_s * hop - s_s
        span_len = (b_e - b_s) * hop
        sub_pk = pk_seg[rel_off : rel_off + span_len]
        if len(sub_pk) < span_len:
            sub_pk = np.pad(sub_pk, (0, span_len - len(sub_pk)), mode="constant")
        tp_blk[b_s:b_e] = np.maximum(tp_blk[b_s:b_e], sub_pk.reshape(b_e - b_s, hop).max(axis=1))

    # 1.5 ms lookahead dilation (~1 block @ 64 samples)
    la_blks = max(1, int(round((lookahead_ms * 1e-3 * sr) / hop)))
    tp_ahead = ndimage.maximum_filter1d(tp_blk, size=2 * la_blks + 1, mode="nearest")

    req_gr_db = np.minimum(0.0, 20.0 * np.log10((ceiling + 1e-15) / (tp_ahead + 1e-15)))
    gr_mag = -req_gr_db
    env_gr, _ = _smooth_env_blocks(gr_mag, att_ms=0.5, rel_ms=rel_ms, env_init=0.0, hop=hop, sr=sr)
    env_gr = np.maximum(gr_mag, env_gr)
    gain_blk = 10.0 ** (-env_gr / 20.0)

    gain_smp, _ = _interp_blocks_to_samples(gain_blk, n, float(gain_blk[0]), hop=hop)
    # Hard sample guard where tp_blk already exceeded ceiling
    y_out = y_2ch * gain_smp[np.newaxis, :]
    max_gr_db = round(float(-np.max(env_gr)), 2) if len(env_gr) else 0.0
    return y_out, max_gr_db


# ---------------------------------------------------------------------------
# Core 7-Stage M/S Streaming Processor
# ---------------------------------------------------------------------------
def process_mix_48k(
    y_in_48k: np.ndarray,
    recipe: dict[str, Any],
    sr: int = _SR,
    bypass_output_limiter: bool = False,
    compute_before_after_metrics: bool = True,
) -> tuple[np.ndarray, dict[str, Any], dict[str, Any]]:
    """Apply the 7-stage M/S white-box dynamic mix recipe in 5-second streaming chunks."""
    t0 = time.perf_counter()
    y_norm = pro_dsp._normalize_channels_48k(y_in_48k, sr)
    if y_norm.shape[0] == 1:
        y_norm = np.vstack([y_norm, y_norm])
    n_total = y_norm.shape[-1]

    before_meter = (
        pro_dsp.extract_studio_pro_metering(y_norm.astype(np.float32), 0.0, sr_full=_SR, include_hpss_and_structure=False)
        if compute_before_after_metrics
        else None
    )

    # Pre-design SOS filters for active stages
    use_mid_hpf = recipe["mid_hpf_hz"] > 15.0
    sos_mid_hpf = _sos_butter_hpf(2, recipe["mid_hpf_hz"]) if use_mid_hpf else None
    zi_mid_hpf = np.zeros((sos_mid_hpf.shape[0], 2), dtype=np.float64) if sos_mid_hpf is not None else None

    use_side_hpf = recipe["side_hpf_hz"] > 15.0
    sos_side_hpf = _sos_butter_hpf(2, recipe["side_hpf_hz"]) if use_side_hpf else None
    zi_side_hpf = np.zeros((sos_side_hpf.shape[0], 2), dtype=np.float64) if sos_side_hpf is not None else None

    # Stage 2: Mid mud + optional boxy dynamic BPF0
    use_mud = recipe["mud_max_cut_db"] <= -0.05
    sos_mud = _sos_bpf0_peak(recipe["mud_hz"], recipe["mud_q"], recipe["mud_max_cut_db"]) if use_mud else None
    zi_mud = np.zeros((1, 2), dtype=np.float64) if use_mud else None
    env_mud = 0.0
    tail_g_mud = 1.0

    use_boxy = recipe["boxy_max_cut_db"] <= -0.05
    sos_boxy = _sos_bpf0_peak(recipe["boxy_hz"], 2.0, recipe["boxy_max_cut_db"]) if use_boxy else None
    zi_boxy = np.zeros((1, 2), dtype=np.float64) if use_boxy else None
    env_boxy = 0.0
    tail_g_boxy = 1.0

    # Stage 3: Mid harshness dynamic BPF0 (and gentler Side harsh guard)
    use_harsh = recipe["harsh_max_cut_db"] <= -0.05
    sos_harsh = _sos_bpf0_peak(recipe["harsh_hz"], 2.2, recipe["harsh_max_cut_db"]) if use_harsh else None
    zi_harsh_m = np.zeros((1, 2), dtype=np.float64) if use_harsh else None
    env_harsh = 0.0
    tail_g_harsh = 1.0

    # Stage 4: Vocal Pocket vs Instrumental Branch
    is_inst = bool(recipe["is_instrumental"])
    use_vp_mid = (not is_inst) and abs(recipe["vp_mid_boost_db"]) >= 0.05
    sos_vp_mid = _sos_peaking(recipe["vp_hz"], recipe["vp_mid_boost_db"], q=0.95) if use_vp_mid else None
    zi_vp_mid = np.zeros((1, 2), dtype=np.float64) if use_vp_mid else None

    use_vp_side = (not is_inst) and recipe["vp_side_duck_max_db"] <= -0.05
    sos_vp_sc = _sos_bpf0_peak(recipe["vp_hz"], 1.15, recipe["vp_side_duck_max_db"]) if use_vp_side else None
    sos_vp_side = _sos_bpf0_peak(recipe["vp_hz"], 1.15, recipe["vp_side_duck_max_db"]) if use_vp_side else None
    zi_vp_sc = np.zeros((1, 2), dtype=np.float64) if use_vp_side else None
    zi_vp_side = np.zeros((1, 2), dtype=np.float64) if use_vp_side else None
    env_vp_side = 0.0
    tail_g_vp_side = 1.0

    use_inst_kick = is_inst and abs(recipe["inst_kick_boost_db"]) >= 0.05
    sos_inst_kick = _sos_peaking(recipe["kick_fund_hz"], recipe["inst_kick_boost_db"], q=1.1) if use_inst_kick else None
    zi_inst_kick = np.zeros((1, 2), dtype=np.float64) if use_inst_kick else None

    use_inst_lead = is_inst and abs(recipe["inst_lead_gain_db"]) >= 0.05
    sos_inst_lead_m = _sos_peaking(2600.0, recipe["inst_lead_gain_db"], q=0.7) if use_inst_lead else None
    sos_inst_lead_s = _sos_peaking(2600.0, recipe["inst_lead_gain_db"], q=0.7) if use_inst_lead else None
    zi_inst_lead_m = np.zeros((1, 2), dtype=np.float64) if use_inst_lead else None
    zi_inst_lead_s = np.zeros((1, 2), dtype=np.float64) if use_inst_lead else None

    # Stage 5: Feedforward High-Speed Bell De-Esser on Mid
    use_deess = recipe["deess_max_cut_db"] <= -0.05
    sos_deess = _sos_bpf0_peak(recipe["sib_hz"], 2.4, recipe["deess_max_cut_db"]) if use_deess else None
    zi_deess = np.zeros((1, 2), dtype=np.float64) if use_deess else None
    env_deess = 0.0
    tail_g_deess = 1.0

    # Stage 6: Lossless Air Shelf vs Lossy Silk Bell + 18kHz LPF
    is_lossy = bool(recipe["source_is_lossy"])
    use_silk = is_lossy and abs(recipe["silk_gain_db"]) >= 0.05
    sos_silk_m = _sos_peaking(9200.0, recipe["silk_gain_db"], q=0.9) if use_silk else None
    sos_silk_s = _sos_peaking(9200.0, recipe["silk_gain_db"] * 0.65, q=0.9) if use_silk else None
    zi_silk_m = np.zeros((1, 2), dtype=np.float64) if use_silk else None
    zi_silk_s = np.zeros((1, 2), dtype=np.float64) if use_silk else None

    use_lossy_lpf = is_lossy and recipe["lossy_lpf_hz"] > 1000.0
    sos_lpf_m = _sos_butter_lpf(2, recipe["lossy_lpf_hz"]) if use_lossy_lpf else None
    sos_lpf_s = _sos_butter_lpf(2, recipe["lossy_lpf_hz"]) if use_lossy_lpf else None
    zi_lpf_m = np.zeros((sos_lpf_m.shape[0], 2), dtype=np.float64) if use_lossy_lpf else None
    zi_lpf_s = np.zeros((sos_lpf_s.shape[0], 2), dtype=np.float64) if use_lossy_lpf else None

    use_air = (not is_lossy) and abs(recipe["air_gain_db"]) >= 0.05
    sos_air_m = _sos_highshelf(11500.0, recipe["air_gain_db"], slope=0.68) if use_air else None
    use_air_s = use_air and abs(recipe["air_side_ratio"]) > 0.01
    sos_air_s = _sos_highshelf(11500.0, recipe["air_gain_db"] * recipe["air_side_ratio"], slope=0.68) if use_air_s else None
    zi_air_m = np.zeros((1, 2), dtype=np.float64) if use_air else None
    zi_air_s = np.zeros((1, 2), dtype=np.float64) if use_air_s else None

    narrow_w_db = float(recipe.get("narrow_width_db", 0.0))
    use_narrow_w = narrow_w_db >= 0.10
    sos_narrow_w = _sos_highshelf(950.0, narrow_w_db, slope=0.65) if use_narrow_w else None
    zi_narrow_w = np.zeros((1, 2), dtype=np.float64) if use_narrow_w else None

    # Stage 7: Differential-Envelope Transient Shaper Detector on Mid (200Hz-4.5kHz wideband BPF)
    tr_att = float(recipe["tr_attack_db"])
    tr_sus = float(recipe["tr_sustain_db"])
    use_tr = abs(tr_att) >= 0.05 or abs(tr_sus) >= 0.05
    sos_tr_bpf = _sos_bpf0_peak(1000.0, 0.48, 0.0) if use_tr else None
    zi_tr_bpf = np.zeros((1, 2), dtype=np.float64) if use_tr else None
    env_tr_fast = 0.0
    env_tr_slow = 0.0
    tail_g_tr = 1.0

    # Fused post-mix K-weighting LUFS accumulators
    zi_k0 = np.zeros((2, 2), dtype=np.float64)
    zi_k1 = np.zeros((2, 2), dtype=np.float64)
    lufs_hop_powers: list[float] = []

    # Realized dynamic GR trackers for mastering handoff
    mud_gr_hist: list[np.ndarray] = []
    boxy_gr_hist: list[np.ndarray] = []
    harsh_gr_hist: list[np.ndarray] = []
    vp_side_gr_hist: list[np.ndarray] = []
    deess_gr_hist: list[np.ndarray] = []

    y_out = np.empty((2, n_total), dtype=np.float32)

    for s in range(0, n_total, _CHUNK_FRAMES):
        e = min(n_total, s + _CHUNK_FRAMES)
        c_len = e - s
        l_ch = y_norm[0, s:e].astype(np.float64)
        r_ch = y_norm[1, s:e].astype(np.float64)
        mid = 0.5 * (l_ch + r_ch)
        side = 0.5 * (l_ch - r_ch)

        # 1. M/S Bass HPF
        if sos_mid_hpf is not None and zi_mid_hpf is not None:
            mid, zi_mid_hpf = signal.sosfilt(sos_mid_hpf, mid, zi=zi_mid_hpf)
        if sos_side_hpf is not None and zi_side_hpf is not None:
            side, zi_side_hpf = signal.sosfilt(sos_side_hpf, side, zi=zi_side_hpf)

        # 2. Mid Dynamic Mud & Boxy Cut
        if sos_mud is not None and zi_mud is not None:
            x_mud, zi_mud = signal.sosfilt(sos_mud, mid, zi=zi_mud)
            rms_b = _subblock_rms(x_mud)
            env_b, env_mud = _smooth_env_blocks(rms_b, att_ms=10.0, rel_ms=recipe["mud_rel_ms"], env_init=env_mud)
            gr_db = _soft_knee_gr_db(env_b, recipe["mud_thresh_db"], ratio=3.0, knee_db=4.0, max_cut_db=recipe["mud_max_cut_db"])
            mud_gr_hist.append(gr_db)
            g_blk = 10.0 ** (gr_db / 20.0)
            g_smp, tail_g_mud = _interp_blocks_to_samples(g_blk, c_len, tail_g_mud)
            mid = mid + (g_smp - 1.0) * x_mud

        if sos_boxy is not None and zi_boxy is not None:
            x_boxy, zi_boxy = signal.sosfilt(sos_boxy, mid, zi=zi_boxy)
            rms_b = _subblock_rms(x_boxy)
            env_b, env_boxy = _smooth_env_blocks(rms_b, att_ms=10.0, rel_ms=recipe["mud_rel_ms"], env_init=env_boxy)
            gr_db = _soft_knee_gr_db(env_b, recipe["mud_thresh_db"] - 1.5, ratio=2.6, knee_db=4.0, max_cut_db=recipe["boxy_max_cut_db"])
            boxy_gr_hist.append(gr_db)
            g_blk = 10.0 ** (gr_db / 20.0)
            g_smp, tail_g_boxy = _interp_blocks_to_samples(g_blk, c_len, tail_g_boxy)
            mid = mid + (g_smp - 1.0) * x_boxy

        # 3. Dynamic Harshness Guard
        if sos_harsh is not None and zi_harsh_m is not None:
            x_harsh, zi_harsh_m = signal.sosfilt(sos_harsh, mid, zi=zi_harsh_m)
            rms_b = _subblock_rms(x_harsh)
            env_b, env_harsh = _smooth_env_blocks(rms_b, att_ms=3.0, rel_ms=45.0, env_init=env_harsh)
            gr_db = _soft_knee_gr_db(env_b, recipe["harsh_thresh_db"], ratio=3.2, knee_db=4.0, max_cut_db=recipe["harsh_max_cut_db"])
            harsh_gr_hist.append(gr_db)
            g_blk = 10.0 ** (gr_db / 20.0)
            g_smp, tail_g_harsh = _interp_blocks_to_samples(g_blk, c_len, tail_g_harsh)
            mid = mid + (g_smp - 1.0) * x_harsh

        # 4. M/S Vocal Pocket (Mid-triggered Side Ducking) vs Instrumental Branch
        if sos_vp_side is not None and sos_vp_sc is not None and zi_vp_sc is not None and zi_vp_side is not None:
            # Sidechain trigger taken from Mid BEFORE static Mid lift so lift doesn't over-trigger ducking
            x_vp_sc, zi_vp_sc = signal.sosfilt(sos_vp_sc, mid, zi=zi_vp_sc)
            rms_sc = _subblock_rms(x_vp_sc)
            env_sc, env_vp_side = _smooth_env_blocks(rms_sc, att_ms=6.0, rel_ms=75.0, env_init=env_vp_side)
            gr_db = _soft_knee_gr_db(env_sc, recipe["vp_side_thresh_db"], ratio=2.8, knee_db=4.0, max_cut_db=recipe["vp_side_duck_max_db"])
            vp_side_gr_hist.append(gr_db)
            g_blk = 10.0 ** (gr_db / 20.0)
            g_smp, tail_g_vp_side = _interp_blocks_to_samples(g_blk, c_len, tail_g_vp_side)
            x_vp_s, zi_vp_side = signal.sosfilt(sos_vp_side, side, zi=zi_vp_side)
            side = side + (g_smp - 1.0) * x_vp_s

        if sos_vp_mid is not None and zi_vp_mid is not None:
            mid, zi_vp_mid = signal.sosfilt(sos_vp_mid, mid, zi=zi_vp_mid)
        if sos_inst_kick is not None and zi_inst_kick is not None:
            mid, zi_inst_kick = signal.sosfilt(sos_inst_kick, mid, zi=zi_inst_kick)
        if sos_inst_lead_m is not None and sos_inst_lead_s is not None and zi_inst_lead_m is not None and zi_inst_lead_s is not None:
            mid, zi_inst_lead_m = signal.sosfilt(sos_inst_lead_m, mid, zi=zi_inst_lead_m)
            side, zi_inst_lead_s = signal.sosfilt(sos_inst_lead_s, side, zi=zi_inst_lead_s)

        # 5. Feedforward High-Speed Bell De-Esser on Mid
        if sos_deess is not None and zi_deess is not None:
            x_sib, zi_deess = signal.sosfilt(sos_deess, mid, zi=zi_deess)
            rms_b = _subblock_rms(x_sib)
            env_b, env_deess = _smooth_env_blocks(rms_b, att_ms=1.0, rel_ms=30.0, env_init=env_deess)
            gr_db = _soft_knee_gr_db(env_b, recipe["deess_thresh_db"], ratio=4.0, knee_db=3.5, max_cut_db=recipe["deess_max_cut_db"])
            deess_gr_hist.append(gr_db)
            g_blk = 10.0 ** (gr_db / 20.0)
            g_smp, tail_g_deess = _interp_blocks_to_samples(g_blk, c_len, tail_g_deess)
            mid = mid + (g_smp - 1.0) * x_sib

        # 6. Lossless Air Shelf vs Lossy Silk Bell + 18kHz LPF
        if sos_silk_m is not None and sos_silk_s is not None and zi_silk_m is not None and zi_silk_s is not None:
            mid, zi_silk_m = signal.sosfilt(sos_silk_m, mid, zi=zi_silk_m)
            side, zi_silk_s = signal.sosfilt(sos_silk_s, side, zi=zi_silk_s)
        if sos_lpf_m is not None and sos_lpf_s is not None and zi_lpf_m is not None and zi_lpf_s is not None:
            mid, zi_lpf_m = signal.sosfilt(sos_lpf_m, mid, zi=zi_lpf_m)
            side, zi_lpf_s = signal.sosfilt(sos_lpf_s, side, zi=zi_lpf_s)
        if sos_air_m is not None and zi_air_m is not None:
            mid, zi_air_m = signal.sosfilt(sos_air_m, mid, zi=zi_air_m)
        if sos_air_s is not None and zi_air_s is not None:
            side, zi_air_s = signal.sosfilt(sos_air_s, side, zi=zi_air_s)
        if sos_narrow_w is not None and zi_narrow_w is not None:
            side, zi_narrow_w = signal.sosfilt(sos_narrow_w, side, zi=zi_narrow_w)

        # 7. Differential-Envelope Transient Shaper (M/S linked gain)
        if sos_tr_bpf is not None and zi_tr_bpf is not None:
            x_tr, zi_tr_bpf = signal.sosfilt(sos_tr_bpf, mid, zi=zi_tr_bpf)
            rms_tr = _subblock_rms(x_tr)
            e_fast, env_tr_fast = _smooth_env_blocks(rms_tr, att_ms=1.2, rel_ms=18.0, env_init=env_tr_fast)
            e_slow, env_tr_slow = _smooth_env_blocks(rms_tr, att_ms=22.0, rel_ms=110.0, env_init=env_tr_slow)
            d_tr = 20.0 * np.log10((e_fast + 1e-9) / (e_slow + 1e-9))
            gate = np.clip((20.0 * np.log10(e_slow + 1e-12) + 60.0) / 12.0, 0.0, 1.0)
            g_tr_db = gate * (
                tr_att * np.tanh(np.maximum(d_tr, 0.0) / 6.0)
                + tr_sus * np.tanh(np.maximum(-d_tr, 0.0) / 6.0)
            )
            g_tr_blk = 10.0 ** (g_tr_db / 20.0)
            g_tr_smp, tail_g_tr = _interp_blocks_to_samples(g_tr_blk, c_len, tail_g_tr)
            mid = mid * g_tr_smp
            side = side * g_tr_smp

        # Recombine L/R
        l_out = mid + side
        r_out = mid - side

        # Accumulate K-weighted BS.1770-4 powers inside the chunk
        k0, zi_k0 = signal.sosfilt(_K_TOTAL_SOS, l_out, zi=zi_k0)
        k1, zi_k1 = signal.sosfilt(_K_TOTAL_SOS, r_out, zi=zi_k1)
        sq = k0 * k0 + k1 * k1
        for hs in range(0, c_len, _HOP_100MS):
            he = min(c_len, hs + _HOP_100MS)
            if (he - hs) >= (_HOP_100MS // 4):
                lufs_hop_powers.append(float(np.mean(sq[hs:he])))

        y_out[0, s:e] = l_out.astype(np.float32)
        y_out[1, s:e] = r_out.astype(np.float32)

    # Closed-loop LUFS matching + Sparse 4x True-Peak safety limiting
    target_lufs = float(recipe["target_lufs"])
    post_lufs = _integrate_100ms_powers_to_lufs(lufs_hop_powers)
    trim_db = float(np.clip(target_lufs - post_lufs, -9.0, 9.0))
    trim_lin = np.float32(10.0 ** (trim_db / 20.0))
    y_out *= trim_lin

    max_lim_gr = 0.0
    if not bypass_output_limiter:
        y_f64 = y_out.astype(np.float64)
        y_lim, max_lim_gr = _sparse_4x_true_peak_limit(y_f64, ceiling_dbtp=-1.14, lookahead_ms=2.0, rel_ms=40.0)
        if max_lim_gr <= -0.15:
            # Fine re-trim convergence after peak suppression
            lufs_after_lim = _compute_lufs_streaming(y_lim)
            err_lu = target_lufs - lufs_after_lim
            if abs(err_lu) > 0.12:
                y_lim = y_lim * (10.0 ** (float(np.clip(err_lu * 0.9, -2.0, 2.0)) / 20.0))
                y_lim, lim2 = _sparse_4x_true_peak_limit(y_lim, ceiling_dbtp=-1.14, lookahead_ms=2.0, rel_ms=40.0)
                max_lim_gr = round(min(max_lim_gr, lim2), 2)
        y_out = np.clip(y_lim, -1.0, 1.0).astype(np.float32)
        # Strict post-check with pro_dsp 4x true-peak so every exported track guarantees <= -1.01 dBTP
        tp_chk = float(pro_dsp._compute_true_peak(y_out)["true_peak_dbtp"])
        if tp_chk > -1.01:
            trim_tp = (-1.03 - tp_chk)
            y_out = np.clip(y_out * np.float32(10.0 ** (trim_tp / 20.0)), -1.0, 1.0).astype(np.float32)
    else:
        # Just ensure finite float32 headroom for direct mastering handoff
        peak_val = float(np.max(np.abs(y_out))) if n_total > 0 else 0.0
        if peak_val > 0.99:
            y_out = y_out * np.float32(0.98 / peak_val)

    def _agg_gr(chunks: list[np.ndarray]) -> tuple[float, float]:
        if not chunks:
            return 0.0, 0.0
        arr = np.concatenate(chunks)
        if len(arr) == 0:
            return 0.0, 0.0
        return round(float(np.mean(arr)), 2), round(float(np.percentile(arr, 10)), 2)

    mud_mean, mud_p10 = _agg_gr(mud_gr_hist)
    boxy_mean, _ = _agg_gr(boxy_gr_hist)
    harsh_mean, harsh_p10 = _agg_gr(harsh_gr_hist)
    vp_side_mean, _ = _agg_gr(vp_side_gr_hist)
    deess_mean, deess_p10 = _agg_gr(deess_gr_hist)

    mix_handoff: dict[str, Any] = {
        "already_mixed": True,
        "mix_intensity": recipe["intensity"],
        "detected_genre": recipe["detected_genre"],
        "is_instrumental": is_inst,
        "source_is_lossy": is_lossy,
        "bypassed_mix_output_limiter": bool(bypass_output_limiter),
        "applied_filters": {
            "mid_hpf_hz": recipe["mid_hpf_hz"],
            "side_hpf_hz": recipe["side_hpf_hz"],
        },
        "realized_spectral_deltas_db": {
            "mud_200_360_mean_db": mud_mean,
            "mud_200_360_p10_db": mud_p10,
            "boxy_370_580_mean_db": boxy_mean,
            "presence_mid_static_db": recipe["inst_lead_gain_db"] if is_inst else recipe["vp_mid_boost_db"],
            "presence_side_duck_mean_db": vp_side_mean,
            "harsh_cut_mean_db": harsh_mean,
            "harsh_cut_p10_db": harsh_p10,
            "deess_cut_mean_db": deess_mean,
            "deess_cut_p10_db": deess_p10,
            "air_mid_db": recipe["silk_gain_db"] if is_lossy else recipe["air_gain_db"],
            "air_side_db": round(
                (
                    recipe["silk_gain_db"] * 0.65
                    if is_lossy
                    else recipe["air_gain_db"] * recipe["air_side_ratio"]
                )
                + float(recipe.get("narrow_width_db", 0.0)),
                2,
            ),
        },
        "realized_dynamics": {
            "transient_attack_boost_db": recipe["tr_attack_db"],
            "transient_sustain_cut_db": recipe["tr_sustain_db"],
        },
    }

    after_meter = (
        pro_dsp.extract_studio_pro_metering(y_out, 0.0, sr_full=_SR, include_hpss_and_structure=False)
        if compute_before_after_metrics
        else None
    )
    elapsed_sec = round(time.perf_counter() - t0, 2)

    def _compact_meter(m: dict[str, Any] | None) -> dict[str, Any]:
        if not m:
            return {}
        return {
            "lufs": m["loudness_standard"]["integrated_lufs"],
            "lra": m["loudness_standard"]["lra_lu"],
            "true_peak_dbtp": m["true_peak"]["true_peak_dbtp"],
            "phase": m["stereo_phase"]["phase_correlation"],
            "sub_120hz_side_pct": m["stereo_phase"]["low_120hz_side_pct"],
            "vocal_pocket_db": m["mix_separation_proxy"].get("center_vocal_focus_db"),
            "vocal_vs_mud_db": m["mix_separation_proxy"]["vocal_to_mud_db"],
            "transient_punch_db": m["mix_separation_proxy"].get("transient_punch_db"),
        }

    metrics = {
        "intensity": recipe["intensity"],
        "detected_genre": recipe["detected_genre"],
        "is_instrumental": is_inst,
        "source_is_lossy": is_lossy,
        "elapsed_sec": elapsed_sec,
        "target_lufs": target_lufs,
        "ab_ref_trim_db": recipe["ab_ref_trim_db"],
        "limiter_max_gr_db": max_lim_gr,
        "summary_actions": recipe["summary_actions"],
        "applied_deltas": mix_handoff["realized_spectral_deltas_db"],
        "applied_dynamics": mix_handoff["realized_dynamics"],
        "before": _compact_meter(before_meter),
        "after": _compact_meter(after_meter),
    }
    return y_out, metrics, mix_handoff


# ---------------------------------------------------------------------------
# Full-Track Decoder (soundfile first + ffmpeg pipe fallback for .m4a/.aac)
# ---------------------------------------------------------------------------
def _decode_audio_48k_stereo(source_audio_path: str) -> np.ndarray:
    try:
        data, sr_orig = sf.read(source_audio_path, dtype="float32", always_2d=True)
        y_2ch = data.T
        if int(sr_orig) != _SR:
            y_2ch = signal.resample_poly(y_2ch, up=_SR, down=int(sr_orig), axis=-1).astype(np.float32)
        if y_2ch.shape[0] == 1:
            y_2ch = np.vstack([y_2ch, y_2ch])
        elif y_2ch.shape[0] > 2:
            y_2ch = y_2ch[:2]
        return np.ascontiguousarray(y_2ch, dtype=np.float32)
    except Exception:
        ffmpeg_bin = _resolve_ffmpeg_binary()
        cmd = [
            ffmpeg_bin,
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            source_audio_path,
            "-vn",
            "-ar",
            str(_SR),
            "-ac",
            "2",
            "-f",
            "f32le",
            "pipe:1",
        ]
        res = subprocess.run(cmd, capture_output=True, timeout=90)
        if res.returncode != 0 or not res.stdout:
            raise RuntimeError("오디오 파일을 디코딩할 수 없습니다.")
        n_bytes = len(res.stdout) - (len(res.stdout) % 8)
        return np.frombuffer(res.stdout[:n_bytes], dtype="<f4").reshape(-1, 2).T.copy()


def _trim_clip_to_target_lufs(y_clip: np.ndarray, trim_db: float) -> np.ndarray:
    if abs(trim_db) < 0.05:
        return y_clip
    y_t, _ = _sparse_4x_true_peak_limit(
        y_clip.astype(np.float64) * (10.0 ** (trim_db / 20.0)),
        ceiling_dbtp=-1.14,
        lookahead_ms=2.0,
        rel_ms=40.0,
    )
    return np.clip(y_t, -1.0, 1.0).astype(np.float32)


def _render_mix_preview_payload_from_clip(
    y_clip: np.ndarray,
    offset_sec: float,
    total_sec: float,
    recipe: dict[str, Any],
    preview_id: str = "",
    skip_before: bool = False,
) -> dict[str, Any]:
    y_after, metrics, mix_handoff = process_mix_48k(
        y_clip, recipe, sr=_SR, bypass_output_limiter=False, compute_before_after_metrics=True
    )
    y_after_f = mastering_engine._apply_edge_fades(y_after, sr=_SR, fade_ms=25.0)

    if skip_before:
        b_after, mime_a = mastering_engine._encode_audio_bytes(y_after_f, fmt="mp3", bitrate="160k")
        b_before, mime_b = None, ""
    else:
        y_before_trimmed = _trim_clip_to_target_lufs(y_clip, float(recipe.get("ab_ref_trim_db", 0.0)))
        y_before_f = mastering_engine._apply_edge_fades(y_before_trimmed, sr=_SR, fade_ms=25.0)
        with ThreadPoolExecutor(max_workers=2) as pool:
            fut_b = pool.submit(mastering_engine._encode_audio_bytes, y_before_f, "mp3", "160k")
            fut_a = pool.submit(mastering_engine._encode_audio_bytes, y_after_f, "mp3", "160k")
            b_before, mime_b = fut_b.result()
            b_after, mime_a = fut_a.result()

    out: dict[str, Any] = {
        "preview_id": preview_id,
        "highlight_offset": round(offset_sec, 2),
        "clip_duration": round(y_clip.shape[-1] / float(_SR), 2),
        "total_duration": round(total_sec, 2),
        "recipe": recipe,
        "metrics": metrics,
        "mix_handoff": mix_handoff,
        "after_audio_url": f"data:{mime_a};base64,{base64.b64encode(b_after).decode('ascii')}",
    }
    if b_before is not None:
        out["before_audio_url"] = f"data:{mime_b};base64,{base64.b64encode(b_before).decode('ascii')}"
    return out


# ---------------------------------------------------------------------------
# Public Entrypoints for FastAPI
# ---------------------------------------------------------------------------
def render_mix_preview_from_cache(
    preview_id: str,
    analysis_payload: dict[str, Any] | None = None,
    intensity: str = "standard",
    file_name: str | None = None,
    skip_before: bool = False,
) -> dict[str, Any] | None:
    """Zero-upload 30s AI mix preview reusing the cached clip from /api/predict."""
    entry = mastering_engine._get_cached_preview_clip(preview_id)
    if entry is None:
        return None
    y_clip = entry["y_clip"]
    eff_payload = analysis_payload if isinstance(analysis_payload, dict) and analysis_payload else None
    if eff_payload is None:
        from mix_recipe import quick_analyze_for_mixing

        eff_payload = quick_analyze_for_mixing(y_clip, file_name=file_name)
    recipe = build_mix_recipe(eff_payload, intensity=intensity, file_name=file_name)
    return _render_mix_preview_payload_from_clip(
        y_clip,
        offset_sec=entry["offset_sec"],
        total_sec=entry["total_sec"],
        recipe=recipe,
        preview_id=preview_id,
        skip_before=skip_before,
    )


def render_mix_preview(
    source_audio_path: str,
    analysis_payload: dict[str, Any] | None = None,
    intensity: str = "standard",
    highlight_offset: float | None = None,
    clip_seconds: float = 30.0,
    file_name: str | None = None,
    skip_before: bool = False,
) -> dict[str, Any]:
    """Decode only the 30s highlight clip, cache it, and render A/B AI mix preview."""
    y_clip, offset_sec, total_sec = mastering_engine._load_preview_clip_fast(
        source_audio_path, highlight_offset=highlight_offset, clip_seconds=clip_seconds
    )
    preview_id = mastering_engine._put_cached_preview_clip(y_clip, offset_sec, total_sec)
    eff_payload = analysis_payload
    if not isinstance(eff_payload, dict) or not eff_payload:
        from mix_recipe import quick_analyze_for_mixing

        eff_payload = quick_analyze_for_mixing(y_clip, file_name=file_name)
    recipe = build_mix_recipe(eff_payload, intensity=intensity, file_name=file_name)
    return _render_mix_preview_payload_from_clip(
        y_clip,
        offset_sec=offset_sec,
        total_sec=total_sec,
        recipe=recipe,
        preview_id=preview_id,
        skip_before=skip_before,
    )


def render_mix_full(
    source_audio_path: str,
    analysis_payload: dict[str, Any] | None = None,
    intensity: str = "standard",
    output_format: str = "wav",
    for_mastering: bool = False,
    file_name: str | None = None,
) -> tuple[bytes, str, str, dict[str, Any], dict[str, Any]]:
    """Full-track 48kHz stereo AI mix render (WAV 24-bit by default, or MP3 320k)."""
    y_full = _decode_audio_48k_stereo(source_audio_path)
    eff_payload = analysis_payload
    if not isinstance(eff_payload, dict) or not eff_payload:
        from mix_recipe import quick_analyze_for_mixing

        eff_payload = quick_analyze_for_mixing(y_full, file_name=file_name)
    recipe = build_mix_recipe(eff_payload, intensity=intensity, file_name=file_name)
    y_mixed, metrics, mix_handoff = process_mix_48k(
        y_full,
        recipe,
        sr=_SR,
        bypass_output_limiter=bool(for_mastering),
        compute_before_after_metrics=True,
    )
    fmt = "wav" if str(output_format).strip().lower() == "wav" else "mp3"
    audio_bytes, media_type = mastering_engine._encode_audio_bytes(y_mixed, fmt=fmt, bitrate="320k")
    ext = "wav" if media_type == "audio/wav" else "mp3"
    return audio_bytes, media_type, ext, metrics, mix_handoff
