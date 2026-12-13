"""Deterministic White-Box M/S Dynamic Mixing Recipe Builder.

Maps 1-track analysis output (`/api/predict` or quick lightweight metering)
directly to a bounded, artifact-safe 7-stage M/S Dynamic DSP recipe with
zero external API cost ($0).
"""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy import signal

import pro_dsp
from scoring_engine import is_lossy_filename

VALID_MIX_INTENSITIES = ("gentle", "standard", "strong")
_INTENSITY_SCALES = {
    "gentle": 0.65,
    "standard": 1.00,
    "strong": 1.30,
}


def normalize_mix_intensity(raw: str | None) -> str:
    clean = str(raw or "standard").strip().lower()
    if clean in _INTENSITY_SCALES:
        return clean
    aliases = {"soft": "gentle", "약하게": "gentle", "표준": "standard", "loud": "strong", "강하게": "strong"}
    return aliases.get(clean, "standard")


def _f(val: Any, default: float) -> float:
    try:
        if val is None or val == "":
            return float(default)
        out = float(val)
        return out if np.isfinite(out) else float(default)
    except Exception:
        return float(default)


def _i(val: Any, default: int) -> int:
    try:
        if val is None or val == "":
            return int(default)
        return int(round(float(val)))
    except Exception:
        return int(default)


def _build_summary_actions(recipe: dict[str, Any]) -> list[str]:
    actions: list[str] = []
    if recipe["side_hpf_hz"] > 0.0:
        actions.append(
            f"저역 Side {recipe['side_hpf_hz']:.0f}Hz 로우컷으로 킥·베이스 모노 중심 고정"
        )
    if recipe["mud_max_cut_db"] <= -0.35:
        actions.append(
            f"Mid {recipe['mud_hz']}Hz 중저역 먹먹함 최대 {recipe['mud_max_cut_db']:.1f}dB 다이나믹 정리"
        )
    if recipe["boxy_max_cut_db"] <= -0.35:
        actions.append(
            f"Mid {recipe['boxy_hz']}Hz 통울림 최대 {recipe['boxy_max_cut_db']:.1f}dB 보조 정리"
        )
    if recipe["harsh_max_cut_db"] <= -0.35:
        actions.append(
            f"{recipe['harsh_hz']}Hz 거친 중고역 피크 최대 {recipe['harsh_max_cut_db']:.1f}dB 동적 억제"
        )
    if recipe["is_instrumental"]:
        if recipe["inst_kick_boost_db"] >= 0.25 or recipe["inst_lead_gain_db"] != 0.0:
            actions.append(
                f"인스트루멘탈 모드: Mid 킥({recipe['kick_fund_hz']}Hz) +{recipe['inst_kick_boost_db']:.1f}dB · 리드 2.6kHz {recipe['inst_lead_gain_db']:+.1f}dB 보정"
            )
    else:
        if recipe["vp_mid_boost_db"] >= 0.25 or recipe["vp_side_duck_max_db"] <= -0.30:
            actions.append(
                f"보컬 포켓({recipe['vp_hz']}Hz): Mid +{recipe['vp_mid_boost_db']:.1f}dB 전진 · 반주 Side 최대 {recipe['vp_side_duck_max_db']:.1f}dB 동적 공간 확보"
            )
    if recipe["deess_max_cut_db"] <= -0.45:
        actions.append(
            f"고속 벨 디에서({recipe['sib_hz']}Hz) 치찰음 파열 최대 {recipe['deess_max_cut_db']:.1f}dB 억제"
        )
    if recipe["source_is_lossy"]:
        if recipe["silk_gain_db"] >= 0.20:
            actions.append(
                f"손실 포맷(MP3) 보호: 12kHz+ 차단 유지 · 9.2kHz 실크 벨 +{recipe['silk_gain_db']:.1f}dB + 18kHz LPF"
            )
        else:
            actions.append("손실 포맷(MP3) 초고역 노이즈 차단을 위해 12kHz+ 부스트 0dB 제한")
    elif abs(recipe["air_gain_db"]) >= 0.20:
        actions.append(
            f"11.5kHz 에어 쉘프 {recipe['air_gain_db']:+.1f}dB (무손실 고역 광채 조율)"
        )
    if recipe.get("narrow_width_db", 0.0) >= 0.30:
        actions.append(
            f"좁은 스테레오 보완: 950Hz+ 고역 Side 공간감 +{recipe['narrow_width_db']:.1f}dB 확장"
        )
    if recipe["tr_attack_db"] >= 0.25 or recipe["tr_sustain_db"] <= -0.20:
        actions.append(
            f"트랜지언트 셰이퍼: 어택 {recipe['tr_attack_db']:+.1f}dB · 서스테인 {recipe['tr_sustain_db']:+.1f}dB 펀치 복원"
        )
    if not actions:
        actions.append("원곡 밸런스가 이미 매우 안정적이어서 위상·피크 안전망만 최소 개입합니다 (Do-No-Harm)")
    return actions


def build_mix_recipe(
    analysis_payload: dict[str, Any] | None = None,
    intensity: str = "standard",
    file_name: str | None = None,
) -> dict[str, Any]:
    """Deterministically map 1-track analysis output into a guarded 7-stage M/S mix recipe."""
    payload = analysis_payload if isinstance(analysis_payload, dict) else {}
    inten_k = normalize_mix_intensity(intensity)
    kappa = _INTENSITY_SCALES[inten_k]

    extracted = payload.get("extracted_features") if isinstance(payload.get("extracted_features"), dict) else {}
    sm = (
        payload.get("studio_metering")
        if isinstance(payload.get("studio_metering"), dict)
        else extracted.get("studio_metering")
    )
    if not isinstance(sm, dict):
        sm = {}
    spec = (
        extracted.get("spectral_profile")
        if isinstance(extracted.get("spectral_profile"), dict)
        else payload.get("spectral_profile")
    )
    if not isinstance(spec, dict):
        spec = {}

    ls = sm.get("loudness_standard") if isinstance(sm.get("loudness_standard"), dict) else {}
    tp = sm.get("true_peak") if isinstance(sm.get("true_peak"), dict) else {}
    sp = sm.get("stereo_phase") if isinstance(sm.get("stereo_phase"), dict) else {}
    mx = sm.get("mix_separation_proxy") if isinstance(sm.get("mix_separation_proxy"), dict) else {}
    bms = sm.get("spectral_bands_ms") if isinstance(sm.get("spectral_bands_ms"), dict) else {}
    tc = sm.get("tonal_corridor") if isinstance(sm.get("tonal_corridor"), dict) else {}
    tc_bands = tc.get("bands") if isinstance(tc.get("bands"), dict) else {}

    clap_diag = payload.get("clap_diag")
    if not isinstance(clap_diag, dict):
        clap_diag = (
            ((payload.get("dual_brain") or {}).get("right_brain_dl") or {}).get("clap_diag")
            if isinstance(payload.get("dual_brain"), dict)
            else {}
        )
    if not isinstance(clap_diag, dict):
        clap_diag = {}

    detected_genre = str(payload.get("detected_genre") or payload.get("genre") or "pop").strip().lower()
    is_instrumental = bool(payload.get("is_instrumental", False))
    source_is_lossy = bool(
        sm.get("source_is_lossy")
        or is_lossy_filename(file_name or payload.get("original_file_name") or payload.get("file_name"))
    )

    # Extract CLAP defect probabilities on 0..1 scale
    prob_map: dict[str, float] = {}
    raw_all_probs = clap_diag.get("all_probs")
    if isinstance(raw_all_probs, dict):
        for k, v in raw_all_probs.items():
            prob_map[str(k)] = float(np.clip(_f(v, 0.0) / 100.0, 0.0, 1.0))
    top_defect = str(clap_diag.get("top_defect") or "")
    top_pct = _f(clap_diag.get("top_defect_pct"), 0.0)
    sec_defect = str(clap_diag.get("second_defect") or "")
    sec_pct = _f(clap_diag.get("second_defect_pct"), 0.0)
    if top_defect and top_defect not in prob_map:
        prob_map[top_defect] = float(np.clip(top_pct / 100.0, 0.0, 1.0))
    if sec_defect and sec_defect not in prob_map:
        prob_map[sec_defect] = float(np.clip(sec_pct / 100.0, 0.0, 1.0))

    clean_master_pct = _f(clap_diag.get("clean_master_pct"), 14.0)
    gamma_clean = float(np.clip(1.0 - max(0.0, clean_master_pct - 35.0) / 50.0, 0.25, 1.00))

    # Core metering signals
    in_lufs = _f(ls.get("integrated_lufs"), _f(extracted.get("loudness"), -12.0))
    in_tp_dbtp = _f(tp.get("true_peak_dbtp"), -1.0)
    phase_corr = _f(sp.get("phase_correlation"), 0.72)
    low_120_side_pct = _f(sp.get("low_120hz_side_pct"), 12.0)
    low_120_phase_corr = _f(sp.get("low_120hz_phase_corr"), 0.80)
    vocal_to_mud_db = _f(mx.get("vocal_to_mud_db"), 0.0)
    center_vocal_focus_db = _f(mx.get("center_vocal_focus_db"), 1.5)
    transient_punch_db = _f(mx.get("transient_punch_db"), 11.0)

    tempo = max(60.0, _f(extracted.get("tempo"), 118.0))
    low_mud_pct = _f(spec.get("low_mud_pct"), 28.0)
    crest_factor_db = _f(spec.get("crest_factor_db"), 10.2)
    stereo_width_pct = _f(spec.get("stereo_width_pct"), 32.0)
    harsh_prominence_db = _f(spec.get("harsh_prominence_db"), 0.0)
    kick_fund_hz = int(np.clip(_i(spec.get("kick_fund_hz"), 62), 45, 96))
    mud_peak_hz = int(np.clip(_i(bms.get("mud_peak_hz") or spec.get("mud_peak_hz"), 245), 180, 360))
    boxy_peak_hz = int(np.clip(_i(spec.get("boxy_peak_hz"), 450), 370, 580))
    harsh_peak_hz = int(np.clip(_i(spec.get("harsh_peak_hz"), 3250), 2100, 4500))
    sib_peak_hz = int(np.clip(_i(bms.get("sibilance_peak_hz") or spec.get("sibilance_peak_hz"), 6800), 5200, 9000))

    mud_vs_body_db = _f(bms.get("mud_vs_body_db"), 0.5)
    sib_vs_vocal_db = _f(bms.get("sibilance_vs_vocal_db"), -4.5)
    sib_pct = _f(bms.get("sibilance_4500_8000_pct"), 8.5)

    def _band_delta(key: str) -> float:
        b = tc_bands.get(key)
        return _f(b.get("delta_db"), 0.0) if isinstance(b, dict) else 0.0

    # Handle both tonal_balance_pink key names and brief shorthand names
    delta_mud = _band_delta("bass_80_250") if "bass_80_250" in tc_bands else _band_delta("mud")
    delta_low_mid = _band_delta("low_mid_250_500")
    delta_pres = _band_delta("hi_mid_2000_6000") if "hi_mid_2000_6000" in tc_bands else _band_delta("presence")
    delta_air = _band_delta("air_6000_14000") if "air_6000_14000" in tc_bands else _band_delta("air")
    eff_delta_mud = max(delta_mud, delta_low_mid * 0.85)

    # Sparse / acoustic / lo-fi arrangement guard (avoids thinning warm sparse mixes)
    _cap_scale_map = {"gentle": 0.78, "standard": 1.00, "strong": 1.18}
    cap_scale = _cap_scale_map[inten_k]
    _warm_genres = ("acoustic", "ballad", "indie", "jazz", "folk", "rnb", "r-n-b", "lofi")
    genre_warm = 0.55 if any(g in detected_genre for g in _warm_genres) else 0.0
    phys_warm = (
        0.45 * float(np.clip((crest_factor_db - 11.2) / 2.5, 0.0, 1.0))
        + 0.35 * float(np.clip((phase_corr - 0.86) / 0.10, 0.0, 1.0))
        + 0.25 * float(np.clip((center_vocal_focus_db - 12.0) / 5.0, 0.0, 1.0))
    )
    severe_bury_override = float(np.clip(1.0 - max(0.0, (-delta_pres - 4.5)) / 3.0, 0.20, 1.0))
    sparse_warm_factor = float(np.clip((genre_warm + phys_warm) * severe_bury_override, 0.0, 1.0))

    # 1. M/S Bass HPF
    mid_hpf_hz = float(np.clip(0.48 * kick_fund_hz, 26.0, 35.0))
    if low_120_side_pct > 8.0 or low_120_phase_corr < 0.75:
        side_hpf_hz = float(
            np.clip(
                75.0 + 1.8 * max(0.0, low_120_side_pct - 8.0) + 25.0 * max(0.0, 0.75 - low_120_phase_corr),
                80.0,
                120.0,
            )
        )
    else:
        side_hpf_hz = 0.0

    # 2. Mid Dynamic Mud & Boxy Cut (calibrated to pro mix baselines + acoustic warmth guard)
    mud_body_base = 2.2 + 1.4 * sparse_warm_factor
    voc_mud_base = -5.5 - 1.3 * sparse_warm_factor
    e_mud = (
        0.55 * max(0.0, eff_delta_mud - 0.4)
        + 0.38 * max(0.0, mud_vs_body_db - mud_body_base)
        + 0.22 * max(0.0, voc_mud_base - vocal_to_mud_db)
        + 0.90 * prob_map.get("mud_low", 0.0)
    )
    mud_q = float(np.clip(1.35 + 0.15 * e_mud + 0.45 * sparse_warm_factor, 1.35, 2.4))
    mud_cap = min(3.5, (3.0 - 1.25 * sparse_warm_factor) * cap_scale)
    mud_max_cut_db = -float(np.clip(kappa * gamma_clean * 0.88 * e_mud, 0.0, mud_cap))
    if clean_master_pct >= 70.0 and mud_max_cut_db > -0.40:
        mud_max_cut_db = 0.0
    mud_thresh_db = float(
        np.clip(in_lufs + 10.0 * np.log10(max(low_mud_pct, 5.0) / 100.0) - 2.5, -36.0, -8.0)
    )
    mud_rel_ms = float(np.clip(6000.0 / tempo, 45.0, 110.0))

    if e_mud > 0.95 and abs(boxy_peak_hz - mud_peak_hz) >= 95:
        boxy_cap = min(2.0, (1.8 - 0.90 * sparse_warm_factor) * cap_scale)
        boxy_max_cut_db = -float(np.clip(kappa * gamma_clean * 0.45 * (e_mud - 0.65), 0.0, boxy_cap))
    else:
        boxy_max_cut_db = 0.0

    # 3. Dynamic Harshness Guard
    e_harsh = (
        0.55 * max(0.0, delta_pres - 0.4)
        + 0.45 * max(0.0, harsh_prominence_db - 2.2)
        + 2.20 * prob_map.get("harsh_high", 0.0)
    )
    harsh_cap = min(2.8, 2.5 * cap_scale)
    harsh_max_cut_db = -float(np.clip(kappa * (0.5 + 0.5 * gamma_clean) * 0.90 * e_harsh, 0.0, harsh_cap))
    harsh_thresh_db = float(np.clip(in_lufs - 11.5, -38.0, -10.0))

    # 4. M/S Vocal Pocket vs Instrumental Branch
    if 2800 <= harsh_peak_hz <= 3900:
        vp_hz = min(2450, harsh_peak_hz - 650)
    elif 2000 <= harsh_peak_hz < 2800:
        vp_hz = max(3300, harsh_peak_hz + 650)
    else:
        vp_hz = 2750
    if sparse_warm_factor > 0.35:
        vp_hz = min(vp_hz, 2600)

    vp_mid_boost_db = 0.0
    vp_side_duck_max_db = 0.0
    vp_side_thresh_db = float(np.clip(in_lufs - 10.5, -38.0, -10.0))
    inst_kick_boost_db = 0.0
    inst_lead_gain_db = 0.0

    if not is_instrumental:
        e_voc = (
            0.48 * max(0.0, -delta_pres - 0.4)
            + 0.38 * max(0.0, 4.0 - center_vocal_focus_db)
            + 0.25 * max(0.0, voc_mud_base - vocal_to_mud_db)
            + 0.95 * prob_map.get("vocal_buried", 0.0)
        )
        harsh_suppress = max(0.20, 1.0 - 0.50 * e_harsh)
        mid_base_cap = (1.2 if top_defect == "harsh_high" else 2.2) * (1.0 - 0.45 * sparse_warm_factor)
        mid_cap = min(2.5, mid_base_cap * cap_scale)
        vp_mid_boost_db = float(np.clip(kappa * gamma_clean * harsh_suppress * 0.85 * e_voc, 0.0, mid_cap))
        width_scale = 0.35 if stereo_width_pct < 15.0 else (0.70 if stereo_width_pct < 22.0 else 1.0)
        side_cap = min(2.5, (2.2 - 0.55 * sparse_warm_factor) * cap_scale)
        vp_side_duck_max_db = -float(np.clip(kappa * gamma_clean * harsh_suppress * width_scale * 0.95 * e_voc, 0.0, side_cap))
        if clean_master_pct >= 70.0 and vp_mid_boost_db < 0.45:
            vp_mid_boost_db = 0.0
            vp_side_duck_max_db = 0.0
    else:
        kick_deficit = 1.0 if (transient_punch_db < 10.8 or prob_map.get("weak_transient", 0.0) >= 0.16) else 0.45
        inst_kick_boost_db = float(np.clip(kappa * gamma_clean * 0.95 * kick_deficit, 0.0, 1.2))
        lead_raw = (-delta_pres * 0.45) if abs(delta_pres) > 0.6 else 0.55
        inst_lead_gain_db = float(np.clip(kappa * gamma_clean * lead_raw, -1.2, 1.5))

    # 5. Feedforward Mid High-Speed Bell De-Esser
    e_sib = (
        0.55 * max(0.0, sib_vs_vocal_db + 2.5)
        + 0.25 * max(0.0, sib_pct - 12.5)
        + 1.20 * prob_map.get("harsh_high", 0.0)
        + 0.28 * vp_mid_boost_db
    )
    lossy_sib_extra = 0.45 if (source_is_lossy and e_sib > 0.45) else 0.0
    deess_cap = min(3.8, 3.5 * cap_scale)
    deess_max_cut_db = -float(
        np.clip(kappa * (0.4 + 0.6 * gamma_clean) * 1.15 * e_sib + lossy_sib_extra, 0.0, deess_cap)
    )
    if clean_master_pct >= 75.0:
        deess_max_cut_db = max(deess_max_cut_db, -0.5)
    deess_thresh_db = float(np.clip(in_lufs - 14.5, -42.0, -12.0))

    # 6. Lossless Air Shelf vs Lossy Silk Bell + Phase-Guarded Narrow Stereo Polish
    air_gain_db = 0.0
    air_side_ratio = 0.0
    silk_gain_db = 0.0
    lossy_lpf_hz = 0.0
    narrow_width_db = 0.0

    if source_is_lossy:
        lossy_lpf_hz = 18000.0
        silk_need = max(0.0, -delta_air - 0.8) * 0.42
        if delta_air > 0.5:
            silk_need = 0.0
        silk_warm_scale = 1.0 - 0.65 * sparse_warm_factor
        silk_gain_db = float(np.clip(kappa * gamma_clean * silk_warm_scale * silk_need, 0.0, 1.0))
        if clean_master_pct >= 70.0:
            silk_gain_db = 0.0
    else:
        air_raw = (-delta_air - 0.5) * 0.42 if delta_air < -0.5 else (-delta_air * 0.35 if delta_air > 1.0 else 0.0)
        air_gain_db = float(np.clip(kappa * gamma_clean * air_raw, -1.5, 1.8))
        if clean_master_pct >= 70.0:
            air_gain_db = float(np.clip(air_gain_db, -0.2, 0.2))
        air_side_ratio = 0.7 if (phase_corr >= 0.55 and abs(air_gain_db) > 0.15) else 0.0

    if (not is_instrumental) and phase_corr >= 0.86 and stereo_width_pct < 26.0:
        width_need = (26.0 - stereo_width_pct) / 14.0
        narrow_width_db = float(np.clip(kappa * gamma_clean * min(1.0, width_need) * 1.15, 0.0, 1.45))

    # 7. Differential Envelope Transient Shaper & Symmetric LUFS Target
    tr_sens = 1.20 if is_instrumental else 1.00
    att_need = (
        0.55 * max(0.0, 10.8 - transient_punch_db)
        + 0.45 * max(0.0, 9.8 - crest_factor_db)
        + 2.40 * prob_map.get("weak_transient", 0.0)
        + 1.60 * prob_map.get("over_compressed", 0.0)
    )
    tr_attack_db = float(np.clip(kappa * gamma_clean * tr_sens * 0.85 * att_need, 0.0, 2.5))

    is_over_compressed = crest_factor_db < 8.5 or prob_map.get("over_compressed", 0.0) >= 0.20
    if is_over_compressed:
        sus_need = max(0.3, 8.8 - crest_factor_db) * 0.55 + 1.5 * prob_map.get("over_compressed", 0.0)
        tr_sustain_db = -float(np.clip(kappa * gamma_clean * 0.7 * sus_need, 0.0, 1.2))
    else:
        tr_sustain_db = 0.0

    # Symmetric A/B reference trim for hot clipped masters (> -9.5 LUFS & > -1.0 dBTP)
    if in_lufs > -9.5 and in_tp_dbtp > -1.0:
        target_lufs = -9.5
        ab_ref_trim_db = round(target_lufs - in_lufs, 2)
    else:
        target_lufs = round(float(np.clip(in_lufs, -26.0, -7.5)), 2)
        ab_ref_trim_db = 0.0

    recipe: dict[str, Any] = {
        "intensity": inten_k,
        "kappa": kappa,
        "gamma_clean": round(gamma_clean, 3),
        "sparse_warm_factor": round(sparse_warm_factor, 3),
        "clean_master_pct": round(clean_master_pct, 1),
        "detected_genre": detected_genre,
        "is_instrumental": is_instrumental,
        "source_is_lossy": source_is_lossy,
        "tempo": round(tempo, 1),
        "kick_fund_hz": kick_fund_hz,
        "mid_hpf_hz": round(mid_hpf_hz, 1),
        "side_hpf_hz": round(side_hpf_hz, 1),
        "mud_hz": mud_peak_hz,
        "mud_q": round(mud_q, 2),
        "mud_max_cut_db": round(mud_max_cut_db, 2),
        "mud_thresh_db": round(mud_thresh_db, 2),
        "mud_rel_ms": round(mud_rel_ms, 1),
        "boxy_hz": boxy_peak_hz,
        "boxy_max_cut_db": round(boxy_max_cut_db, 2),
        "harsh_hz": harsh_peak_hz,
        "harsh_max_cut_db": round(harsh_max_cut_db, 2),
        "harsh_thresh_db": round(harsh_thresh_db, 2),
        "vp_hz": int(vp_hz),
        "vp_mid_boost_db": round(vp_mid_boost_db, 2),
        "vp_side_duck_max_db": round(vp_side_duck_max_db, 2),
        "vp_side_thresh_db": round(vp_side_thresh_db, 2),
        "inst_kick_boost_db": round(inst_kick_boost_db, 2),
        "inst_lead_gain_db": round(inst_lead_gain_db, 2),
        "sib_hz": sib_peak_hz,
        "deess_max_cut_db": round(deess_max_cut_db, 2),
        "deess_thresh_db": round(deess_thresh_db, 2),
        "air_gain_db": round(air_gain_db, 2),
        "air_side_ratio": round(air_side_ratio, 2),
        "silk_gain_db": round(silk_gain_db, 2),
        "narrow_width_db": round(narrow_width_db, 2),
        "lossy_lpf_hz": lossy_lpf_hz,
        "tr_attack_db": round(tr_attack_db, 2),
        "tr_sustain_db": round(tr_sustain_db, 2),
        "input_lufs": round(in_lufs, 2),
        "target_lufs": target_lufs,
        "ab_ref_trim_db": ab_ref_trim_db,
        "input_phase_correlation": round(phase_corr, 3),
    }
    recipe["summary_actions"] = _build_summary_actions(recipe)
    return recipe


def quick_analyze_for_mixing(
    y_48k: np.ndarray,
    file_name: str | None = None,
    genre: str = "auto",
) -> dict[str, Any]:
    """Fast (~0.3s) standalone analysis fallback when user uploads directly in AI Mixing tab."""
    y_2ch = pro_dsp._normalize_channels_48k(y_48k, 48000)
    sm = pro_dsp.extract_studio_pro_metering(
        y_2ch.astype(np.float32),
        highlight_offset=0.0,
        sr_full=48000,
        include_hpss_and_structure=False,
    )
    lossy = is_lossy_filename(file_name)
    sm["source_is_lossy"] = lossy

    # Quick 48kHz spectral peak extraction on middle 30s segment
    mid_seg = 0.5 * (y_2ch[0] + y_2ch[1]) if y_2ch.shape[0] >= 2 else y_2ch[0]
    n_seg = len(mid_seg)
    s0 = max(0, (n_seg // 2) - 48000 * 15) if n_seg > 48000 * 35 else 0
    s1 = min(n_seg, s0 + 48000 * 30)
    y_clip = mid_seg[s0:s1]

    f, _, zxx = signal.stft(y_clip, fs=48000, nperseg=4096, noverlap=2048)
    psd = np.mean(np.abs(zxx) ** 2, axis=1) + 1e-18
    tilt = np.power(np.maximum(f, 20.0) / 250.0, 0.72)
    w_psd = psd * tilt

    def _peak_hz(lo: float, hi: float, fb: int) -> int:
        m = (f >= lo) & (f <= hi)
        if not np.any(m):
            return fb
        sub_f = f[m]
        sub_p = w_psd[m]
        return int(round(float(sub_f[int(np.argmax(sub_p))])))

    rms = float(np.sqrt(np.mean(y_clip ** 2)) + 1e-9)
    peak_999 = float(np.percentile(np.abs(y_clip), 99.9) + 1e-9)
    crest_db = float(np.clip(20.0 * np.log10(peak_999 / rms), 3.5, 22.0))

    if y_2ch.shape[0] >= 2:
        m_w = 0.5 * (y_2ch[0, s0:s1] + y_2ch[1, s0:s1])
        s_w = 0.5 * (y_2ch[0, s0:s1] - y_2ch[1, s0:s1])
        width_pct = int(round(float(np.clip((np.sqrt(np.mean(s_w ** 2)) / (np.sqrt(np.mean(m_w ** 2)) + 1e-6)) * 100.0, 3.0, 95.0))))
    else:
        width_pct = 28

    # Real low_mud_pct + local harshness prominence from 48kHz PSD
    m_full = (f >= 20.0) & (f <= 16000.0)
    m_mud = (f >= 180.0) & (f <= 400.0)
    tot_p = float(np.sum(psd[m_full])) + 1e-18
    mud_pct_real = float(np.clip((float(np.sum(psd[m_mud])) / tot_p) * 100.0, 8.0, 55.0))

    p_pink = psd * np.maximum(f, 20.0)
    sm_pink = np.convolve(p_pink, np.ones(5) / 5.0, mode="same")
    hi_band = sm_pink[(f >= 2100.0) & (f <= 4400.0)]
    ref_lo = sm_pink[(f >= 700.0) & (f <= 1800.0)]
    ref_hi = sm_pink[(f >= 4600.0) & (f <= 6200.0)]
    if len(hi_band) and len(ref_lo) and len(ref_hi):
        pk_db = 10.0 * np.log10(float(np.percentile(hi_band, 90)) + 1e-18)
        ref_db = 10.0 * np.log10(0.65 * float(np.median(ref_lo)) + 0.35 * float(np.median(ref_hi)) + 1e-18)
        harsh_prom_db = round(float(np.clip(pk_db - ref_db, -6.0, 12.0)), 2)
    else:
        harsh_prom_db = 0.0

    bms = sm.get("spectral_bands_ms") or {}
    from scoring_engine import evaluate_tonal_corridor

    g_clean = (genre or "pop").strip().lower()
    if g_clean == "auto":
        g_clean = "pop"
    sm["tonal_corridor"] = evaluate_tonal_corridor(sm.get("tonal_balance_pink"), g_clean, is_lossy=lossy)

    # Heuristic lightweight defect tags + clean_master balance check when CLAP was not run
    voc_mud = _f((sm.get("mix_separation_proxy") or {}).get("vocal_to_mud_db"), 0.0)
    mud_body = _f(bms.get("mud_vs_body_db"), 0.0)
    sib_pct_q = _f(bms.get("sibilance_4500_8000_pct"), 8.5)
    tc_b = (sm["tonal_corridor"] or {}).get("bands") or {}
    tc_abs_sum = sum(abs(_f((v or {}).get("delta_db"), 0.0)) for v in tc_b.values())

    if harsh_prom_db > 2.6:
        top_defect = "harsh_high"
        clean_est = 15.0
    elif mud_body > 3.6 or voc_mud < -7.0:
        top_defect = "mud_low"
        clean_est = 15.0
    elif tc_abs_sum <= 1.2 and mud_body < 3.4 and voc_mud > -6.5 and sib_pct_q < 16.0:
        top_defect = "clean_master"
        clean_est = 56.0
    elif tc_abs_sum <= 2.4 and mud_body < 4.0 and harsh_prom_db <= 1.5:
        top_defect = "vocal_buried" if voc_mud < -5.5 else "clean_master"
        clean_est = 38.0
    else:
        top_defect = "mud_low" if mud_body > 2.8 else "vocal_buried"
        clean_est = 15.0

    return {
        "detected_genre": g_clean,
        "is_instrumental": False,
        "studio_metering": sm,
        "extracted_features": {
            "tempo": 118.0,
            "spectral_profile": {
                "low_mud_pct": round(mud_pct_real, 1),
                "harsh_prominence_db": harsh_prom_db,
                "kick_fund_hz": _peak_hz(48.0, 96.0, 62),
                "mud_peak_hz": int(bms.get("mud_peak_hz") or _peak_hz(180.0, 360.0, 245)),
                "boxy_peak_hz": _peak_hz(370.0, 580.0, 450),
                "harsh_peak_hz": _peak_hz(2100.0, 4500.0, 3250),
                "sibilance_peak_hz": int(bms.get("sibilance_peak_hz") or _peak_hz(5200.0, 9000.0, 6800)),
                "crest_factor_db": round(crest_db, 1),
                "stereo_width_pct": width_pct,
            },
        },
        "clap_diag": {
            "top_defect": top_defect,
            "top_defect_pct": 18.0,
            "clean_master_pct": clean_est,
            "all_probs": {
                "mud_low": 22.0 if top_defect == "mud_low" else 10.0,
                "harsh_high": 22.0 if top_defect == "harsh_high" else 8.0,
                "vocal_buried": 20.0 if top_defect == "vocal_buried" else 10.0,
                "clean_master": clean_est,
            },
        },
    }
