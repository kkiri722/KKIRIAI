"""Pure, genre-calibrated Studio Engine A/B scoring logic & Tonal Balance Corridors."""

from __future__ import annotations

import os
from typing import Any

import numpy as np

LOSSY_AUDIO_EXTS = {".mp3", ".m4a", ".aac", ".ogg", ".opus", ".wma"}


def is_lossy_filename(file_name: str | None) -> bool:
    if not file_name:
        return False
    ext = os.path.splitext(str(file_name).strip().lower())[1]
    return ext in LOSSY_AUDIO_EXTS


GENRE_LUFS_TARGETS: dict[str, float] = {
    "edm": -7.0,
    "k-pop": -7.8,
    "rock": -8.0,
    "pop": -8.5,
    "hip-hop": -8.2,
    "r-n-b": -9.5,
    "indie": -10.0,
    "acoustic": -12.0,
    "jazz": -13.0,
}

GENRE_AIR_MIN_PCT: dict[str, float] = {
    "acoustic": 2.8,
    "jazz": 2.5,
    "r-n-b": 3.8,
    "indie": 4.0,
    "hip-hop": 4.2,
}

GENRE_SUB_MAX_PCT: dict[str, float] = {
    "hip-hop": 33.0,
    "edm": 32.0,
    "k-pop": 27.5,
    "pop": 27.0,
    "r-n-b": 28.0,
}

GENRE_STRUCTURE_TARGETS: dict[str, tuple[float, float]] = {
    "edm": (0.74, 0.84),
    "k-pop": (0.72, 0.78),
    "pop": (0.68, 0.74),
    "hip-hop": (0.74, 0.68),
    "rock": (0.54, 0.80),
    "r-n-b": (0.64, 0.58),
    "indie": (0.58, 0.58),
    "acoustic": (0.48, 0.44),
    "jazz": (0.54, 0.44),
}

# Universal iZotope TBC2-style pink-noise (-3dB/oct) relative corridors anchored to Mid (0.0 dB)
_CORRIDOR_POP_KPOP = {
    "sub_20_80": (-2.0, 9.0),
    "bass_80_250": (-3.0, 5.5),
    "low_mid_250_500": (-3.0, 2.5),
    "hi_mid_2000_6000": (-6.5, 1.0),
    "air_6000_14000": (-11.5, -0.5),
}
_CORRIDOR_HIPHOP_EDM = {
    "sub_20_80": (1.0, 13.5),
    "bass_80_250": (-2.0, 6.5),
    "low_mid_250_500": (-3.5, 2.5),
    "hi_mid_2000_6000": (-7.0, 1.0),
    "air_6000_14000": (-11.5, -0.5),
}
_CORRIDOR_ROCK = {
    "sub_20_80": (-4.0, 7.0),
    "bass_80_250": (-2.5, 5.5),
    "low_mid_250_500": (-2.5, 3.0),
    "hi_mid_2000_6000": (-5.5, 2.0),
    "air_6000_14000": (-11.5, -1.0),
}
_CORRIDOR_RNB_INDIE = {
    "sub_20_80": (-3.0, 9.0),
    "bass_80_250": (-3.0, 5.5),
    "low_mid_250_500": (-3.0, 3.0),
    "hi_mid_2000_6000": (-7.0, 0.5),
    "air_6000_14000": (-12.5, -1.0),
}
_CORRIDOR_ACOUSTIC_JAZZ = {
    "sub_20_80": (-14.0, 4.0),
    "bass_80_250": (-5.0, 4.5),
    "low_mid_250_500": (-3.0, 3.5),
    "hi_mid_2000_6000": (-7.5, 0.5),
    "air_6000_14000": (-13.5, -1.5),
}

GENRE_TONAL_CORRIDORS: dict[str, dict[str, tuple[float, float]]] = {
    "k-pop": _CORRIDOR_POP_KPOP,
    "pop": _CORRIDOR_POP_KPOP,
    "hip-hop": _CORRIDOR_HIPHOP_EDM,
    "edm": _CORRIDOR_HIPHOP_EDM,
    "rock": _CORRIDOR_ROCK,
    "r-n-b": _CORRIDOR_RNB_INDIE,
    "indie": _CORRIDOR_RNB_INDIE,
    "acoustic": _CORRIDOR_ACOUSTIC_JAZZ,
    "jazz": _CORRIDOR_ACOUSTIC_JAZZ,
}

_CORRIDOR_BAND_WEIGHTS = {
    "sub_20_80": 2.4,
    "bass_80_250": 2.8,
    "low_mid_250_500": 4.2,
    "hi_mid_2000_6000": 5.2,
    "air_6000_14000": 3.4,
}


def evaluate_tonal_corridor(
    tonal_balance_pink: dict[str, Any] | None,
    genre_lower: str,
    is_lossy: bool = False,
) -> dict[str, Any]:
    """
    Evaluate 48kHz pink-noise relative tonal curve against universal genre corridors.
    Returns per-band status ('OK'|'LOW'|'HIGH'), delta_db, tonal_score (0..100),
    and clamped safe DSP adjustment hints (±1.0 to ±2.5 dB).
    """
    if not isinstance(tonal_balance_pink, dict) or not tonal_balance_pink:
        return {
            "available": False,
            "tonal_score": 85.0,
            "bands": {},
            "recommended_dsp_hints": [],
        }

    corridor = GENRE_TONAL_CORRIDORS.get((genre_lower or "pop").lower(), _CORRIDOR_POP_KPOP)
    key_map = {
        "sub_20_80": "sub_20_80_db",
        "bass_80_250": "bass_80_250_db",
        "low_mid_250_500": "low_mid_250_500_db",
        "hi_mid_2000_6000": "hi_mid_2000_6000_db",
        "air_6000_14000": "air_6000_14000_db" if is_lossy else "air_6000_16000_db",
    }

    bands: dict[str, dict[str, Any]] = {}
    penalty_sum = 0.0
    hints: list[dict[str, Any]] = []

    for band_key, (raw_lo, raw_hi) in corridor.items():
        lo = raw_lo - 1.0 if (is_lossy and band_key == "air_6000_14000") else raw_lo
        hi = raw_hi
        src_field = key_map[band_key]
        val = tonal_balance_pink.get(src_field)
        if val is None and band_key == "air_6000_14000":
            val = tonal_balance_pink.get("air_6000_14000_db")
        if val is None:
            continue
        v = float(val)
        if v < lo:
            delta = round(v - lo, 2)
            status = "LOW"
            dev = abs(delta)
        elif v > hi:
            delta = round(v - hi, 2)
            status = "HIGH"
            dev = abs(delta)
        else:
            delta = 0.0
            status = "OK"
            dev = 0.0

        bands[band_key] = {
            "value_db": round(v, 1),
            "target_lo": round(lo, 1),
            "target_hi": round(hi, 1),
            "delta_db": delta,
            "status": status,
        }
        if dev > 0.0:
            penalty_sum += min(32.0, dev * _CORRIDOR_BAND_WEIGHTS.get(band_key, 3.0))

    # Build safe clamped DSP hints (±1.0 to ±2.5 dB) for Deep Coach & AI Mixing
    lm = bands.get("low_mid_250_500")
    if lm and lm["status"] == "HIGH":
        cut = round(-float(np.clip(1.0 + lm["delta_db"] * 0.45, 1.0, 2.5)), 1)
        hints.append({"band": "low_mid_250_500", "action": "cut", "suggested_db": cut, "freq_range_hz": "220-400"})
    hm = bands.get("hi_mid_2000_6000")
    if hm and hm["status"] == "LOW":
        boost = round(float(np.clip(1.0 + abs(hm["delta_db"]) * 0.35, 1.0, 2.5)), 1)
        hints.append({"band": "hi_mid_2000_6000", "action": "boost_mid", "suggested_db": boost, "freq_range_hz": "2500-4000"})
    elif hm and hm["status"] == "HIGH":
        cut = round(-float(np.clip(1.0 + hm["delta_db"] * 0.45, 1.0, 2.5)), 1)
        hints.append({"band": "hi_mid_2000_6000", "action": "cut", "suggested_db": cut, "freq_range_hz": "2500-4500"})
    air_b = bands.get("air_6000_14000")
    if air_b and air_b["status"] == "LOW":
        boost = round(float(np.clip(1.0 + abs(air_b["delta_db"]) * 0.25, 1.0, 2.5)), 1)
        hints.append({"band": "air_6000_14000", "action": "high_shelf_side", "suggested_db": boost, "freq_range_hz": "10000-12000"})
    sub_b = bands.get("sub_20_80")
    if sub_b and sub_b["status"] == "HIGH":
        cut = round(-float(np.clip(1.0 + sub_b["delta_db"] * 0.40, 1.0, 2.5)), 1)
        hints.append({"band": "sub_20_80", "action": "low_shelf_or_hpf", "suggested_db": cut, "freq_range_hz": "30-75"})

    tonal_score = round(float(np.clip(100.0 - penalty_sum, 18.0, 100.0)), 1)
    return {
        "available": True,
        "tonal_score": tonal_score,
        "bands": bands,
        "recommended_dsp_hints": hints,
    }


def compute_genre_aware_structure_fit(
    genre_lower: str,
    a_dance: float,
    a_energy: float,
    structure_analysis: dict[str, Any] | None = None,
) -> float:
    """
    Genre-aware structure & arrangement fit in [0.0, 1.0].
    Combines proximity to the genre's natural groove/energy envelope (65%)
    with real dynamic arrangement structure from pro_dsp (35%).
    """
    target_dance, target_energy = GENRE_STRUCTURE_TARGETS.get(genre_lower, (0.66, 0.70))

    dance_dist = abs(float(a_dance) - target_dance)
    energy_dist = abs(float(a_energy) - target_energy)
    groove_fit = float(np.clip(1.0 - max(0.0, dance_dist - 0.08) * 1.45, 0.15, 1.0))
    energy_fit = float(np.clip(1.0 - max(0.0, energy_dist - 0.08) * 1.45, 0.15, 1.0))
    envelope_score = groove_fit * 0.50 + energy_fit * 0.50

    if isinstance(structure_analysis, dict) and structure_analysis:
        cv_db = float(structure_analysis.get("chorus_vs_verse_db", 1.5))
        hook_status = str(structure_analysis.get("hook_timing_status", "STANDARD_BUILDUP"))

        if 0.8 <= cv_db <= 5.5:
            dyn_score = 0.92
        elif cv_db > 5.5:
            dyn_score = float(np.clip(0.92 - (cv_db - 5.5) * 0.06, 0.55, 0.92))
        elif cv_db >= 0.0:
            dyn_score = 0.55 + (cv_db / 0.8) * 0.37
        else:
            dyn_score = float(np.clip(0.55 + cv_db * 0.08, 0.20, 0.55))

        if hook_status == "FAST_STREAMING_HOOK":
            hook_score = 0.95
        elif hook_status == "STANDARD_BUILDUP":
            hook_score = 0.80
        else:
            hook_score = 0.52

        real_struct_score = dyn_score * 0.60 + hook_score * 0.40
        combined = envelope_score * 0.65 + real_struct_score * 0.35
    else:
        combined = envelope_score

    return round(float(np.clip(combined, 0.0, 1.0)), 4)


def compute_studio_engine_b(
    audio_feats: dict[str, Any],
    studio_metering: dict[str, Any] | None,
    detected_genre: str,
    clap_raw_score: float,
    is_lossy: bool = False,
) -> tuple[float, dict[str, Any]]:
    """
    Studio-Anchored Engine B v4:
    - Pink-noise (-3dB/oct) 6-Band Tonal Balance Corridor (volume-invariant)
    - PLR / PSR Dynamic Density (volume-invariant)
    - Format-aware True Peak & High-Freq QC (WAV/FLAC strict vs MP3/AAC codec-aware)
    - Mid/Side Stereo Phase & Sub-120Hz Mono Compatibility
    """
    spec_prof = audio_feats.get("spectral_profile", {})
    crest = float(spec_prof.get("crest_factor_db", 9.5))
    air = float(spec_prof.get("air_pct", 8.0))
    low_sum = float(spec_prof.get("sub_pct", 15.0) + spec_prof.get("low_mud_pct", 22.0))

    required_keys = ("loudness_standard", "true_peak", "stereo_phase", "mix_separation_proxy")
    if not studio_metering or any(k not in studio_metering for k in required_keys):
        raw_loud = float(audio_feats.get("loudness", -8.5))
        raw_width = float(spec_prof.get("stereo_width_pct", 30))
        loud_s = float(np.clip((raw_loud + 16.5) / 11.5, 0.0, 1.0)) * 100.0
        air_s = float(np.clip(air / 12.0, 0.0, 1.0)) * 100.0
        crest_s = float(np.clip(1.0 - max(0.0, crest - 10.8) / 5.5, 0.25, 1.0)) * 100.0
        low_bal_s = 100.0 if 12.0 <= low_sum <= 42.0 else max(30.0, 100.0 - abs(low_sum - 27.0) * 2.2)
        width_s = float(np.clip(raw_width / 32.0, 0.35, 1.0)) * 100.0
        phys_sound = loud_s * 0.42 + air_s * 0.23 + crest_s * 0.15 + low_bal_s * 0.10 + width_s * 0.10
        fallback_b = round(float(np.clip(phys_sound * 0.65 + clap_raw_score * 0.35, 22.0, 94.0)), 1)
        return fallback_b, {
            "fallback": True,
            "studio_phys": round(phys_sound, 1),
            "clap_raw": round(clap_raw_score, 1),
            "penalties": 0.0,
        }

    eff_lossy = bool(is_lossy or studio_metering.get("source_is_lossy", False))
    genre_lower = (detected_genre or "pop").lower()
    target = GENRE_LUFS_TARGETS.get(genre_lower, -8.5)
    air_min = GENRE_AIR_MIN_PCT.get(genre_lower, 5.0)

    ls = studio_metering["loudness_standard"]
    tp_info = studio_metering["true_peak"]
    sp = studio_metering["stereo_phase"]
    mx = studio_metering["mix_separation_proxy"]
    bands_ms = studio_metering.get("spectral_bands_ms") or {}
    tonal_pink = studio_metering.get("tonal_balance_pink")

    lufs = float(ls["integrated_lufs"])
    st_max = float(ls.get("short_term_max_lufs", lufs))
    lra = float(ls["lra_lu"])
    tp = float(tp_info["true_peak_dbtp"])
    plr = float(ls.get("plr_db", tp - lufs))
    psr = float(ls.get("psr_db", tp - st_max))

    corr = float(sp["phase_correlation"])
    min_corr = float(sp["min_phase_corr_1s"])
    low_side = float(sp["low_120hz_side_pct"])
    low_corr = float(sp["low_120hz_phase_corr"])
    is_mono = bool(sp["is_mono_source"])

    v_mud = float(mx["vocal_to_mud_db"])
    c_foc = mx["center_vocal_focus_db"]
    perc_harm = float(mx.get("perc_to_harm_db", 0.0))
    punch_db = float(mx.get("transient_punch_db", 12.0))

    true_air_pct = bands_ms.get("air_10000_16000_pct")
    sibilance_vs_vocal_db = bands_ms.get("sibilance_vs_vocal_db")
    mud_vs_body_db = bands_ms.get("mud_vs_body_db")

    tonal_eval = evaluate_tonal_corridor(tonal_pink, genre_lower, is_lossy=eff_lossy)
    tonal_score = float(tonal_eval["tonal_score"])
    tonal_bands = tonal_eval.get("bands") or {}
    air_band_info = tonal_bands.get("air_6000_14000")
    hi_mid_band_info = tonal_bands.get("hi_mid_2000_6000")

    # Physics-driven Streaming-Normalized Master check using PLR/PSR + Tonal Corridor + Vocal-to-Mud clarity
    has_commercial_density = (6.0 <= plr <= 13.8) and (5.0 <= psr <= 11.8) and (crest <= 11.8)
    tonal_ok_for_norm = (
        (tonal_score >= 82.0) if tonal_eval["available"] else (air >= air_min)
    ) and (v_mud >= -3.2)
    is_clean_normalized_master = (
        (-15.8 <= lufs < target - 1.0)
        and (-10.0 <= tp <= (2.4 if eff_lossy else 0.0))
        and has_commercial_density
        and (not is_mono and 0.30 <= corr <= 0.968 and low_side <= 18.0)
        and tonal_ok_for_norm
        and (c_foc is not None and 1.2 <= c_foc <= 18.0)
        and (clap_raw_score >= 62.0)
    )

    # 1) Genre-Calibrated Integrated LUFS + Volume-Invariant PLR/PSR (weight 0.28)
    if lufs < target - 1.0:
        deficit = (target - 1.0) - lufs
        lufs_score = max(18.0, 100.0 - deficit * 9.0)
        if is_clean_normalized_master:
            lufs_score = max(lufs_score, 88.0)
        elif has_commercial_density and tonal_score >= 80.0 and v_mud >= -3.5 and lufs >= -15.5:
            lufs_score = max(lufs_score, 78.0)
    elif lufs > target + 2.5:
        excess = lufs - (target + 2.5)
        lufs_score = max(62.0, 100.0 - excess * 8.0 - (6.0 if lra < 2.2 else 0.0))
    else:
        lufs_score = 100.0

    # 2) Format-Aware 4x True Peak & Dynamic Range Health (weight 0.14)
    if -2.6 <= tp <= -0.1:
        tp_s = 100.0 if (lufs >= target - 3.5 or is_clean_normalized_master) else 74.0
    elif tp < -2.6:
        if lufs >= target - 1.5 or is_clean_normalized_master:
            tp_s = 94.0
        else:
            tp_s = max(48.0, 88.0 - (-2.6 - tp) * 11.0)
    elif eff_lossy:
        # Lossy MP3/AAC inter-sample overshoot tolerance on loud commercial masters
        if tp <= 2.4 and lufs >= -10.5:
            tp_s = 88.0
        elif tp <= 3.2 and lufs >= -9.0:
            tp_s = 78.0
        else:
            tp_s = max(42.0, 76.0 - max(0.0, tp - 2.0) * 14.0)
    else:
        # Strict lossless WAV/FLAC True Peak ceiling check
        if tp <= 0.2:
            tp_s = 90.0 if lufs >= target - 2.0 else 72.0
        else:
            tp_s = max(35.0, 74.0 - (tp - 0.2) * 18.0)

    if 2.2 <= lra <= 9.0:
        lra_s = 100.0
    elif lra < 2.2:
        lra_s = max(60.0, 100.0 - (2.2 - lra) * 16.0)
    else:
        lra_s = max(58.0, 100.0 - (lra - 9.0) * 5.5)

    crest_max = 13.5 if genre_lower in {"acoustic", "jazz"} else 11.8
    if 6.0 <= crest <= crest_max:
        crest_s = 100.0
    elif crest < 6.0:
        crest_s = max(55.0, 100.0 - (6.0 - crest) * 14.0)
    else:
        crest_s = max(42.0, 100.0 - (crest - crest_max) * 7.5)

    tp_dyn_score = tp_s * 0.45 + lra_s * 0.25 + crest_s * 0.30

    # 3) M/S Stereo Phase & Sub-120Hz Mono Compatibility (weight 0.20)
    if corr < 0.0 or min_corr < -0.25:
        phase_score = 10.0
    elif is_mono or corr > 0.985:
        phase_score = 26.0
    elif corr > 0.972:
        base_p = max(52.0, 88.0 - (corr - 0.972) * 1500.0)
        if low_side > 18.0 or low_corr < 0.65:
            base_p = min(base_p, 56.0)
        phase_score = base_p
    elif low_side > 22.0 or low_corr < 0.55:
        phase_score = 50.0
    elif low_side > 18.0 or low_corr < 0.65:
        phase_score = 65.0
    else:
        base_p = 97.0 if corr <= 0.955 else max(86.0, 97.0 - (corr - 0.955) * 350.0)
        phase_score = base_p - min(12.0, max(0.0, low_side - 10.0) * 1.4)

    # 4) Pink-Noise Tonal Corridor + Vocal Pocket + Air/Sibilance (weight 0.38)
    mud_s = 100.0 if v_mud >= -1.5 else max(20.0, 100.0 - (-1.5 - v_mud) * 9.5)
    if mud_vs_body_db is not None and float(mud_vs_body_db) > 3.0:
        mud_s = min(mud_s, max(20.0, 100.0 - (float(mud_vs_body_db) - 3.0) * 11.0))

    if c_foc is None:
        focus_s = 32.0
    elif c_foc < 1.5:
        focus_s = max(35.0, 62.0 - (1.5 - c_foc) * 12.0)
    elif c_foc > 14.5:
        focus_s = max(48.0, 92.0 - (c_foc - 14.5) * 3.0)
    else:
        focus_s = 98.0

    air_ref = max(6.0, air_min * 2.0)
    air_s_legacy = float(np.clip((air - 0.8) / air_ref, 0.05, 1.0)) * 100.0
    if air_band_info is not None:
        if air_band_info["status"] == "OK":
            air_s = max(84.0, air_s_legacy)
        else:
            air_s = max(25.0, 84.0 - abs(air_band_info["delta_db"]) * 8.0)
    elif true_air_pct is not None:
        true_air_ref = max(2.2, air_min * 0.9)
        air_s_true = float(np.clip(float(true_air_pct) / true_air_ref, 0.05, 1.0)) * 100.0
        air_s = air_s_legacy * 0.55 + air_s_true * 0.45
    else:
        air_s = air_s_legacy

    if sibilance_vs_vocal_db is not None and float(sibilance_vs_vocal_db) > 2.5:
        air_s = min(air_s, max(35.0, 95.0 - (float(sibilance_vs_vocal_db) - 2.5) * 10.0))

    if tonal_eval["available"]:
        pocket_spec_score = tonal_score * 0.50 + mud_s * 0.20 + focus_s * 0.15 + air_s * 0.15
    else:
        low_max_ok = 46.0 if genre_lower in {"hip-hop", "edm"} else 40.0
        low_bal_s = 100.0 if 14.0 <= low_sum <= low_max_ok else max(25.0, 100.0 - abs(low_sum - 28.0) * 2.4)
        pocket_spec_score = mud_s * 0.35 + focus_s * 0.25 + air_s * 0.30 + low_bal_s * 0.10

    studio_phys = (
        lufs_score * 0.28
        + tp_dyn_score * 0.14
        + phase_score * 0.20
        + pocket_spec_score * 0.38
    )

    # 5) Format-Aware Studio Hygiene Defect Penalties
    penalties = 0.0
    if corr < 0.0 or min_corr < -0.25:
        penalties += 18.0
    if is_mono or corr > 0.985:
        penalties += 12.0
    elif corr > 0.972 and (c_foc is None or c_foc > 14.0):
        penalties += 8.0

    # Format-aware True-Peak ISP clipping penalty
    if eff_lossy:
        if tp > 2.8 and lufs > -9.5:
            penalties += min(6.0, (tp - 2.8) * 3.5)
        elif lufs < -10.0 and tp > 0.8:
            penalties += min(8.0, (tp - 0.8) * 4.5)
    else:
        if tp > 0.2:
            penalties += min(10.0, (tp - 0.2) * 5.0)
        elif lufs < -9.5 and tp > 1.2:
            penalties += min(10.0, (tp - 1.2) * 5.0 + (-9.5 - lufs) * 2.0)

    # Excess headroom penalty (only when track is actually below genre LUFS target)
    if tp < -2.8 and lufs < target - 1.5 and not is_clean_normalized_master:
        penalties += min(9.0, (-2.8 - tp) * 4.0)

    # Genre-aware under-loudness penalty
    quiet_floor = min(-11.5, target - 3.5)
    if lufs < quiet_floor and not is_clean_normalized_master:
        penalties += min(14.0, (quiet_floor - lufs) * 3.0)

    # Unmastered low-loudness + high-crest bounce
    if (
        genre_lower not in {"acoustic", "jazz"}
        and not is_clean_normalized_master
        and lufs < target - 2.8
        and crest >= 11.5
    ):
        penalties += min(6.5, (target - 2.8 - lufs) * 2.0 + max(0.0, crest - 11.3) * 1.4)

    # High-frequency / Air deficiency (respects 6-14kHz lossy corridor so MP3 16kHz cutoff is NOT falsely penalized)
    if air_band_info is not None:
        if air_band_info["status"] == "LOW":
            penalties += min(14.0, abs(air_band_info["delta_db"]) * 2.0)
    else:
        true_air_min = max(1.2, air_min * 0.45)
        is_dull_legacy = air < air_min
        is_dull_true = (true_air_pct is not None) and (float(true_air_pct) < true_air_min) and (
            (air < air_min + 2.5) or (float(true_air_pct) < 0.8)
        )
        if is_dull_legacy or is_dull_true:
            legacy_def = max(0.0, air_min - air) * 3.2
            true_def = (
                max(0.0, true_air_min - float(true_air_pct)) * 4.5
                if (true_air_pct is not None and float(true_air_pct) < true_air_min)
                else 0.0
            )
            penalties += min(16.0, max(legacy_def, true_def))

    # Hi-Mid presence collapse (2-6kHz severely recessed below corridor)
    if hi_mid_band_info is not None and hi_mid_band_info["status"] == "LOW":
        penalties += min(12.0, abs(hi_mid_band_info["delta_db"]) * 2.4)

    # Dedicated low-mid mud penalty
    if v_mud < -3.0 or (mud_vs_body_db is not None and float(mud_vs_body_db) > 3.4):
        mud_pen = max(0.0, -3.0 - v_mud) * 2.0 + max(0.0, float(mud_vs_body_db or 0.0) - 3.4) * 2.6
        penalties += min(12.0, mud_pen)

    # Dedicated 4.5-8kHz sibilance / harshness penalty
    if sibilance_vs_vocal_db is not None and float(sibilance_vs_vocal_db) > 2.6:
        penalties += min(9.0, (float(sibilance_vs_vocal_db) - 2.6) * 2.4)

    # Unpolished bedroom/raw acoustic recording (only when real recording defects exist)
    if genre_lower == "acoustic" and not is_clean_normalized_master:
        has_raw_recording_defect = (
            (v_mud < -4.0)
            or (c_foc is None or c_foc > 13.0)
            or (air_band_info is not None and air_band_info["status"] == "LOW")
        )
        if has_raw_recording_defect and (crest > 12.2 or lufs < -13.5):
            penalties += 8.0

    raw_engine_b = studio_phys * 0.78 + clap_raw_score * 0.22 - penalties
    if corr < 0.0 or min_corr < -0.25:
        raw_engine_b = min(raw_engine_b, 55.0)

    engine_b_v5 = round(float(np.clip(raw_engine_b, 20.0, 95.0)), 1)
    breakdown = {
        "lufs_score": round(lufs_score, 1),
        "tp_dyn_score": round(tp_dyn_score, 1),
        "phase_score": round(phase_score, 1),
        "pocket_spec_score": round(pocket_spec_score, 1),
        "tonal_score": tonal_score,
        "tonal_corridor": tonal_eval,
        "studio_phys": round(studio_phys, 1),
        "clap_raw": round(clap_raw_score, 1),
        "penalties": round(penalties, 1),
        "clean_norm_grace": is_clean_normalized_master,
        "plr_db": round(plr, 2),
        "psr_db": round(psr, 2),
        "source_is_lossy": eff_lossy,
        "air_pct": round(air, 2),
        "crest_db": round(crest, 2),
        "lra_lu": round(lra, 2),
        "vocal_to_mud_db": round(v_mud, 2),
        "center_vocal_focus_db": c_foc,
        "low_120hz_side_pct": round(low_side, 1),
        "low_120hz_phase_corr": round(low_corr, 3),
        "perc_to_harm_db": round(perc_harm, 2),
        "transient_punch_db": round(punch_db, 1),
        "sibilance_vs_vocal_db": sibilance_vs_vocal_db,
        "air_10000_16000_pct": true_air_pct,
        "mud_vs_body_db": mud_vs_body_db,
        "lufs_target": target,
    }
    return engine_b_v5, breakdown


def _combine_dual_scores_with_gate(
    engine_a_genre: float,
    engine_a_global: float,
    engine_b: float,
    trend_bonus: float,
    w_a: float,
    w_b: float,
) -> tuple[float, float]:
    """Combine Engine A & Engine B with the Rough Diamond gate (EngA >= 75 and EngB < 70)."""
    raw_g = engine_a_genre * w_a + engine_b * w_b + trend_bonus
    raw_gl = engine_a_global * w_a + engine_b * w_b + trend_bonus
    if engine_a_genre >= 75.0 and engine_b < 70.0:
        capped_g = 65.0 + (engine_b / 70.0) * 6.5 + min(3.0, (engine_a_genre - 75.0) * 0.2)
        return (
            round(float(np.clip(min(raw_g, capped_g), 65.0, 74.5)), 1),
            round(float(np.clip(min(raw_gl, capped_g), 62.0, 74.5)), 1),
        )
    return (
        round(float(np.clip(raw_g, 5.0, 92.0)), 1),
        round(float(np.clip(raw_gl, 5.0, 92.0)), 1),
    )
