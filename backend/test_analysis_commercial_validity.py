"""Automated commercial-validity, defect-sensitivity, and regression tests for 1-track analysis."""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any

import librosa
import numpy as np
from scipy import signal

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import deep_coach  # noqa: E402
import mastering_engine  # noqa: E402
import pro_dsp  # noqa: E402
import scoring_engine  # noqa: E402
import sound_doctor  # noqa: E402

SR = 48000


def _biquad_peaking(f0: float, q: float, gain_db: float, fs: int = SR) -> np.ndarray:
    a = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * math.pi * f0 / fs
    alpha = math.sin(w0) / (2.0 * q)
    cos_w0 = math.cos(w0)
    b0 = 1.0 + alpha * a
    b1 = -2.0 * cos_w0
    b2 = 1.0 - alpha * a
    a0 = 1.0 + alpha / a
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha / a
    return np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]], dtype=np.float64)


def _synthesize_commercial_stereo(
    *,
    seconds: float = 16.0,
    target_lufs: float = -8.0,
    peak_ceiling_db: float = -1.0,
    sub_gain: float = 1.0,
    air_gain: float = 1.0,
    vocal_gain: float = 1.0,
    side_width: float = 0.55,
    crest_mode: str = "mastered",
    seed: int = 42,
) -> np.ndarray:
    """
    Build a realistic 48kHz stereo track (kick/sub + mid body + centered vocal harmonic +
    stereo side pads + hi-hat/air percussion) normalized to exact target_lufs.
    """
    rng = np.random.default_rng(seed)
    n = int(SR * seconds)
    t = np.linspace(0.0, seconds, n, endpoint=False, dtype=np.float64)

    # 120 BPM beat grid (0.5s per beat)
    beat_phase = (t * 2.0) % 1.0
    kick_env = np.exp(-beat_phase * 14.0)
    kick_freq_inst = 55.0 + 75.0 * np.exp(-beat_phase * 28.0)
    kick = np.sin(2.0 * math.pi * np.cumsum(kick_freq_inst) / SR) * kick_env

    # Sub-bass sustained line (mono)
    sub = 0.55 * np.sin(2.0 * math.pi * 62.0 * t) + 0.25 * np.sin(2.0 * math.pi * 124.0 * t)

    # Mid-range chord/body (with slight L/R stereo decorrelation)
    chord_mid = (
        0.22 * np.sin(2.0 * math.pi * 330.0 * t)
        + 0.18 * np.sin(2.0 * math.pi * 440.0 * t)
        + 0.15 * np.sin(2.0 * math.pi * 660.0 * t)
        + 0.12 * np.sin(2.0 * math.pi * 880.0 * t)
    )
    pad_side_raw = (
        0.24 * np.sin(2.0 * math.pi * 523.25 * t + 0.4)
        + 0.20 * np.sin(2.0 * math.pi * 783.99 * t + 1.1)
        + 0.14 * np.sin(2.0 * math.pi * 1046.5 * t + 2.0)
    )

    # Centered vocal presence (1.5kHz - 3.6kHz)
    vib = 1.0 + 0.005 * np.sin(2.0 * math.pi * 5.2 * t)
    vocal_env = 0.65 + 0.35 * np.sin(2.0 * math.pi * 0.8 * t)
    vocal = vocal_env * (
        0.24 * np.sin(2.0 * math.pi * 1650.0 * t * vib)
        + 0.28 * np.sin(2.0 * math.pi * 2450.0 * t * vib)
        + 0.20 * np.sin(2.0 * math.pi * 3300.0 * t * vib)
    )

    # Top-end air & percussion (4.5k - 15kHz) via filtered white noise + crisp hi-hats
    white_l = rng.standard_normal(n)
    white_r = rng.standard_normal(n)
    hat_gate = 0.35 + 0.65 * np.exp(-((t * 4.0) % 1.0) * 18.0)

    sos_hi_sib = signal.butter(4, [4500.0, 8200.0], btype="bandpass", fs=SR, output="sos")
    sos_hi_air = signal.butter(4, [9500.0, 15500.0], btype="bandpass", fs=SR, output="sos")

    sib_l = signal.sosfilt(sos_hi_sib, white_l) * hat_gate
    sib_r = signal.sosfilt(sos_hi_sib, white_r) * hat_gate
    air_l = signal.sosfilt(sos_hi_air, white_l) * hat_gate
    air_r = signal.sosfilt(sos_hi_air, white_r) * hat_gate

    mid = (0.95 * sub_gain) * (0.85 * kick + 0.55 * sub) + 0.70 * chord_mid + (1.10 * vocal_gain) * vocal
    if crest_mode == "unmastered":
        # Spiky transients to simulate raw unmastered mix crest (> 12 dB)
        spike_env = 1.0 + 2.8 * np.exp(-beat_phase * 42.0)
        mid = mid * spike_env * 0.35

    # Verse -> Chorus realistic macro-dynamic envelope (~3.5 LU LRA)
    macro_env = np.where(t < seconds * 0.45, 0.72, 1.05)

    # Stereo side pads + vocal doubling/reverb shimmer in 1.2-4.2kHz (realistic c_foc ~ 6-9 dB & stereo width ~ 30%)
    vocal_side_amb = 0.28 * vocal_env * (
        0.24 * np.sin(2.0 * math.pi * 1654.0 * t + 0.9)
        + 0.28 * np.sin(2.0 * math.pi * 2457.0 * t + 1.7)
        + 0.20 * np.sin(2.0 * math.pi * 3311.0 * t + 2.4)
    )
    side = side_width * (0.75 * pad_side_raw + vocal_side_amb)

    left = macro_env * (mid + side + air_gain * (0.12 * sib_l + 0.24 * air_l))
    right = macro_env * (mid - side + air_gain * (0.12 * sib_r + 0.24 * air_r))
    stereo = np.vstack([left, right]).astype(np.float64)

    # Remove DC & subsonic below 25Hz
    sos_hpf = signal.butter(2, 25.0, btype="high", fs=SR, output="sos")
    stereo = signal.sosfilt(sos_hpf, stereo, axis=-1)

    # Iteratively match target_lufs + gentle mastering limiter ceiling
    ceiling_lin = 10.0 ** (peak_ceiling_db / 20.0)
    for _ in range(3):
        cur_lufs = pro_dsp._compute_loudness_standard(stereo.astype(np.float32))["integrated_lufs"]
        gain_lin = 10.0 ** ((target_lufs - cur_lufs) / 20.0)
        stereo = stereo * gain_lin
        if peak_ceiling_db < 0.0:
            # Smooth soft saturation + ceiling clamp for clean mastered behavior
            stereo = np.tanh(stereo / (ceiling_lin * 1.15)) * (ceiling_lin * 1.15)
            max_p = float(np.max(np.abs(stereo))) + 1e-12
            if max_p > ceiling_lin:
                stereo = stereo * (ceiling_lin / max_p)

    # Final exact LUFS trim if below ceiling
    cur_lufs = pro_dsp._compute_loudness_standard(stereo.astype(np.float32))["integrated_lufs"]
    if peak_ceiling_db >= 0.0:
        stereo = stereo * (10.0 ** ((target_lufs - cur_lufs) / 20.0))

    return stereo.astype(np.float32)


def _build_analysis_bundle(
    y_stereo_48k: np.ndarray,
    *,
    genre: str,
    clap_raw_score: float = 78.0,
    clap_top_defect: str = "mud_low",
    is_lossy: bool = False,
) -> dict[str, Any]:
    """Run pro_dsp + spectral_profile + Engine B + Sound Doctor on a 48kHz stereo array."""
    y_mono_48k = 0.5 * (y_stereo_48k[0] + y_stereo_48k[1])
    y_scan = librosa.resample(y_mono_48k, orig_sr=SR, target_sr=11025)
    y_22k = librosa.resample(y_mono_48k, orig_sr=SR, target_sr=22050)
    y_harm, y_perc = librosa.effects.hpss(y_22k)

    metering = pro_dsp.extract_studio_pro_metering(
        y_stereo_48k,
        highlight_offset=0.0,
        y_scan_11k=y_scan,
        y_harm_22k=y_harm,
        y_perc_22k=y_perc,
        sr_full=SR,
    )

    rms = librosa.feature.rms(y=y_22k)[0]
    mean_rms = float(np.mean(rms))
    legacy_loudness = float(np.clip(20 * np.log10(mean_rms + 1e-6) + 4.5, -30.0, -1.0))

    stft_mag = np.abs(librosa.stft(y_22k, n_fft=2048))
    raw_spec = np.mean(stft_mag ** 2, axis=1) + 1e-12
    freqs = librosa.fft_frequencies(sr=22050, n_fft=2048)
    tilt_weights = np.power(np.maximum(freqs, 20.0) / 250.0, 0.72)
    mean_spec = raw_spec * tilt_weights

    def band_energy(lo: float, hi: float) -> float:
        m = (freqs >= lo) & (freqs < hi)
        return float(np.sum(mean_spec[m])) if np.any(m) else 1e-12

    def peak_hz(lo: float, hi: float, fb: int) -> int:
        m = (freqs >= lo) & (freqs <= hi)
        if not np.any(m):
            return fb
        sf_arr = freqs[m]
        ss_arr = mean_spec[m]
        return int(round(float(sf_arr[int(np.argmax(ss_arr))])))

    e_sub = band_energy(20.0, 68.0)
    e_low = band_energy(68.0, 280.0)
    e_mid = band_energy(280.0, 1200.0)
    e_pres = band_energy(1200.0, 4800.0)
    e_air = band_energy(4800.0, 11000.0)
    e_tot = e_sub + e_low + e_mid + e_pres + e_air + 1e-9

    peak_amp = float(np.percentile(np.abs(y_22k), 99.9) + 1e-6)
    crest_factor_db = round(float(np.clip(20.0 * np.log10(peak_amp / (mean_rms + 1e-6)), 3.5, 22.0)), 1)

    mid_sig = 0.5 * (y_stereo_48k[0] + y_stereo_48k[1])
    side_sig = 0.5 * (y_stereo_48k[0] - y_stereo_48k[1])
    stereo_width_pct = int(
        round(float(np.clip((np.sqrt(np.mean(side_sig ** 2)) / (np.sqrt(np.mean(mid_sig ** 2)) + 1e-6)) * 100.0, 3.0, 95.0)))
    )

    bands_ms = metering["spectral_bands_ms"]
    spec_profile = {
        "sub_pct": round((e_sub / e_tot) * 100.0, 1),
        "low_mud_pct": round((e_low / e_tot) * 100.0, 1),
        "mid_body_pct": round((e_mid / e_tot) * 100.0, 1),
        "presence_pct": round((e_pres / e_tot) * 100.0, 1),
        "air_pct": round((e_air / e_tot) * 100.0, 1),
        "kick_fund_hz": peak_hz(48.0, 96.0, 62),
        "mud_peak_hz": int(bands_ms["mud_peak_hz"]),
        "boxy_peak_hz": peak_hz(360.0, 720.0, 460),
        "harsh_peak_hz": peak_hz(2400.0, 4800.0, 3350),
        "sibilance_peak_hz": int(bands_ms["sibilance_peak_hz"]),
        "crest_factor_db": crest_factor_db,
        "stereo_width_pct": stereo_width_pct,
        "sibilance_pct": bands_ms["sibilance_4500_8000_pct"],
        "true_air_10k_pct": bands_ms["air_10000_16000_pct"],
        "sibilance_vs_vocal_db": bands_ms["sibilance_vs_vocal_db"],
        "mud_vs_body_db": bands_ms["mud_vs_body_db"],
    }

    audio_feats = {
        "danceability": 0.72,
        "energy": 0.74,
        "loudness": round(legacy_loudness, 2),
        "tempo": 120.0,
        "speechiness": 0.08,
        "acousticness": 0.60 if genre in {"acoustic", "jazz"} else 0.12,
        "valence": 0.55,
        "key_name": "C Major",
        "spectral_profile": spec_profile,
        "studio_metering": metering,
    }

    eng_b, breakdown = scoring_engine.compute_studio_engine_b(
        audio_feats,
        metering,
        genre,
        clap_raw_score=clap_raw_score,
        is_lossy=is_lossy,
    )
    if breakdown.get("tonal_corridor"):
        metering["tonal_corridor"] = breakdown["tonal_corridor"]
    metering["source_is_lossy"] = is_lossy
    timeline = [
        {"name": "Intro", "energy": 55, "loudness": legacy_loudness - 2.0},
        {"name": "Verse", "energy": 65, "loudness": legacy_loudness - 1.0},
        {"name": "Chorus", "energy": 82, "loudness": legacy_loudness},
        {"name": "Outro", "energy": 52, "loudness": legacy_loudness - 2.5},
    ]
    chart_target = {"loudness": scoring_engine.GENRE_LUFS_TARGETS.get(genre, -8.5), "bpm": 120, "energy": 0.74, "danceability": 0.72}
    feedback = sound_doctor.generate_sound_doctor(
        audio_feats,
        timeline,
        genre,
        chart_target,
        clap_diag={"top_defect": clap_top_defect, "clean_master_pct": 25.0, "all_probs": {}},
        top_ref=None,
        final_score=round(76.0 * 0.55 + eng_b * 0.45, 1),
        studio_metering=metering,
        is_instrumental=False,
        is_lossy=is_lossy,
    )
    return {
        "metering": metering,
        "audio_feats": audio_feats,
        "engine_b": eng_b,
        "breakdown": breakdown,
        "feedback": feedback,
    }


def test_clean_commercial_masters_score_high_without_false_positives():
    cases = [
        ("k-pop", -8.0, 1.0, 1.0, 78.0),
        ("hip-hop", -8.2, 1.45, 0.90, 76.0),
        ("acoustic", -12.2, 0.55, 0.65, 76.0),
        ("jazz", -13.0, 0.50, 0.60, 75.0),
        ("pop", -14.0, 1.0, 1.0, 78.0),  # streaming-normalized commercial master
    ]
    forbidden = {"M04_SIBILANCE", "M05_NARROW_STEREO", "M07_OVER_COMPRESSED", "M08_UNDER_LOUDNESS", "M16_TRUE_PEAK_CLIP"}
    summary_rows = []
    for genre, lufs, sub_g, air_g, clap_s in cases:
        y = _synthesize_commercial_stereo(target_lufs=lufs, sub_gain=sub_g, air_gain=air_g)
        b = _build_analysis_bundle(y, genre=genre, clap_raw_score=clap_s)
        mod_ids = {item["module_id"] for item in b["feedback"]}
        crit_ids = {item["module_id"] for item in b["feedback"] if item.get("status") == "critical"}
        summary_rows.append((genre, lufs, b["engine_b"], b["breakdown"]["penalties"], sorted(mod_ids)))

        assert b["engine_b"] >= 76.0, f"{genre} clean master scored too low: {b['engine_b']} ({b['breakdown']})"
        assert not (crit_ids & forbidden), f"{genre} triggered false critical defect: {crit_ids}"
        assert "M04_SIBILANCE" not in mod_ids, f"{genre} clean master false-triggered M04_SIBILANCE: {mod_ids}"
    print("\n[Clean Commercial]", summary_rows)


def test_six_targeted_defects_trigger_expected_drop_and_prescription():
    y_clean = _synthesize_commercial_stereo(target_lufs=-8.0, peak_ceiling_db=-1.0)
    clean = _build_analysis_bundle(y_clean, genre="k-pop", clap_raw_score=78.0)

    # 1. Mud boost (+6.5dB @ 240Hz)
    sos_mud = _biquad_peaking(240.0, 1.6, 7.5)
    y_mud = signal.sosfilt(sos_mud, y_clean, axis=-1).astype(np.float32)
    res_mud = _build_analysis_bundle(y_mud, genre="k-pop", clap_raw_score=64.0, clap_top_defect="mud_low")
    assert res_mud["metering"]["spectral_bands_ms"]["mud_vs_body_db"] > clean["metering"]["spectral_bands_ms"]["mud_vs_body_db"] + 2.0
    assert res_mud["engine_b"] < clean["engine_b"] - 4.0
    assert "M01_MUD_LOW" in {x["module_id"] for x in res_mud["feedback"]}

    # 2. Sibilance spike (+9dB @ 6.5kHz)
    sos_sib = _biquad_peaking(6500.0, 2.5, 9.5)
    y_sib = signal.sosfilt(sos_sib, y_clean, axis=-1).astype(np.float32)
    res_sib = _build_analysis_bundle(y_sib, genre="k-pop", clap_raw_score=66.0, clap_top_defect="harsh_high")
    assert res_sib["metering"]["spectral_bands_ms"]["sibilance_vs_vocal_db"] > clean["metering"]["spectral_bands_ms"]["sibilance_vs_vocal_db"] + 4.0
    assert res_sib["engine_b"] < clean["engine_b"] - 4.0
    assert "M04_SIBILANCE" in {x["module_id"] for x in res_sib["feedback"]}

    # 3. 6kHz LPF Dull bounce (missing air)
    sos_lpf = signal.butter(4, 5800.0, btype="low", fs=SR, output="sos")
    y_dull = signal.sosfilt(sos_lpf, y_clean, axis=-1).astype(np.float32)
    res_dull = _build_analysis_bundle(y_dull, genre="k-pop", clap_raw_score=62.0)
    assert res_dull["metering"]["spectral_bands_ms"]["air_10000_16000_pct"] < 1.0
    assert res_dull["engine_b"] < clean["engine_b"] - 10.0
    assert "M13_AIR_DEFICIENCY" in {x["module_id"] for x in res_dull["feedback"]}

    # 4. True-Peak clipping (+1.4 dBTP)
    y_clip = (y_clean * 1.65).astype(np.float32)
    res_clip = _build_analysis_bundle(y_clip, genre="k-pop", clap_raw_score=65.0)
    assert res_clip["metering"]["true_peak"]["true_peak_dbtp"] > 0.2
    assert res_clip["engine_b"] < clean["engine_b"] - 5.0
    assert "M16_TRUE_PEAK_CLIP" in {x["module_id"] for x in res_clip["feedback"]}

    # 5. Quiet unmastered demo (-17 LUFS, high crest)
    y_quiet = _synthesize_commercial_stereo(target_lufs=-17.0, peak_ceiling_db=-3.5, crest_mode="unmastered")
    res_quiet = _build_analysis_bundle(y_quiet, genre="k-pop", clap_raw_score=58.0)
    assert res_quiet["engine_b"] < clean["engine_b"] - 15.0
    assert "M08_UNDER_LOUDNESS" in {x["module_id"] for x in res_quiet["feedback"]}

    # 6. Wide Sub-120Hz Phase Leak (bass in Side channel)
    y_sub_leak = y_clean.copy()
    t = np.linspace(0.0, y_clean.shape[1] / SR, y_clean.shape[1], endpoint=False, dtype=np.float32)
    side_sub = 0.22 * np.sin(2.0 * math.pi * 65.0 * t)
    y_sub_leak[0] += side_sub
    y_sub_leak[1] -= side_sub
    res_phase = _build_analysis_bundle(y_sub_leak, genre="k-pop", clap_raw_score=68.0)
    assert res_phase["metering"]["stereo_phase"]["low_120hz_side_pct"] > 18.0
    assert res_phase["engine_b"] < clean["engine_b"] - 6.0
    assert "M17_LOW_MONO_PHASE" in {x["module_id"] for x in res_phase["feedback"]}

    print(
        "\n[Defect Sensitivity]",
        {
            "clean": clean["engine_b"],
            "mud": res_mud["engine_b"],
            "sibilance": res_sib["engine_b"],
            "dull_6k_lpf": res_dull["engine_b"],
            "tp_clip": res_clip["engine_b"],
            "quiet_demo": res_quiet["engine_b"],
            "sub_phase_leak": res_phase["engine_b"],
        },
    )


def test_mastering_self_consistency_improves_engine_b():
    y_demo = _synthesize_commercial_stereo(target_lufs=-16.5, peak_ceiling_db=-3.0, crest_mode="unmastered")
    before = _build_analysis_bundle(y_demo, genre="k-pop", clap_raw_score=60.0)
    y_mastered, m_metrics = mastering_engine.process_master_dsp(
        y_demo, style="balanced", intensity="standard", genre="k-pop"
    )
    after = _build_analysis_bundle(y_mastered, genre="k-pop", clap_raw_score=76.0)

    assert m_metrics["after"]["true_peak_dbtp"] <= -0.95
    assert after["engine_b"] > before["engine_b"] + 8.0
    assert "M08_UNDER_LOUDNESS" not in {x["module_id"] for x in after["feedback"]}
    print(f"\n[Mastering Consistency] Before: {before['engine_b']} -> After: {after['engine_b']}")


def test_engine_a_genre_fairness_and_real_structure():
    good_struct = {"chorus_vs_verse_db": 2.4, "hook_timing_status": "FAST_STREAMING_HOOK"}
    flat_struct = {"chorus_vs_verse_db": 0.1, "hook_timing_status": "SLOW_INTRO_SKIP_RISK"}

    acoustic_fit = scoring_engine.compute_genre_aware_structure_fit("acoustic", 0.48, 0.44, good_struct)
    rnb_fit = scoring_engine.compute_genre_aware_structure_fit("r-n-b", 0.64, 0.58, good_struct)
    flat_fit = scoring_engine.compute_genre_aware_structure_fit("k-pop", 0.72, 0.78, flat_struct)
    good_kpop_fit = scoring_engine.compute_genre_aware_structure_fit("k-pop", 0.72, 0.78, good_struct)

    assert acoustic_fit >= 0.90
    assert rnb_fit >= 0.90
    assert good_kpop_fit > flat_fit + 0.10


def test_lufs_unification_and_backward_compatibility():
    y = _synthesize_commercial_stereo(target_lufs=-11.6, peak_ceiling_db=-1.0)
    b = _build_analysis_bundle(y, genre="k-pop", clap_raw_score=72.0)

    # Deliberately set legacy loudness differently to verify Sound Doctor trusts integrated_lufs
    b["audio_feats"]["loudness"] = -14.8
    true_lufs = round(float(b["metering"]["loudness_standard"]["integrated_lufs"]), 1)

    qa_ctx = sound_doctor.build_doctor_qa_context(
        audio_feats=b["audio_feats"],
        detected_genre="k-pop",
        chart_target={"loudness": -7.8},
        feedback_list=b["feedback"],
        similar_tracks=[],
        engine_a_score=78.0,
        engine_b_score=b["engine_b"],
    )
    assert qa_ctx["variables"]["current_lufs"] == true_lufs

    for req_key in ("loudness_standard", "true_peak", "stereo_phase", "mix_separation_proxy", "spectral_bands_ms", "tonal_balance_pink", "structure_analysis"):
        assert req_key in b["metering"]
    assert "plr_db" in b["metering"]["loudness_standard"]
    assert "psr_db" in b["metering"]["loudness_standard"]


def test_format_aware_lossless_vs_lossy_true_peak():
    y_clean = _synthesize_commercial_stereo(target_lufs=-8.0, peak_ceiling_db=-1.0)
    y_overshoot = (y_clean * 1.65).astype(np.float32)  # ~ +1.6 dBTP

    wav_res = _build_analysis_bundle(y_overshoot, genre="k-pop", clap_raw_score=76.0, is_lossy=False)
    mp3_res = _build_analysis_bundle(y_overshoot, genre="k-pop", clap_raw_score=76.0, is_lossy=True)

    assert "M16_TRUE_PEAK_CLIP" in {x["module_id"] for x in wav_res["feedback"]}
    assert "M16_TRUE_PEAK_CLIP" not in {x["module_id"] for x in mp3_res["feedback"]}
    assert mp3_res["engine_b"] > wav_res["engine_b"] + 5.0


def test_closed_loop_daw_prescription_improves_track():
    """Verify that applying prescribed safe M/S DSP edits genuinely improves the track's metrics & score."""
    y_base = _synthesize_commercial_stereo(target_lufs=-8.8, peak_ceiling_db=-1.2)
    # Inject 3 real mix problems: 240Hz mud + 6kHz LPF dullness + 65Hz sub-bass stereo leak
    sos_mud = _biquad_peaking(240.0, 1.5, 6.5)
    y_bad = signal.sosfilt(sos_mud, y_base, axis=-1)
    sos_lpf = signal.butter(4, 5800.0, btype="low", fs=SR, output="sos")
    y_bad = signal.sosfilt(sos_lpf, y_bad, axis=-1)
    t = np.linspace(0.0, y_bad.shape[1] / SR, y_bad.shape[1], endpoint=False, dtype=np.float32)
    side_sub = 0.16 * np.sin(2.0 * math.pi * 65.0 * t)
    y_bad[0] += side_sub
    y_bad[1] -= side_sub
    y_bad = y_bad.astype(np.float32)

    before = _build_analysis_bundle(y_bad, genre="k-pop", clap_raw_score=62.0, clap_top_defect="mud_low")
    before_mods = {x["module_id"] for x in before["feedback"]}
    assert "M13_AIR_DEFICIENCY" in before_mods or "M01_MUD_LOW" in before_mods or "M17_LOW_MONO_PHASE" in before_mods

    # Apply the exact prescribed surgical M/S fixes (bounded ±2.5dB + 120Hz Side HPF + Mid/Side vocal pocket)
    mid = 0.5 * (y_bad[0] + y_bad[1])
    side = 0.5 * (y_bad[0] - y_bad[1])

    # 1) 120Hz Side HPF (Bass Mono)
    sos_side_hpf = signal.butter(4, 120.0, btype="high", fs=SR, output="sos")
    side = signal.sosfilt(sos_side_hpf, side)
    # 2) Cut 240Hz mud (Mid -2.5dB, Side -2.5dB, Q=1.2)
    mid = signal.sosfilt(_biquad_peaking(240.0, 1.2, -2.5), mid)
    side = signal.sosfilt(_biquad_peaking(240.0, 1.2, -2.5), side)
    # 3) Presence pocket (Mid +1.8dB @ 3kHz, Side -1.2dB @ 3kHz)
    mid = signal.sosfilt(_biquad_peaking(3000.0, 1.2, 1.8), mid)
    side = signal.sosfilt(_biquad_peaking(3000.0, 1.2, -1.2), side)
    # 4) Gentle top-end Air recovery (+3.0dB @ 10.5kHz on Side+Mid to offset dull bounce within safe bounds)
    # Note: 5.8kHz 4th-order LPF already attenuated 11kHz by >20dB, so add gentle +2.5dB @ 8kHz + 10kHz shelf
    mid = signal.sosfilt(_biquad_peaking(8500.0, 0.7, 2.5), mid)
    side = signal.sosfilt(_biquad_peaking(9500.0, 0.7, 2.5), side)

    y_fixed = np.vstack([mid + side, mid - side]).astype(np.float32)
    # Match LUFS to before so improvement is NOT a volume trick
    lufs_b = before["metering"]["loudness_standard"]["integrated_lufs"]
    lufs_a = pro_dsp._compute_loudness_standard(y_fixed)["integrated_lufs"]
    y_fixed = (y_fixed * (10.0 ** ((lufs_b - lufs_a) / 20.0))).astype(np.float32)

    after = _build_analysis_bundle(y_fixed, genre="k-pop", clap_raw_score=74.0)
    assert after["metering"]["stereo_phase"]["low_120hz_side_pct"] < 3.0
    assert after["metering"]["spectral_bands_ms"]["mud_vs_body_db"] < before["metering"]["spectral_bands_ms"]["mud_vs_body_db"] - 1.0
    assert after["metering"]["mix_separation_proxy"]["vocal_to_mud_db"] > before["metering"]["mix_separation_proxy"]["vocal_to_mud_db"] + 2.0
    assert after["engine_b"] > before["engine_b"] + 5.0
    print(f"\n[Closed-Loop DAW Fix] Before: {before['engine_b']} -> After (Loudness-Matched): {after['engine_b']}")


def test_deep_coach_prompt_grounding_and_jargon_sanitization():
    y = _synthesize_commercial_stereo(target_lufs=-8.0, peak_ceiling_db=-1.0)
    b = _build_analysis_bundle(y, genre="k-pop", clap_raw_score=78.0, is_lossy=True)
    prompt = deep_coach._build_coaching_prompt(
        metering=b["metering"],
        context_info={
            "file_name": "demo_track.mp3",
            "source_is_lossy": True,
            "detected_genre": "k-pop",
            "bpm": 120.0,
            "key_name": "C Major",
            "is_instrumental": False,
            "spectral_profile": b["audio_feats"]["spectral_profile"],
        },
        highlight_offset=0.0,
        clip_dur=30.0,
        daw_id="logic",
        lang="ko",
    )
    assert "tonal_balance_pink" in prompt
    assert "tonal_corridor" in prompt
    assert "plr_db" in prompt
    assert "±1.0 to ±3.0 dB" in prompt
    assert "source_is_lossy" in prompt

    cleaned_ko = deep_coach._humanize_jargon("plr_db 10.2, hi_mid_2000_6000_db -4.5", lang="ko")
    assert "plr_db" not in cleaned_ko
    assert "hi_mid_2000_6000_db" not in cleaned_ko
