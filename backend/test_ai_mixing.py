"""Verification suite for KKIRI AI Mixing (mix_recipe, mix_dsp_engine, handoff, & endpoints)."""

from __future__ import annotations

import os
import sys
import wave
import tempfile

import numpy as np
from fastapi.testclient import TestClient

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from mix_dsp_engine import process_mix_48k  # noqa: E402
from mix_recipe import build_mix_recipe, quick_analyze_for_mixing  # noqa: E402
import mastering_engine  # noqa: E402
import pro_dsp  # noqa: E402


def _make_synthetic_muddy_vocal_track(sr: int = 48000, sec: float = 12.0) -> np.ndarray:
    """Create a 48kHz stereo track with strong 245Hz mud, buried center vocal, 6.8kHz sib, and wide 90Hz low-end."""
    t = np.linspace(0.0, sec, int(sr * sec), endpoint=False)
    # Kick/sub + wide 90Hz mud + 245Hz mud
    mud_mid = 0.14 * np.sin(2.0 * np.pi * 245.0 * t)
    bass_l = 0.11 * np.sin(2.0 * np.pi * 92.0 * t)
    bass_r = 0.08 * np.sin(2.0 * np.pi * 92.0 * t + 1.1)
    # Center vocal (~1.8k-2.6k) + sibilance burst
    voc = (0.045 * np.sin(2.0 * np.pi * 1950.0 * t) + 0.035 * np.sin(2.0 * np.pi * 2450.0 * t)) * (
        0.5 + 0.5 * np.sin(2.0 * np.pi * 1.2 * t)
    )
    sib = 0.055 * np.sin(2.0 * np.pi * 6800.0 * t) * np.maximum(0.0, np.sin(2.0 * np.pi * 2.5 * t)) ** 6
    # Wide side synth overlapping 2.4k vocal pocket
    side_synth = 0.09 * np.sin(2.0 * np.pi * 2450.0 * t + 0.4) + 0.05 * np.sin(2.0 * np.pi * 440.0 * t)
    l = bass_l + mud_mid + voc + sib + side_synth
    r = bass_r + mud_mid + voc + sib - side_synth
    return np.vstack([l, r]).astype(np.float32) * 0.45


def test_five_archetype_recipes_respect_guardrails():
    # Case 1: Muddy vocal + 3250Hz harsh peak (should shift vp_hz away from 3250Hz)
    c1 = build_mix_recipe(
        {
            "detected_genre": "k-pop",
            "is_instrumental": False,
            "studio_metering": {
                "source_is_lossy": False,
                "loudness_standard": {"integrated_lufs": -11.8},
                "true_peak": {"true_peak_dbtp": -1.2},
                "stereo_phase": {"phase_correlation": 0.72, "low_120hz_side_pct": 18.5, "low_120hz_phase_corr": 0.70},
                "mix_separation_proxy": {"vocal_to_mud_db": -1.4, "center_vocal_focus_db": 1.1, "transient_punch_db": 9.8},
                "spectral_bands_ms": {"mud_peak_hz": 245, "mud_vs_body_db": 2.3, "sibilance_peak_hz": 6800, "sibilance_vs_vocal_db": -1.5, "sibilance_4500_8000_pct": 11.2},
                "tonal_corridor": {"bands": {"mud": {"delta_db": 2.6}, "presence": {"delta_db": -2.1}, "air": {"delta_db": -1.4}}},
            },
            "extracted_features": {"tempo": 124.0, "spectral_profile": {"harsh_peak_hz": 3250, "crest_factor_db": 10.4, "stereo_width_pct": 34}},
            "clap_diag": {"top_defect": "mud_low", "top_defect_pct": 24.5, "second_defect": "vocal_buried", "second_defect_pct": 19.8, "clean_master_pct": 12.0},
        },
        intensity="standard",
        file_name="demo.wav",
    )
    assert c1["vp_hz"] <= 2450
    assert -3.0 <= c1["mud_max_cut_db"] <= -0.5
    assert 0.0 < c1["vp_mid_boost_db"] <= 2.2
    assert -2.2 <= c1["vp_side_duck_max_db"] < 0.0
    assert 80.0 <= c1["side_hpf_hz"] <= 120.0

    # Case 2: Lossy MP3 -> must block 12kHz+ air shelf and enable 9.2kHz silk + 18kHz LPF
    c2 = build_mix_recipe(
        {
            "detected_genre": "pop",
            "studio_metering": {
                "source_is_lossy": True,
                "tonal_corridor": {"bands": {"air_6000_14000": {"delta_db": -2.5}}},
            },
            "clap_diag": {"top_defect": "harsh_high", "top_defect_pct": 22.0, "clean_master_pct": 14.0},
        },
        file_name="demo.mp3",
    )
    assert c2["source_is_lossy"] is True
    assert c2["air_gain_db"] == 0.0
    assert 0.0 <= c2["silk_gain_db"] <= 1.0
    assert c2["lossy_lpf_hz"] == 18000.0

    # Case 3: Instrumental -> vocal pocket completely disabled
    c3 = build_mix_recipe(
        {
            "is_instrumental": True,
            "studio_metering": {"mix_separation_proxy": {"transient_punch_db": 9.2}},
            "clap_diag": {"top_defect": "weak_transient", "top_defect_pct": 28.0, "clean_master_pct": 15.0},
        },
        file_name="beat.wav",
    )
    assert c3["vp_mid_boost_db"] == 0.0
    assert c3["vp_side_duck_max_db"] == 0.0
    assert c3["tr_attack_db"] > 0.5

    # Case 4: Over-compressed hot track -> symmetric A/B trim to -9.5 LUFS
    c4 = build_mix_recipe(
        {
            "studio_metering": {
                "loudness_standard": {"integrated_lufs": -7.4},
                "true_peak": {"true_peak_dbtp": 0.3},
            },
            "extracted_features": {"spectral_profile": {"crest_factor_db": 7.6}},
            "clap_diag": {"top_defect": "over_compressed", "top_defect_pct": 30.0, "clean_master_pct": 18.0},
        },
        file_name="hot.wav",
    )
    assert c4["target_lufs"] == -9.5
    assert abs(c4["ab_ref_trim_db"] - (-2.1)) <= 0.05
    assert c4["tr_sustain_db"] < 0.0

    # Case 5: Clean studio master -> Do-No-Harm gamma_clean and Side HPF bypass
    c5 = build_mix_recipe(
        {
            "studio_metering": {
                "stereo_phase": {"low_120hz_side_pct": 4.0, "low_120hz_phase_corr": 0.90},
            },
            "clap_diag": {"top_defect": "mud_low", "top_defect_pct": 6.0, "clean_master_pct": 78.0},
        },
        file_name="clean.wav",
    )
    assert c5["gamma_clean"] == 0.25
    assert c5["side_hpf_hz"] == 0.0
    assert abs(c5["mud_max_cut_db"]) <= 0.4

    # Case 6: Sparse warm acoustic / lo-fi narrow track -> restrained mud/silk + narrow_width_db + intensity scaling
    c6_narrow = build_mix_recipe(
        {
            "detected_genre": "acoustic",
            "studio_metering": {
                "source_is_lossy": True,
                "stereo_phase": {"phase_correlation": 0.96, "low_120hz_side_pct": 1.0, "low_120hz_phase_corr": 0.96},
                "mix_separation_proxy": {"vocal_to_mud_db": -6.2, "center_vocal_focus_db": 16.5},
                "spectral_bands_ms": {"mud_vs_body_db": 4.9},
                "tonal_corridor": {"bands": {"hi_mid_2000_6000": {"delta_db": -3.0}, "air_6000_14000": {"delta_db": -2.2}}},
            },
            "extracted_features": {"spectral_profile": {"crest_factor_db": 13.0, "stereo_width_pct": 14}},
        },
        intensity="standard",
        file_name="lofi_acoustic.mp3",
    )
    assert c6_narrow["sparse_warm_factor"] >= 0.7
    assert c6_narrow["vp_hz"] <= 2600
    assert abs(c6_narrow["mud_max_cut_db"]) <= 1.85
    assert c6_narrow["silk_gain_db"] <= 0.45
    assert c6_narrow["narrow_width_db"] > 0.3

    # Heavy mud track intensity separation (gentle < standard < strong)
    heavy_mud_payload = {
        "detected_genre": "pop",
        "studio_metering": {
            "mix_separation_proxy": {"vocal_to_mud_db": -14.0, "center_vocal_focus_db": 14.0},
            "spectral_bands_ms": {"mud_vs_body_db": 5.5},
            "tonal_corridor": {"bands": {"hi_mid_2000_6000": {"delta_db": -7.0}, "low_mid_250_500": {"delta_db": 1.8}}},
        },
        "extracted_features": {"spectral_profile": {"crest_factor_db": 10.5, "stereo_width_pct": 34}},
    }
    rg = build_mix_recipe(heavy_mud_payload, intensity="gentle", file_name="heavy.wav")
    rs = build_mix_recipe(heavy_mud_payload, intensity="standard", file_name="heavy.wav")
    rx = build_mix_recipe(heavy_mud_payload, intensity="strong", file_name="heavy.wav")
    assert abs(rg["mud_max_cut_db"]) < abs(rs["mud_max_cut_db"]) < abs(rx["mud_max_cut_db"])
    assert rg["vp_mid_boost_db"] < rs["vp_mid_boost_db"] < rx["vp_mid_boost_db"]


def test_closed_loop_dsp_gates_and_mastering_handoff():
    y = _make_synthetic_muddy_vocal_track(sec=10.0)
    analysis = quick_analyze_for_mixing(y, file_name="test_muddy.wav", genre="pop")
    recipe = build_mix_recipe(analysis, intensity="standard", file_name="test_muddy.wav")

    # 1. Mixed for download (True-Peak limited & LUFS matched)
    y_mixed, metrics, handoff = process_mix_48k(y, recipe, bypass_output_limiter=False)
    b = metrics["before"]
    a = metrics["after"]
    assert abs(a["lufs"] - recipe["target_lufs"]) <= 0.20
    assert a["true_peak_dbtp"] <= -1.00
    assert a["sub_120hz_side_pct"] < b["sub_120hz_side_pct"]
    assert a["vocal_vs_mud_db"] > b["vocal_vs_mud_db"]

    # 2. Mixed for mastering handoff (output limiter bypassed) + Mastering handoff vs naive mastering
    y_mixed_pre, _, handoff_pre = process_mix_48k(y, recipe, bypass_output_limiter=True)
    _, naive_master_metrics = mastering_engine.process_master_dsp(
        y_mixed_pre, style="balanced", intensity="standard", genre="pop", mix_handoff=None
    )
    _, protected_master_metrics = mastering_engine.process_master_dsp(
        y_mixed_pre, style="balanced", intensity="standard", genre="pop", mix_handoff=handoff_pre
    )
    assert protected_master_metrics["handoff_protected"] is True
    assert protected_master_metrics["after"]["true_peak_dbtp"] <= -1.00
    # Note: multiband_max_gr_db stores negative gain reduction (e.g. -0.15 dB vs -0.94 dB)
    assert abs(protected_master_metrics["multiband_max_gr_db"]["mid"]) < abs(
        naive_master_metrics["multiband_max_gr_db"]["mid"]
    )
    assert abs(protected_master_metrics["applied_eq"]["mud_cut_270hz_db"]) <= abs(
        naive_master_metrics["applied_eq"]["mud_cut_270hz_db"]
    )


def test_mix_endpoints_recipe_and_preview():
    from fastapi import FastAPI
    from routers.studio import build_studio_router

    app = FastAPI()
    app.include_router(build_studio_router(lambda p: ({}, [], {}, 0.0, None)))
    client = TestClient(app)

    r_rec = client.post(
        "/api/mix/recipe",
        json={"analysis_payload": {"detected_genre": "k-pop"}, "intensity": "strong", "file_name": "song.wav"},
    )
    assert r_rec.status_code == 200
    body_r = r_rec.json()
    assert body_r["status"] == "success"
    assert body_r["recipe"]["intensity"] == "strong"

    # Write short 4s WAV clip and test /api/mix/preview
    sr = 48000
    y = _make_synthetic_muddy_vocal_track(sr=sr, sec=4.0)
    pcm = np.clip(y.T * 32767.0, -32768, 32767).astype(np.int16)
    tmp_wav = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as f:
            tmp_wav = f.name
        with wave.open(tmp_wav, "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())

        with open(tmp_wav, "rb") as f:
            r_prev = client.post(
                "/api/mix/preview",
                files={"file": ("test.wav", f, "audio/wav")},
                data={"intensity": "standard"},
            )
        assert r_prev.status_code == 200
        prev_json = r_prev.json()
        assert prev_json["status"] == "success"
        assert prev_json["preview_id"]
        assert prev_json["mix_handoff"]["already_mixed"] is True
        assert "after_audio_url" in prev_json and "before_audio_url" in prev_json
    finally:
        if tmp_wav and os.path.exists(tmp_wav):
            os.remove(tmp_wav)
