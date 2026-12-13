"""
KKIRI MASTER — Production Adaptive Studio DSP Mastering Engine (Zero External API Cost)

Genre-independent, physics-driven 6-stage mastering chain (48kHz Stereo float64 internal):
  1. Subsonic Cleanup (28Hz Mid HPF) + M/S Bass Mono Tightening (115Hz Side HPF)
  2. Adaptive Studio Parametric Mastering EQ (RBJ Biquads, safely clamped)
  3. 3-Band Zero-Phase Complementary Linkwitz-Riley Glue Compression (140Hz / 2.8kHz)
  4. Safe M/S Stereo Polish (high-side sheen only when narrow, phase-guarded)
  5. 4x Oversampled Smooth Analog Soft-Clipper (transient shaving, zero aliasing)
  6. 4x Oversampled Lookahead True-Peak Mastering Limiter (-1.0 dBTP) + Exact LUFS Target

3x3 Intuitive Controls:
  - style:     "balanced" | "punch" | "bright"
  - intensity: "soft" (-11.5 LUFS) | "standard" (-9.5 LUFS) | "loud" (-8.2 LUFS)
"""

from __future__ import annotations

import base64
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
import math
import os
import re
import subprocess
import tempfile
import threading
import time
import uuid
from typing import Any

import librosa
import numpy as np
import soundfile as sf
from scipy import ndimage, signal

import pro_dsp
from deep_coach import _resolve_ffmpeg_binary

VALID_STYLES = ("balanced", "punch", "bright")
VALID_INTENSITIES = ("soft", "standard", "loud")
VALID_GENRES = ("auto", "k-pop", "hip-hop", "r-n-b", "edm", "rock", "acoustic")

_GENRE_ALIASES = {
    "auto": "auto",
    "k-pop": "k-pop",
    "kpop": "k-pop",
    "pop": "k-pop",
    "hip-hop": "hip-hop",
    "hiphop": "hip-hop",
    "rap": "hip-hop",
    "trap": "hip-hop",
    "r-n-b": "r-n-b",
    "rnb": "r-n-b",
    "soul": "r-n-b",
    "edm": "edm",
    "electronic": "edm",
    "dance": "edm",
    "house": "edm",
    "rock": "rock",
    "band": "rock",
    "metal": "rock",
    "acoustic": "acoustic",
    "ballad": "acoustic",
    "indie": "acoustic",
    "jazz": "acoustic",
    "folk": "acoustic",
    "singer-songwriter": "acoustic",
}

_GENRE_CONFIG = {
    "auto": {
        "bass_bias_db": 0.0,
        "mud_bias_db": 0.0,
        "vocal_bias_db": 0.0,
        "air_bias_db": 0.0,
        "width_bias_db": 0.0,
        "lufs_offset_db": 0.0,
        "low_ratio_add": 0.0,
    },
    "k-pop": {
        "bass_bias_db": 0.15,
        "mud_bias_db": -0.25,
        "vocal_bias_db": 0.35,
        "air_bias_db": 0.40,
        "width_bias_db": 0.15,
        "lufs_offset_db": 0.0,
        "low_ratio_add": 0.0,
    },
    "hip-hop": {
        "bass_bias_db": 0.65,
        "mud_bias_db": -0.20,
        "vocal_bias_db": 0.15,
        "air_bias_db": 0.10,
        "width_bias_db": 0.0,
        "lufs_offset_db": 0.20,
        "low_ratio_add": 0.20,
    },
    "r-n-b": {
        "bass_bias_db": 0.30,
        "mud_bias_db": 0.0,
        "vocal_bias_db": 0.30,
        "air_bias_db": -0.15,
        "width_bias_db": 0.20,
        "lufs_offset_db": -0.30,
        "low_ratio_add": 0.0,
    },
    "edm": {
        "bass_bias_db": 0.55,
        "mud_bias_db": -0.30,
        "vocal_bias_db": -0.15,
        "air_bias_db": 0.45,
        "width_bias_db": 0.30,
        "lufs_offset_db": 0.35,
        "low_ratio_add": 0.25,
    },
    "rock": {
        "bass_bias_db": 0.20,
        "mud_bias_db": -0.25,
        "vocal_bias_db": 0.20,
        "air_bias_db": 0.15,
        "width_bias_db": 0.10,
        "lufs_offset_db": 0.0,
        "low_ratio_add": 0.10,
    },
    "acoustic": {
        "bass_bias_db": -0.20,
        "mud_bias_db": -0.10,
        "vocal_bias_db": 0.25,
        "air_bias_db": 0.20,
        "width_bias_db": 0.15,
        "lufs_offset_db": -0.80,
        "low_ratio_add": -0.15,
    },
}


def normalize_master_genre(raw: str | None) -> str:
    clean = str(raw or "").strip().lower()
    return _GENRE_ALIASES.get(clean, "auto")

_INTENSITY_CONFIG = {
    "soft": {
        "target_lufs": -11.5,
        "mb_ratio_scale": 0.80,
        "soft_clip_thresh": 0.84,
        "max_drive_bump": 0.35,
    },
    "standard": {
        "target_lufs": -9.5,
        "mb_ratio_scale": 1.00,
        "soft_clip_thresh": 0.76,
        "max_drive_bump": 0.60,
    },
    "loud": {
        "target_lufs": -8.2,
        "mb_ratio_scale": 1.15,
        "soft_clip_thresh": 0.69,
        "max_drive_bump": 0.85,
    },
}

_STYLE_CONFIG = {
    "balanced": {
        "bass_bias_db": 0.0,
        "mud_bias_db": 0.0,
        "vocal_bias_db": 0.0,
        "air_bias_db": 0.0,
        "width_bias_db": 0.0,
        "low_ratio_add": 0.0,
        "clip_thresh_add": 0.0,
    },
    "punch": {
        "bass_bias_db": 1.2,
        "mud_bias_db": 0.25,     # keep slight low-mid warmth/body
        "vocal_bias_db": -0.15,
        "air_bias_db": -0.35,
        "width_bias_db": 0.15,
        "low_ratio_add": 0.45,   # tighter kick/bass punch
        "clip_thresh_add": -0.05,
    },
    "bright": {
        "bass_bias_db": -0.25,
        "mud_bias_db": -0.75,    # carve extra mud for crispness
        "vocal_bias_db": 0.75,   # bring lead vocal forward
        "air_bias_db": 1.05,     # open top-end sparkle
        "width_bias_db": 0.45,   # wider airy stereo
        "low_ratio_add": 0.0,
        "clip_thresh_add": 0.02,
    },
}


# ---------------------------------------------------------------------------
# RBJ Audio EQ Cookbook Biquad Designers (48kHz float64 SOS)
# ---------------------------------------------------------------------------
def _rbj_peaking_sos(sr: float, f0: float, gain_db: float, q: float) -> np.ndarray:
    if abs(gain_db) < 0.05:
        return np.array([[1.0, 0.0, 0.0, 1.0, 0.0, 0.0]], dtype=np.float64)
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * f0 / sr
    cw = math.cos(w0)
    sw = math.sin(w0)
    alpha = sw / (2.0 * q)
    b0 = 1.0 + alpha * A
    b1 = -2.0 * cw
    b2 = 1.0 - alpha * A
    a0 = 1.0 + alpha / A
    a1 = -2.0 * cw
    a2 = 1.0 - alpha / A
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]], dtype=np.float64)


def _rbj_lowshelf_sos(sr: float, f0: float, gain_db: float, slope: float = 0.7) -> np.ndarray:
    if abs(gain_db) < 0.05:
        return np.array([[1.0, 0.0, 0.0, 1.0, 0.0, 0.0]], dtype=np.float64)
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * f0 / sr
    cw = math.cos(w0)
    sw = math.sin(w0)
    alpha = sw / 2.0 * math.sqrt((A + 1.0 / A) * (1.0 / slope - 1.0) + 2.0)
    sq = 2.0 * math.sqrt(A) * alpha
    b0 = A * ((A + 1.0) - (A - 1.0) * cw + sq)
    b1 = 2.0 * A * ((A - 1.0) - (A + 1.0) * cw)
    b2 = A * ((A + 1.0) - (A - 1.0) * cw - sq)
    a0 = (A + 1.0) + (A - 1.0) * cw + sq
    a1 = -2.0 * ((A - 1.0) + (A + 1.0) * cw)
    a2 = (A + 1.0) + (A - 1.0) * cw - sq
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]], dtype=np.float64)


def _rbj_highshelf_sos(sr: float, f0: float, gain_db: float, slope: float = 0.7) -> np.ndarray:
    if abs(gain_db) < 0.05:
        return np.array([[1.0, 0.0, 0.0, 1.0, 0.0, 0.0]], dtype=np.float64)
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * f0 / sr
    cw = math.cos(w0)
    sw = math.sin(w0)
    alpha = sw / 2.0 * math.sqrt((A + 1.0 / A) * (1.0 / slope - 1.0) + 2.0)
    sq = 2.0 * math.sqrt(A) * alpha
    b0 = A * ((A + 1.0) + (A - 1.0) * cw + sq)
    b1 = -2.0 * A * ((A - 1.0) + (A + 1.0) * cw)
    b2 = A * ((A + 1.0) + (A - 1.0) * cw - sq)
    a0 = (A + 1.0) - (A - 1.0) * cw + sq
    a1 = 2.0 * ((A - 1.0) - (A + 1.0) * cw)
    a2 = (A + 1.0) - (A - 1.0) * cw - sq
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]], dtype=np.float64)


# ---------------------------------------------------------------------------
# Fast Highlight Detection & Spectral Profiling
# ---------------------------------------------------------------------------
def _detect_best_highlight_offset_mono(mono: np.ndarray, sr: int, clip_sec: float = 30.0) -> float:
    total_sec = len(mono) / float(sr)
    if total_sec <= clip_sec + 1.0:
        return 0.0
    hop = max(1, sr // 2)  # 0.5s resolution
    n_blk = len(mono) // hop
    if n_blk < 4:
        return 0.0
    blk_e = np.mean(mono[: n_blk * hop].reshape(n_blk, hop) ** 2, axis=1)
    win = max(2, int(round(clip_sec / 0.5)))
    if len(blk_e) <= win:
        return 0.0
    csum = np.concatenate(([0.0], np.cumsum(blk_e)))
    win_e = (csum[win:] - csum[:-win]) / float(win)
    # Slightly favor core body (12% ~ 85% of track) over outro noise
    s_idx = int(len(win_e) * 0.12)
    e_idx = max(s_idx + 1, int(len(win_e) * 0.85))
    best_i = s_idx + int(np.argmax(win_e[s_idx:e_idx]))
    return round(float(min(total_sec - clip_sec, best_i * 0.5)), 2)


def _detect_best_highlight_offset(y_2ch: np.ndarray, sr: int = 48000, clip_sec: float = 30.0) -> float:
    mono = 0.5 * (y_2ch[0] + y_2ch[1])
    return _detect_best_highlight_offset_mono(mono, sr=sr, clip_sec=clip_sec)


def _measure_band_profile_db(y_2ch: np.ndarray, sr: int = 48000) -> dict[str, float]:
    mono = 0.5 * (y_2ch[0] + y_2ch[1])
    rms_block = librosa.feature.rms(y=mono.astype(np.float32), frame_length=4096, hop_length=2048)[0]
    thresh = float(np.max(rms_block) * 0.18) if len(rms_block) else 0.0
    active_idx = np.where(rms_block >= thresh)[0]
    if len(active_idx) >= 8:
        chunks = [mono[i * 2048 : min(len(mono), i * 2048 + 2048)] for i in active_idx]
        active_sig = np.concatenate(chunks)
    else:
        active_sig = mono

    nperseg = min(8192, max(1024, len(active_sig) // 2))
    freqs, psd = signal.welch(active_sig, fs=sr, nperseg=nperseg, scaling="spectrum")
    df = freqs[1] - freqs[0]

    def _band_db(f_lo: float, f_hi: float) -> float:
        m = (freqs >= f_lo) & (freqs < f_hi)
        p = float(np.sum(psd[m]) * df) + 1e-18
        return 10.0 * math.log10(p)

    total = _band_db(25.0, 18000.0)
    return {
        "sub": round(_band_db(25.0, 65.0) - total, 2),
        "bass": round(_band_db(65.0, 145.0) - total, 2),
        "mud": round(_band_db(180.0, 420.0) - total, 2),
        "mid": round(_band_db(450.0, 1300.0) - total, 2),
        "presence": round(_band_db(1800.0, 4500.0) - total, 2),
        "harsh": round(_band_db(5000.0, 8500.0) - total, 2),
        "air": round(_band_db(10000.0, 16500.0) - total, 2),
    }


# ---------------------------------------------------------------------------
# Fast Vectorized Stereo-Linked Soft-Knee Compressor (1ms Control Rate)
# ---------------------------------------------------------------------------
def _smooth_env_1pole(x_ctrl: np.ndarray, att_ms: float, rel_ms: float, ctrl_sr: float = 1000.0) -> np.ndarray:
    a_att = math.exp(-1.0 / max(1e-3, att_ms * 1e-3 * ctrl_sr))
    a_rel = math.exp(-1.0 / max(1e-3, rel_ms * 1e-3 * ctrl_sr))
    out = np.empty_like(x_ctrl, dtype=np.float64)
    prev = float(x_ctrl[0]) if len(x_ctrl) else 0.0
    for i in range(len(x_ctrl)):
        v = float(x_ctrl[i])
        coeff = a_att if v > prev else a_rel
        prev = coeff * prev + (1.0 - coeff) * v
        out[i] = prev
    return out


def _compress_stereo_band(
    y: np.ndarray,
    sr: int,
    thresh_db: float,
    ratio: float,
    att_ms: float,
    rel_ms: float,
    knee_db: float = 4.0,
    makeup_ratio: float = 0.55,
) -> tuple[np.ndarray, float]:
    n = y.shape[-1]
    hop = max(1, sr // 1000)
    n_blk = (n + hop - 1) // hop
    pad = n_blk * hop - n
    y_pad = np.pad(y, ((0, 0), (0, pad))) if pad > 0 else y

    sq = 0.5 * (y_pad[0] ** 2 + y_pad[1] ** 2)
    rms_blk = np.sqrt(sq.reshape(n_blk, hop).mean(axis=1) + 1e-16)
    pk_blk = np.maximum(np.abs(y_pad[0]), np.abs(y_pad[1])).reshape(n_blk, hop).max(axis=1)
    det_blk = 0.72 * rms_blk + 0.28 * pk_blk

    env = _smooth_env_1pole(det_blk, att_ms=att_ms, rel_ms=rel_ms, ctrl_sr=sr / hop)
    env_db = 20.0 * np.log10(env + 1e-12)

    eff_ratio = max(1.05, ratio)
    over = env_db - thresh_db
    half_k = knee_db * 0.5
    gr_db = np.zeros_like(env_db)
    in_knee = (over > -half_k) & (over < half_k)
    above = over >= half_k
    gr_db[in_knee] = -((1.0 - 1.0 / eff_ratio) * ((over[in_knee] + half_k) ** 2) / (2.0 * knee_db))
    gr_db[above] = -(1.0 - 1.0 / eff_ratio) * over[above]
    gr_db = np.clip(gr_db, -4.2, 0.0)

    active_gr = gr_db[gr_db < -0.15]
    avg_gr = float(np.mean(active_gr)) if len(active_gr) else 0.0
    makeup_db = -avg_gr * makeup_ratio

    gain_blk = 10.0 ** ((gr_db + makeup_db) / 20.0)
    t_blk = (np.arange(n_blk, dtype=np.float64) + 0.5) * hop
    t_smp = np.arange(n, dtype=np.float64)
    gain_smp = np.interp(t_smp, t_blk, gain_blk)
    return y * gain_smp[np.newaxis, :], round(float(np.min(gr_db)), 2)


# ---------------------------------------------------------------------------
# Stage 5 & 6: 4x Oversampled Soft Clipper + Lookahead True-Peak Limiter
# ---------------------------------------------------------------------------
def _soft_clip_4x(y: np.ndarray, thresh: float = 0.76) -> np.ndarray:
    y4 = signal.resample_poly(y, up=4, down=1, axis=-1)
    ay = np.abs(y4)
    over = ay > thresh
    if np.any(over):
        head = max(1e-5, 1.0 - thresh)
        shaped = thresh + head * np.tanh((ay[over] - thresh) / head)
        y4[over] = np.sign(y4[over]) * shaped
    return signal.resample_poly(y4, up=1, down=4, axis=-1)[:, : y.shape[-1]]


def _soft_clip_and_limit_4x(
    y: np.ndarray,
    sr: int = 48000,
    clip_thresh: float | None = None,
    ceiling_dbtp: float = -1.05,
    lookahead_ms: float = 5.0,
    fast_rel_ms: float = 28.0,
    slow_rel_ms: float = 160.0,
) -> tuple[np.ndarray, float]:
    """Single-pass 4x oversampled soft-clipper + lookahead True-Peak limiter."""
    n = y.shape[-1]
    ceiling = 10.0 ** (ceiling_dbtp / 20.0)
    y4 = signal.resample_poly(y, up=4, down=1, axis=-1)
    if clip_thresh is not None:
        ay = np.abs(y4)
        over = ay > clip_thresh
        if np.any(over):
            head = max(1e-5, 1.0 - clip_thresh)
            shaped = clip_thresh + head * np.tanh((ay[over] - clip_thresh) / head)
            y4[over] = np.sign(y4[over]) * shaped

    sr4 = sr * 4
    n4 = y4.shape[-1]

    pk4 = np.maximum(np.abs(y4[0]), np.abs(y4[1]))
    win = max(3, int(round(lookahead_ms * 1e-3 * sr4)))
    if win % 2 == 0:
        win += 1
    pk_ahead = ndimage.maximum_filter1d(pk4, size=win, mode="nearest")

    hop4 = max(1, sr4 // 2000)
    n_blk = (n4 + hop4 - 1) // hop4
    pad4 = n_blk * hop4 - n4
    pk_pad = np.pad(pk_ahead, (0, pad4), mode="edge") if pad4 else pk_ahead
    pk_blk = pk_pad.reshape(n_blk, hop4).max(axis=1)

    req_gr_db = np.minimum(0.0, 20.0 * np.log10((ceiling + 1e-15) / (pk_blk + 1e-15)))
    gr_mag = -req_gr_db
    env_fast = _smooth_env_1pole(gr_mag, att_ms=1.2, rel_ms=fast_rel_ms, ctrl_sr=sr4 / hop4)
    env_slow = _smooth_env_1pole(gr_mag, att_ms=12.0, rel_ms=slow_rel_ms, ctrl_sr=sr4 / hop4)
    env_comb = np.maximum(gr_mag, np.maximum(env_fast * 0.85, env_slow * 0.65))
    gain_blk = 10.0 ** (-env_comb / 20.0)

    t_blk = (np.arange(n_blk, dtype=np.float64) + 0.5) * hop4
    t_smp = np.arange(n4, dtype=np.float64)
    gain4 = np.interp(t_smp, t_blk, gain_blk)

    instant_safe = np.minimum(1.0, ceiling / (pk_ahead + 1e-15))
    gain4 = np.minimum(gain4, instant_safe)

    sigma = max(1.0, 0.00035 * sr4)
    # 3-pass O(N) boxcar filter matches Gaussian variance sigma^2 ~12x faster than gaussian_filter1d on 192kHz tracks
    box_w = max(3, int(round(math.sqrt(4.0 * sigma * sigma + 1.0))) | 1)
    for _ in range(3):
        gain4 = ndimage.uniform_filter1d(gain4, size=box_w, mode="nearest")

    y4_lim = y4 * gain4[np.newaxis, :]
    y_out = signal.resample_poly(y4_lim, up=1, down=4, axis=-1)[:, :n]

    tp_check = pro_dsp._compute_true_peak(y_out.astype(np.float32))["true_peak_dbtp"]
    if tp_check > -1.0:
        trim = 10.0 ** ((-1.02 - tp_check) / 20.0)
        y_out = y_out * trim

    max_gr_db = round(float(-np.max(env_comb)), 2) if len(env_comb) else 0.0
    return y_out, max_gr_db


def _true_peak_limiter_4x(
    y: np.ndarray,
    sr: int = 48000,
    ceiling_dbtp: float = -1.05,
    lookahead_ms: float = 5.0,
    fast_rel_ms: float = 28.0,
    slow_rel_ms: float = 160.0,
) -> tuple[np.ndarray, float]:
    return _soft_clip_and_limit_4x(
        y,
        sr=sr,
        clip_thresh=None,
        ceiling_dbtp=ceiling_dbtp,
        lookahead_ms=lookahead_ms,
        fast_rel_ms=fast_rel_ms,
        slow_rel_ms=slow_rel_ms,
    )


def _apply_edge_fades(y: np.ndarray, sr: int = 48000, fade_ms: float = 20.0) -> np.ndarray:
    n_fade = min(int(round(fade_ms * 1e-3 * sr)), y.shape[-1] // 8)
    if n_fade <= 1:
        return y
    out = y.copy()
    ramp = np.linspace(0.0, 1.0, n_fade, dtype=out.dtype)
    out[:, :n_fade] *= ramp[np.newaxis, :]
    out[:, -n_fade:] *= ramp[::-1][np.newaxis, :]
    return out


# ---------------------------------------------------------------------------
# Core Mastering Processor (48kHz Stereo)
# ---------------------------------------------------------------------------
def process_master_dsp(
    y_in_48k: np.ndarray,
    style: str = "balanced",
    intensity: str = "standard",
    sr: int = 48000,
    genre: str = "auto",
    mix_handoff: dict[str, Any] | None = None,
) -> tuple[np.ndarray, dict[str, Any]]:
    t0 = time.perf_counter()
    style_k = style if style in VALID_STYLES else "balanced"
    inten_k = intensity if intensity in VALID_INTENSITIES else "standard"
    genre_k = normalize_master_genre(genre)
    st_cfg = _STYLE_CONFIG[style_k]
    in_cfg = _INTENSITY_CONFIG[inten_k]
    gn_cfg = _GENRE_CONFIG[genre_k]
    handoff = mix_handoff if isinstance(mix_handoff, dict) and mix_handoff.get("already_mixed") else None

    y = pro_dsp._normalize_channels_48k(y_in_48k, sr).astype(np.float64)
    if y.shape[0] == 1:
        y = np.vstack([y, y])

    before_meter = pro_dsp.extract_studio_pro_metering(
        y.astype(np.float32), 0.0, sr_full=48000, include_hpss_and_structure=False
    )
    before_lufs = float(before_meter["loudness_standard"]["integrated_lufs"])
    before_lra = float(before_meter["loudness_standard"]["lra_lu"])
    before_phase = float(before_meter["stereo_phase"]["phase_correlation"])
    before_voc = float(before_meter["mix_separation_proxy"].get("center_vocal_focus_db") or 5.0)
    before_mud = float(before_meter["mix_separation_proxy"]["vocal_to_mud_db"])
    bands = _measure_band_profile_db(y, sr=48000)

    # Smart target LUFS protection (never crush already-loud masters or delicate acoustic LRA)
    eff_target_lufs = float(in_cfg["target_lufs"])
    if inten_k == "standard" and before_lra >= 12.0:
        eff_target_lufs = -10.3
    eff_target_lufs = float(np.clip(eff_target_lufs + float(gn_cfg["lufs_offset_db"]), -12.5, -7.8))
    if before_lufs >= eff_target_lufs + 0.5:
        eff_target_lufs = min(before_lufs - 0.2, -7.8)

    # --- STAGE 1: Subsonic Cleanup (28Hz Mid) + M/S Sub-115Hz Mono Tightening ---
    mid = 0.5 * (y[0] + y[1])
    side = 0.5 * (y[0] - y[1])
    if handoff is not None:
        h_filters = handoff.get("applied_filters") or {}
        h_deltas = handoff.get("realized_spectral_deltas_db") or {}
        h_dyn = handoff.get("realized_dynamics") or {}
        h_mid_hpf = float(h_filters.get("mid_hpf_hz") or 0.0)
        h_side_hpf = float(h_filters.get("side_hpf_hz") or 0.0)
        h_lossy = bool(handoff.get("source_is_lossy", False))
        if h_mid_hpf < 26.0:
            mid = signal.sosfilt(signal.butter(2, 28.0, btype="high", fs=48000, output="sos"), mid)
        if h_side_hpf <= 0.0:
            side = signal.sosfilt(signal.butter(2, 115.0, btype="high", fs=48000, output="sos"), side)
        elif h_side_hpf < 105.0:
            # Gentle 1st-order 6 dB/oct trim instead of cascading 2nd-order LP/HP phase smear
            side = signal.sosfilt(signal.butter(1, 115.0, btype="high", fs=48000, output="sos"), side)
    else:
        h_deltas = {}
        h_dyn = {}
        h_lossy = False
        sos_hpf_mid = signal.butter(2, 28.0, btype="high", fs=48000, output="sos")
        sos_hpf_side = signal.butter(2, 115.0, btype="high", fs=48000, output="sos")
        mid = signal.sosfilt(sos_hpf_mid, mid)
        side = signal.sosfilt(sos_hpf_side, side)

    # --- STAGE 2: Adaptive Studio Parametric Mastering EQ (Safety-Clamped) ---
    bass_err = (-5.0) - bands["bass"]
    bass_gain = float(np.clip(bass_err * 0.35 + st_cfg["bass_bias_db"] + gn_cfg["bass_bias_db"], -1.5, 2.8))

    mud_excess = bands["mud"] - (-8.2)
    mud_raw = -(mud_excess * 0.45 + max(0.0, (-3.0 - before_mud) * 0.25)) + st_cfg["mud_bias_db"] + gn_cfg["mud_bias_db"]
    mud_cut = float(np.clip(mud_raw, -3.2, -0.2))

    pres_err = (-11.2) - bands["presence"]
    voc_raw = pres_err * 0.35 + max(0.0, (5.0 - before_voc) * 0.20) + st_cfg["vocal_bias_db"] + gn_cfg["vocal_bias_db"]
    voc_lift = float(np.clip(voc_raw, 0.0, 2.6))

    harsh_excess = bands["harsh"] - (-16.2)
    harsh_cut = -float(np.clip(harsh_excess * 0.40, 0.0, 1.8))

    air_err = (-22.5) - bands["air"]
    air_gain = float(np.clip(air_err * 0.32 + 0.55 + st_cfg["air_bias_db"] + gn_cfg["air_bias_db"], 0.0, 3.2))

    if handoff is not None:
        def _attenuate_against_mix(raw_g: float, realized_g: float, style_bias: float, cap_abs: float = 0.8) -> float:
            rem = max(0.0, abs(raw_g) - abs(realized_g)) * 0.35
            base = math.copysign(rem, raw_g) if rem > 0.0 else 0.0
            explicit_style = float(np.clip(style_bias * 0.55, -cap_abs, cap_abs)) if style_k != "balanced" else 0.0
            return base + explicit_style

        mud_realized = max(abs(float(h_deltas.get("mud_200_360_mean_db") or 0.0)), abs(float(h_deltas.get("mud_200_360_p10_db") or 0.0)) * 0.65)
        mud_cut = float(np.clip(_attenuate_against_mix(mud_cut, mud_realized, st_cfg["mud_bias_db"]), -1.5, 0.0))
        voc_lift = float(np.clip(_attenuate_against_mix(voc_lift, float(h_deltas.get("presence_mid_static_db") or 0.0), st_cfg["vocal_bias_db"]), 0.0, 1.2))
        harsh_realized = max(abs(float(h_deltas.get("harsh_cut_p10_db") or 0.0)), abs(float(h_deltas.get("deess_cut_p10_db") or 0.0)) * 0.4)
        harsh_cut = -float(np.clip(abs(_attenuate_against_mix(harsh_cut, harsh_realized, 0.0)), 0.0, 1.0))
        if h_lossy:
            air_gain = 0.0
        else:
            air_gain = float(np.clip(_attenuate_against_mix(air_gain, float(h_deltas.get("air_mid_db") or 0.0), st_cfg["air_bias_db"]), 0.0, 1.4))

    # Mid-channel vocal pocket lift
    mid = signal.sosfilt(_rbj_peaking_sos(48000, 2900.0, voc_lift, q=0.95), mid)

    # Stage 4: Phase-guarded M/S Stereo Polish above 420Hz
    side_width_db = 0.0
    if before_phase > 0.65:
        side_width_db = float(np.clip((before_phase - 0.63) * 5.8 + st_cfg["width_bias_db"] + gn_cfg["width_bias_db"], 0.4, 2.4))
        if handoff is not None:
            air_side_done = abs(float(h_deltas.get("air_side_db") or 0.0))
            side_width_db = float(np.clip(max(0.0, side_width_db - air_side_done), 0.0, 0.8))
        if side_width_db >= 0.05:
            side = signal.sosfilt(_rbj_highshelf_sos(48000, 420.0, side_width_db, slope=0.65), side)

    y = np.vstack([mid + side, mid - side])

    for sos in (
        _rbj_lowshelf_sos(48000, 62.0, bass_gain, slope=0.7),
        _rbj_peaking_sos(48000, 270.0, mud_cut, q=1.15),
        _rbj_peaking_sos(48000, 6200.0, harsh_cut, q=1.6),
        _rbj_highshelf_sos(48000, 11500.0, air_gain, slope=0.65),
    ):
        y = signal.sosfilt(sos, y, axis=-1)

    # Normalize to nominal -16 LUFS before multiband glue
    cur_lufs = float(pro_dsp._compute_loudness_standard(y.astype(np.float32))["integrated_lufs"])
    y = y * (10.0 ** ((-16.0 - cur_lufs) / 20.0))

    # --- STAGE 3: 3-Band Zero-Phase Complementary Linkwitz-Riley Glue Dynamics ---
    sos_lp1 = signal.butter(2, 140.0, btype="low", fs=48000, output="sos")
    sos_lp2 = signal.butter(2, 2800.0, btype="low", fs=48000, output="sos")
    b_low = signal.sosfiltfilt(sos_lp1, y, axis=-1)
    b_rest = y - b_low
    b_mid = signal.sosfiltfilt(sos_lp2, b_rest, axis=-1)
    b_high = b_rest - b_mid

    def _band_thresh(b: np.ndarray, offset_db: float) -> float:
        rms_b = np.sqrt(np.mean(0.5 * (b[0] ** 2 + b[1] ** 2)) + 1e-16)
        return float(20.0 * math.log10(rms_b) + offset_db)

    r_sc = float(in_cfg["mb_ratio_scale"])
    if handoff is not None:
        thresh_bump = 1.2
        slope_relax = 0.60
        tr_att_done = max(0.0, float(h_dyn.get("transient_attack_boost_db") or 0.0))
        att_extra_ms = 10.0 + 2.0 * tr_att_done
    else:
        thresh_bump = 0.0
        slope_relax = 1.00
        att_extra_ms = 0.0

    def _eff_ratio(raw_r: float) -> float:
        base_r = max(1.15, raw_r)
        if slope_relax >= 0.99:
            return base_r
        slope = (1.0 - 1.0 / base_r) * slope_relax
        return 1.0 / max(0.15, 1.0 - slope)

    b_low_c, gr_low = _compress_stereo_band(
        b_low,
        48000,
        _band_thresh(b_low, 1.4 + thresh_bump),
        ratio=_eff_ratio((2.1 + st_cfg["low_ratio_add"] + gn_cfg["low_ratio_add"]) * r_sc),
        att_ms=26.0 + att_extra_ms,
        rel_ms=145.0,
        makeup_ratio=0.55,
    )
    b_mid_c, gr_mid = _compress_stereo_band(
        b_mid,
        48000,
        _band_thresh(b_mid, 2.0 + thresh_bump),
        ratio=_eff_ratio(1.8 * r_sc),
        att_ms=18.0 + att_extra_ms,
        rel_ms=115.0,
        makeup_ratio=0.55,
    )
    b_high_c, gr_high = _compress_stereo_band(
        b_high,
        48000,
        _band_thresh(b_high, 1.0 + thresh_bump),
        ratio=_eff_ratio(1.7 * r_sc),
        att_ms=10.0 + att_extra_ms * 0.5,
        rel_ms=80.0,
        makeup_ratio=0.45,
    )
    y = b_low_c + b_mid_c + b_high_c

    # --- STAGE 5 & 6: Iterative Gain Staging -> 4x Soft-Clipper -> 4x True-Peak Limiter ---
    cur_lufs = float(pro_dsp._compute_loudness_standard(y.astype(np.float32))["integrated_lufs"])
    drive_db = eff_target_lufs - cur_lufs + float(in_cfg["max_drive_bump"])
    clip_bump = 0.04 if handoff is not None else 0.0
    clip_th = float(np.clip(in_cfg["soft_clip_thresh"] + st_cfg["clip_thresh_add"] + clip_bump, 0.64, 0.90))

    y_master = y
    lim_max_gr = 0.0
    for _ in range(4):
        y_drv = y * (10.0 ** (drive_db / 20.0))
        y_lim, lim_max_gr = _soft_clip_and_limit_4x(
            y_drv, sr=48000, clip_thresh=clip_th, ceiling_dbtp=-1.05
        )
        out_lufs = float(pro_dsp._compute_loudness_standard(y_lim.astype(np.float32))["integrated_lufs"])
        err = eff_target_lufs - out_lufs
        y_master = y_lim
        if abs(err) <= 0.18:
            break
        drive_db += float(np.clip(err * 0.9, -3.0, 3.0))

    after_meter = pro_dsp.extract_studio_pro_metering(
        y_master.astype(np.float32), 0.0, sr_full=48000, include_hpss_and_structure=False
    )
    elapsed_sec = round(time.perf_counter() - t0, 2)

    metrics = {
        "style": style_k,
        "intensity": inten_k,
        "genre": genre_k,
        "handoff_protected": handoff is not None,
        "elapsed_sec": elapsed_sec,
        "target_lufs": round(eff_target_lufs, 2),
        "limiter_max_gr_db": lim_max_gr,
        "applied_eq": {
            "bass_shelf_62hz_db": round(bass_gain, 2),
            "mud_cut_270hz_db": round(mud_cut, 2),
            "mid_vocal_2900hz_db": round(voc_lift, 2),
            "harsh_guard_6200hz_db": round(harsh_cut, 2),
            "air_shelf_11500hz_db": round(air_gain, 2),
            "side_width_shelf_db": round(side_width_db, 2),
        },
        "multiband_max_gr_db": {"low": gr_low, "mid": gr_mid, "high": gr_high},
        "before": {
            "lufs": before_meter["loudness_standard"]["integrated_lufs"],
            "lra": before_meter["loudness_standard"]["lra_lu"],
            "true_peak_dbtp": before_meter["true_peak"]["true_peak_dbtp"],
            "phase": before_meter["stereo_phase"]["phase_correlation"],
            "sub_120hz_side_pct": before_meter["stereo_phase"]["low_120hz_side_pct"],
            "vocal_pocket_db": before_meter["mix_separation_proxy"].get("center_vocal_focus_db"),
            "vocal_vs_mud_db": before_meter["mix_separation_proxy"]["vocal_to_mud_db"],
        },
        "after": {
            "lufs": after_meter["loudness_standard"]["integrated_lufs"],
            "lra": after_meter["loudness_standard"]["lra_lu"],
            "true_peak_dbtp": after_meter["true_peak"]["true_peak_dbtp"],
            "phase": after_meter["stereo_phase"]["phase_correlation"],
            "sub_120hz_side_pct": after_meter["stereo_phase"]["low_120hz_side_pct"],
            "vocal_pocket_db": after_meter["mix_separation_proxy"].get("center_vocal_focus_db"),
            "vocal_vs_mud_db": after_meter["mix_separation_proxy"]["vocal_to_mud_db"],
        },
    }
    return np.clip(y_master, -1.0, 1.0), metrics


def _make_loudness_matched_before(y_orig_48k: np.ndarray, target_lufs: float) -> np.ndarray:
    y = pro_dsp._normalize_channels_48k(y_orig_48k, 48000).astype(np.float64)
    if y.shape[0] == 1:
        y = np.vstack([y, y])
    cur_lufs = float(pro_dsp._compute_loudness_standard(y.astype(np.float32))["integrated_lufs"])
    drive_db = target_lufs - cur_lufs
    y_out = y
    for _ in range(3):
        y_drv = y * (10.0 ** (drive_db / 20.0))
        y_lim, _ = _true_peak_limiter_4x(y_drv, sr=48000, ceiling_dbtp=-1.05)
        out_lufs = float(pro_dsp._compute_loudness_standard(y_lim.astype(np.float32))["integrated_lufs"])
        y_out = y_lim
        err = target_lufs - out_lufs
        if abs(err) <= 0.22:
            break
        drive_db += float(np.clip(err, -2.5, 2.5))
    return np.clip(y_out, -1.0, 1.0)


def _encode_audio_bytes(y_2ch_48k: np.ndarray, fmt: str = "mp3", bitrate: str = "192k") -> tuple[bytes, str]:
    """Encode 48kHz stereo float array to MP3 (via ffmpeg) or 24-bit WAV (Zero-Retention temp)."""
    fmt_norm = "wav" if str(fmt).lower() == "wav" else "mp3"
    y_clamped = np.clip(y_2ch_48k, -1.0, 1.0).astype(np.float32)

    tmp_wav = None
    tmp_mp3 = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as f_wav:
            tmp_wav = f_wav.name
        sf.write(tmp_wav, y_clamped.T, 48000, subtype="PCM_24")

        if fmt_norm == "wav":
            with open(tmp_wav, "rb") as f:
                return f.read(), "audio/wav"

        ffmpeg_bin = _resolve_ffmpeg_binary()
        with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as f_mp3:
            tmp_mp3 = f_mp3.name

        cmd = [
            ffmpeg_bin,
            "-y",
            "-loglevel",
            "error",
            "-i",
            tmp_wav,
            "-vn",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-c:a",
            "libmp3lame",
            "-b:a",
            bitrate,
            tmp_mp3,
        ]
        res = subprocess.run(cmd, capture_output=True, timeout=60)
        if res.returncode != 0:
            # Graceful fallback to WAV if ffmpeg mp3 encoder fails
            with open(tmp_wav, "rb") as f:
                return f.read(), "audio/wav"
        with open(tmp_mp3, "rb") as f:
            return f.read(), "audio/mpeg"
    finally:
        for p in (tmp_wav, tmp_mp3):
            if p and os.path.exists(p):
                try:
                    os.unlink(p)
                except OSError:
                    pass


# ---------------------------------------------------------------------------
# Fast 30s Seek-Decode + Zero-Retention LRU Clip Cache (TTL 15 min)
# ---------------------------------------------------------------------------
_PREVIEW_CACHE_LOCK = threading.Lock()
_PREVIEW_CLIP_CACHE: OrderedDict[str, dict[str, Any]] = OrderedDict()
_PREVIEW_CACHE_MAX_ITEMS = 12
_PREVIEW_CACHE_TTL_SEC = 900.0
_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")


def _parse_ffmpeg_duration_sec(stderr_text: str) -> float | None:
    m = _DURATION_RE.search(stderr_text or "")
    if not m:
        return None
    try:
        hrs = float(m.group(1))
        mins = float(m.group(2))
        secs = float(m.group(3))
        val = hrs * 3600.0 + mins * 60.0 + secs
        return val if val > 0.0 else None
    except Exception:
        return None


def _ffmpeg_decode_clip_48k(source_audio_path: str, offset_sec: float, clip_sec: float) -> tuple[np.ndarray, float | None]:
    ffmpeg_bin = _resolve_ffmpeg_binary()
    cmd = [
        ffmpeg_bin,
        "-hide_banner",
        "-ss",
        f"{max(0.0, float(offset_sec)):.3f}",
        "-t",
        f"{max(1.0, float(clip_sec)):.3f}",
        "-i",
        source_audio_path,
        "-vn",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-f",
        "f32le",
        "pipe:1",
    ]
    res = subprocess.run(cmd, capture_output=True, timeout=45)
    stderr_str = res.stderr.decode("utf-8", errors="ignore")
    total_sec = _parse_ffmpeg_duration_sec(stderr_str)
    if res.returncode != 0 or not res.stdout:
        raise RuntimeError(f"ffmpeg clip decode failed: {stderr_str[:200]}")
    n_bytes = len(res.stdout) - (len(res.stdout) % 8)
    if n_bytes < 8:
        raise RuntimeError("ffmpeg clip decode returned empty audio")
    pcm = np.frombuffer(res.stdout[:n_bytes], dtype="<f4").reshape(-1, 2).T.copy()
    return pcm, total_sec


def _ffmpeg_scan_8k_mono(source_audio_path: str) -> np.ndarray:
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
        "8000",
        "-ac",
        "1",
        "-f",
        "f32le",
        "pipe:1",
    ]
    res = subprocess.run(cmd, capture_output=True, timeout=45)
    if res.returncode != 0 or not res.stdout:
        raise RuntimeError("ffmpeg 8k scan failed")
    n_bytes = len(res.stdout) - (len(res.stdout) % 4)
    return np.frombuffer(res.stdout[:n_bytes], dtype="<f4").copy()


def _load_preview_clip_fast(
    source_audio_path: str,
    highlight_offset: float | None = None,
    clip_seconds: float = 30.0,
) -> tuple[np.ndarray, float, float]:
    """Decode only the 30s highlight clip at 48kHz stereo (~0.1-0.25s via ffmpeg), falling back to librosa."""
    try:
        if highlight_offset is not None and float(highlight_offset) >= 0.0:
            req_off = float(highlight_offset)
            y_clip, total_sec = _ffmpeg_decode_clip_48k(source_audio_path, req_off, clip_seconds)
            if total_sec is not None and total_sec > 0.0:
                clip_sec = min(float(clip_seconds), max(4.0, total_sec))
                if req_off > max(0.0, total_sec - clip_sec) and y_clip.shape[-1] < int(48000 * min(clip_sec - 1.0, 10.0)):
                    safe_off = float(max(0.0, total_sec - clip_sec))
                    y_clip, _ = _ffmpeg_decode_clip_48k(source_audio_path, safe_off, clip_sec)
                    return y_clip, safe_off, total_sec
                return y_clip, req_off, total_sec

        mono_8k = _ffmpeg_scan_8k_mono(source_audio_path)
        total_sec = len(mono_8k) / 8000.0
        if total_sec >= 2.0:
            clip_sec = min(float(clip_seconds), max(4.0, total_sec))
            if highlight_offset is not None and 0.0 <= float(highlight_offset) < max(0.0, total_sec - 4.0):
                offset_sec = float(min(float(highlight_offset), max(0.0, total_sec - clip_sec)))
            else:
                offset_sec = _detect_best_highlight_offset_mono(mono_8k, sr=8000, clip_sec=clip_sec)
            y_clip, _ = _ffmpeg_decode_clip_48k(source_audio_path, offset_sec, clip_sec)
            if y_clip.shape[-1] >= 48000 * 2:
                return y_clip, offset_sec, total_sec
    except Exception:
        pass

    # Fallback: full librosa load
    y_raw, sr = librosa.load(source_audio_path, sr=48000, mono=False)
    y_full = pro_dsp._normalize_channels_48k(y_raw, sr)
    if y_full.shape[0] == 1:
        y_full = np.vstack([y_full, y_full])

    total_sec = y_full.shape[-1] / 48000.0
    clip_sec = min(float(clip_seconds), max(4.0, total_sec))
    if highlight_offset is not None and 0.0 <= highlight_offset < max(0.0, total_sec - 4.0):
        offset_sec = float(min(highlight_offset, max(0.0, total_sec - clip_sec)))
    else:
        offset_sec = _detect_best_highlight_offset(y_full, sr=48000, clip_sec=clip_sec)

    s_idx = int(round(offset_sec * 48000))
    e_idx = min(y_full.shape[-1], s_idx + int(round(clip_sec * 48000)))
    y_clip = y_full[:, s_idx:e_idx]
    if y_clip.shape[-1] < 48000 * 2:
        y_clip = y_full[:, : min(y_full.shape[-1], int(round(clip_sec * 48000)))]
        offset_sec = 0.0
    return y_clip, offset_sec, total_sec


def _put_cached_preview_clip(y_clip: np.ndarray, offset_sec: float, total_sec: float) -> str:
    now = time.time()
    pid = uuid.uuid4().hex
    with _PREVIEW_CACHE_LOCK:
        expired = [k for k, v in _PREVIEW_CLIP_CACHE.items() if now - v["ts"] > _PREVIEW_CACHE_TTL_SEC]
        for k in expired:
            _PREVIEW_CLIP_CACHE.pop(k, None)
        while len(_PREVIEW_CLIP_CACHE) >= _PREVIEW_CACHE_MAX_ITEMS:
            _PREVIEW_CLIP_CACHE.popitem(last=False)
        _PREVIEW_CLIP_CACHE[pid] = {
            "y_clip": np.asarray(y_clip, dtype=np.float32),
            "offset_sec": float(offset_sec),
            "total_sec": float(total_sec),
            "ts": now,
        }
    return pid


def _get_cached_preview_clip(preview_id: str) -> dict[str, Any] | None:
    if not preview_id:
        return None
    now = time.time()
    with _PREVIEW_CACHE_LOCK:
        entry = _PREVIEW_CLIP_CACHE.get(preview_id)
        if not entry:
            return None
        if now - entry["ts"] > _PREVIEW_CACHE_TTL_SEC:
            _PREVIEW_CLIP_CACHE.pop(preview_id, None)
            return None
        entry["ts"] = now
        _PREVIEW_CLIP_CACHE.move_to_end(preview_id)
        return entry


def _render_preview_payload_from_clip(
    y_clip: np.ndarray,
    offset_sec: float,
    total_sec: float,
    style: str = "balanced",
    intensity: str = "standard",
    preview_id: str = "",
    skip_before: bool = False,
    genre: str = "auto",
    mix_handoff: dict[str, Any] | None = None,
) -> dict[str, Any]:
    y_master, metrics = process_master_dsp(
        y_clip,
        style=style,
        intensity=intensity,
        sr=48000,
        genre=genre,
        mix_handoff=mix_handoff,
    )
    y_after_f = _apply_edge_fades(y_master, sr=48000, fade_ms=25.0)

    if skip_before:
        b_after, mime_a = _encode_audio_bytes(y_after_f, fmt="mp3", bitrate="160k")
        b_before, mime_b = None, ""
    else:
        y_before_f = _apply_edge_fades(y_clip, sr=48000, fade_ms=25.0)
        with ThreadPoolExecutor(max_workers=2) as pool:
            fut_b = pool.submit(_encode_audio_bytes, y_before_f, "mp3", "160k")
            fut_a = pool.submit(_encode_audio_bytes, y_after_f, "mp3", "160k")
            b_before, mime_b = fut_b.result()
            b_after, mime_a = fut_a.result()

    out: dict[str, Any] = {
        "preview_id": preview_id,
        "highlight_offset": round(offset_sec, 2),
        "clip_duration": round(y_clip.shape[-1] / 48000.0, 2),
        "total_duration": round(total_sec, 2),
        "metrics": metrics,
        "after_audio_url": f"data:{mime_a};base64,{base64.b64encode(b_after).decode('ascii')}",
    }
    if b_before is not None:
        out["before_audio_url"] = f"data:{mime_b};base64,{base64.b64encode(b_before).decode('ascii')}"
    return out


# ---------------------------------------------------------------------------
# Public Entrypoints for FastAPI
# ---------------------------------------------------------------------------
def cache_preview_clip_from_full_48k(
    y_full_48k: np.ndarray,
    highlight_offset: float | None,
    total_sec: float,
    clip_seconds: float = 30.0,
) -> str | None:
    """Slice and cache a 30s 48kHz stereo clip from an already-decoded track array (~1ms)."""
    try:
        y_2ch = pro_dsp._normalize_channels_48k(y_full_48k, 48000)
        if y_2ch.shape[0] == 1:
            y_2ch = np.vstack([y_2ch, y_2ch])
        n_total = y_2ch.shape[-1]
        if n_total < 48000 * 2:
            return None
        dur = total_sec if total_sec > 0 else (n_total / 48000.0)
        clip_sec = min(float(clip_seconds), max(4.0, dur))
        if highlight_offset is not None and 0.0 <= float(highlight_offset) < max(0.0, dur - 4.0):
            offset_sec = float(min(float(highlight_offset), max(0.0, dur - clip_sec)))
        else:
            offset_sec = _detect_best_highlight_offset(y_2ch, sr=48000, clip_sec=clip_sec)
        s_idx = int(round(offset_sec * 48000))
        e_idx = min(n_total, s_idx + int(round(clip_sec * 48000)))
        y_clip = y_2ch[:, s_idx:e_idx]
        if y_clip.shape[-1] < 48000 * 2:
            y_clip = y_2ch[:, : min(n_total, int(round(clip_sec * 48000)))]
            offset_sec = 0.0
        return _put_cached_preview_clip(y_clip, offset_sec, dur)
    except Exception:
        return None


def render_master_preview(
    source_audio_path: str,
    style: str = "balanced",
    intensity: str = "standard",
    highlight_offset: float | None = None,
    clip_seconds: float = 30.0,
    genre: str = "auto",
    mix_handoff: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Free 30-second A/B preview mastering (~1.5-2.5s CPU, ~11MB RAM).
    Returns synced before / after audio data URLs + preview_id + exact studio metrics.
    """
    y_clip, offset_sec, total_sec = _load_preview_clip_fast(
        source_audio_path, highlight_offset=highlight_offset, clip_seconds=clip_seconds
    )
    preview_id = _put_cached_preview_clip(y_clip, offset_sec, total_sec)
    return _render_preview_payload_from_clip(
        y_clip,
        offset_sec=offset_sec,
        total_sec=total_sec,
        style=style,
        intensity=intensity,
        preview_id=preview_id,
        skip_before=False,
        genre=genre,
        mix_handoff=mix_handoff,
    )


def render_master_preview_from_cache(
    preview_id: str,
    style: str = "balanced",
    intensity: str = "standard",
    skip_before: bool = False,
    genre: str = "auto",
    mix_handoff: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Fast-path 30s preview re-master using cached 48kHz clip (0 upload / 0 decode)."""
    entry = _get_cached_preview_clip(preview_id)
    if entry is None:
        return None
    return _render_preview_payload_from_clip(
        entry["y_clip"],
        offset_sec=entry["offset_sec"],
        total_sec=entry["total_sec"],
        style=style,
        intensity=intensity,
        preview_id=preview_id,
        skip_before=skip_before,
        genre=genre,
        mix_handoff=mix_handoff,
    )


def render_master_full(
    source_audio_path: str,
    style: str = "balanced",
    intensity: str = "standard",
    output_format: str = "mp3",
    genre: str = "auto",
    mix_handoff: dict[str, Any] | None = None,
) -> tuple[bytes, str, str, dict[str, Any]]:
    """
    Paid full-track mastering render (WAV 24-bit/48kHz or MP3 320kbps).
    Returns (audio_bytes, media_type, ext, metrics).
    """
    y_raw, sr = librosa.load(source_audio_path, sr=48000, mono=False)
    y_full = pro_dsp._normalize_channels_48k(y_raw, sr)
    if y_full.shape[0] == 1:
        y_full = np.vstack([y_full, y_full])

    y_master, metrics = process_master_dsp(
        y_full,
        style=style,
        intensity=intensity,
        sr=48000,
        genre=genre,
        mix_handoff=mix_handoff,
    )
    fmt = "wav" if str(output_format).lower() == "wav" else "mp3"
    audio_bytes, media_type = _encode_audio_bytes(y_master, fmt=fmt, bitrate="320k")
    ext = "wav" if media_type == "audio/wav" else "mp3"
    return audio_bytes, media_type, ext, metrics
