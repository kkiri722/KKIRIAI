import asyncio
import os
import sys
import json
import tempfile
import threading
import warnings
from typing import Any

import joblib
import librosa
import numpy as np
import pandas as pd
import torch
from fastapi import FastAPI, UploadFile, File, Form, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from catboost import CatBoostRegressor
from transformers import ClapModel, ClapProcessor

_HERE_DIR = os.path.dirname(os.path.abspath(__file__))
if _HERE_DIR not in sys.path:
    sys.path.insert(0, _HERE_DIR)

from hub_economy import (  # noqa: E402
    EconomyError,
    HUB_ECONOMY,
    is_admin_email,
    verify_supabase_user_token,
)
from runtime import (  # noqa: E402
    DEEP_COACH_GUARD,
    DEFAULT_CHART_DNA,
    audio_concurrency_slot,
    check_predict_quota,
    ensure_monthly_chart_fresh,
    extract_bearer_token,
    get_client_ip,
    get_monthly_chart_db,
    is_delegated_hub_request,
    save_checked_audio_upload,
)
from pro_dsp import extract_studio_pro_metering  # noqa: E402
from mastering_engine import cache_preview_clip_from_full_48k  # noqa: E402
from sound_doctor import build_doctor_qa_context, generate_sound_doctor  # noqa: E402

warnings.filterwarnings("ignore")

app = FastAPI(title="KKIRI AI Sound Producer - Dual-Brain Hit Predictor API")

ALLOWED_ORIGINS = [
    "https://kkiri-ai.netlify.app",
    "https://www.kkiriplug.com",
    "https://kkiriplug.com",
    "https://kkiri-plug.pages.dev",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
]
_EXTRA_CORS = [
    o.strip()
    for o in os.environ.get("KKIRI_CORS_ORIGINS", "").split(",")
    if o.strip()
]
for _origin in _EXTRA_CORS:
    if _origin not in ALLOWED_ORIGINS:
        ALLOWED_ORIGINS.append(_origin)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_origin_regex=r"^https://([a-z0-9-]+\.)?kkiri-?plug\.pages\.dev$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Accept", "Origin", "X-KKIRI-Device"],
    expose_headers=[
        "Content-Disposition",
        "X-KKIRI-Master-Metrics",
        "X-KKIRI-Shells-Spent",
        "X-KKIRI-Used-Source",
        "X-KKIRI-Tokens-Remaining",
    ],
)

# =====================================================================
# 1. 좌뇌(CatBoostRegressor v1.0 검증 모델) + 듀얼 스코어 벤치마크 로드
# =====================================================================
print("🧠 [좌뇌] CatBoostRegressor(73,975곡 정예 모델) & 듀얼 벤치마크 로딩 중...")
MODEL = CatBoostRegressor()
MODEL.load_model(os.path.join(_HERE_DIR, "best_catboost_regressor.cbm"))
MODEL_COLUMNS = joblib.load(os.path.join(_HERE_DIR, "model_columns.pkl"))

with open(os.path.join(_HERE_DIR, "dual_score_benchmarks.json"), "r", encoding="utf-8") as f:
    DUAL_BENCHMARKS = json.load(f)

_MUSICDATA_CSV_PATH = os.path.join(_HERE_DIR, "musicdata.csv")

# musicdata.csv 로드 (레퍼런스 히트곡 TOP 5 매칭용)
HIT_SONGS_DF = None
if os.path.exists(_MUSICDATA_CSV_PATH):
    try:
        raw_df = pd.read_csv(_MUSICDATA_CSV_PATH)
        clean_df = raw_df.dropna(subset=["track_name", "artists"]).drop_duplicates(subset=["track_id"])
        clean_df = clean_df[
            (clean_df["popularity"] >= 65)
            & (clean_df["speechiness"] < 0.66)
            & (clean_df["duration_ms"] >= 60000)
        ].copy()
        HIT_SONGS_DF = clean_df.drop_duplicates(subset=["track_name", "artists"]).reset_index(drop=True)
        print(f"✅ 실제 히트곡 레퍼런스 {len(HIT_SONGS_DF):,}곡 로드 완료!")
    except Exception as e:
        print(f"⚠️ musicdata.csv 로드 오류: {e}")

FALLBACK_TRACKS = [
    {"title": "Super Shy", "artist": "NewJeans", "genre": "K-POP", "tempo": 150, "loudness": -6.0, "danceability": 0.78, "energy": 0.82, "valence": 0.76, "acousticness": 0.12, "popularity": 88},
    {"title": "Seven (feat. Latto)", "artist": "Jung Kook", "genre": "K-POP", "tempo": 125, "loudness": -4.5, "danceability": 0.80, "energy": 0.83, "valence": 0.89, "acousticness": 0.31, "popularity": 92},
    {"title": "Blinding Lights", "artist": "The Weeknd", "genre": "POP", "tempo": 171, "loudness": -5.9, "danceability": 0.51, "energy": 0.73, "valence": 0.33, "acousticness": 0.002, "popularity": 95},
    {"title": "Levitating", "artist": "Dua Lipa", "genre": "POP", "tempo": 103, "loudness": -5.3, "danceability": 0.70, "energy": 0.83, "valence": 0.92, "acousticness": 0.01, "popularity": 89},
    {"title": "LOVE DIVE", "artist": "IVE", "genre": "K-POP", "tempo": 118, "loudness": -5.1, "danceability": 0.70, "energy": 0.71, "valence": 0.54, "acousticness": 0.04, "popularity": 86},
]

# =====================================================================
# 2. 우뇌(LAION-CLAP) 딥러닝 로드 & Zero-Latency 자동 장르 감지
# =====================================================================
print("🎧 [우뇌] 사전학습 오디오 딥러닝(LAION-CLAP) 로딩 중...")
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
CLAP_MODEL_ID = "laion/clap-htsat-unfused"
CLAP_PROCESSOR: Any = ClapProcessor.from_pretrained(CLAP_MODEL_ID)
CLAP_MODEL: Any = ClapModel.from_pretrained(CLAP_MODEL_ID).to(DEVICE)  # type: ignore
CLAP_MODEL.eval()

HIT_PROMPTS = [
    "well-mastered commercial hit song with clear vocals, punchy balanced mix, and high studio production quality",
    "unmixed amateur rough bedroom demo recording with muddy low-end, harsh frequencies, and weak dynamics"
]

MIX_DIAG_PROMPTS = [
    ("clean_master", "clean balanced studio master with clear vocals, tight sub-bass, and crisp stereo imaging"),
    ("mud_low", "muddy boomy low-end and boxy low-mid frequency buildup masking the mix"),
    ("vocal_buried", "recessed quiet vocals buried behind loud backing instruments"),
    ("harsh_high", "harsh piercing sibilant high-mid frequencies causing ear fatigue"),
    ("narrow_dry", "flat dry narrow mix lacking stereo depth and spatial dimension"),
    ("weak_transient", "soft weak drum transients lacking kick punch and rhythmic attack"),
    ("over_compressed", "heavily squashed distorted brickwall over-compressed master lacking dynamic breathing room"),
]

GENRE_CANDIDATES = [
    ("hip-hop", "american hip-hop rap trap music with rhythmic rapping vocals, heavy 808 sub-bass, and crisp hi-hats"),
    ("k-pop", "upbeat modern K-pop idol dance pop song with polished group vocals and bright synths"),
    ("pop", "mainstream commercial pop song with catchy melodic chorus and radio-friendly production"),
    ("r-n-b", "smooth contemporary R&B soul track with groovy bassline and emotional soulful vocals"),
    ("rock", "energetic rock band song with distorted electric guitars and live acoustic drums"),
    ("edm", "electronic dance music club festival track with synthesizer drop and four-on-the-floor kick"),
    ("indie", "indie pop alternative bedroom studio song with dreamy guitars and relaxed vocals"),
    ("acoustic", "intimate acoustic singer-songwriter ballad with acoustic guitar or solo piano"),
    ("jazz", "smooth jazz lounge track with saxophone, upright bass, and swing piano chords"),
]

KEY_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def fmt_sec(sec: float) -> str:
    m = int(sec // 60)
    s = int(sec % 60)
    return f"{m}:{s:02d}"


# =====================================================================
# 3. 오리지널 Librosa 피처 추출 수식 100% 보존 (수정 금지 원칙 준수)
# =====================================================================
def extract_full_audio_features(file_path: str, cache_master_clip: bool = False):
    # 단일 디코딩 통합: 48kHz 스테레오로 1회만 로드 후 메모리에서 슬라이싱/다운샘플링
    y_full, _ = librosa.load(file_path, sr=48000, mono=False)
    total_samples = y_full.shape[-1] if y_full.ndim > 1 else len(y_full)
    total_duration = total_samples / 48000.0
    duration_ms = int(total_duration * 1000)

    y_mono_48k = librosa.to_mono(y_full) if y_full.ndim == 2 else y_full
    # 전체 스캔용 11025Hz 다운샘플 (내장 soxr 리샘플러 사용)
    y_scan = librosa.resample(y_mono_48k, orig_sr=48000, target_sr=11025)
    sr_scan = 11025
    hop_scan = 512
    frame_rms = librosa.feature.rms(y=y_scan, hop_length=hop_scan)[0]

    win_45 = int((45.0 * sr_scan) / hop_scan)
    if len(frame_rms) > win_45:
        best_45 = int(np.argmax(np.convolve(frame_rms, np.ones(win_45), mode="valid")))
        highlight_offset = (best_45 * hop_scan) / sr_scan
    else:
        highlight_offset = 0.0

    win_15 = int((15.0 * sr_scan) / hop_scan)
    if len(frame_rms) > win_15:
        best_15 = int(np.argmax(np.convolve(frame_rms, np.ones(win_15), mode="valid")))
        viral_start = round((best_15 * hop_scan) / sr_scan, 1)
    else:
        viral_start = 0.0
    viral_end = round(min(total_duration, viral_start + 15.0), 1)

    section_defs = [
        ("Intro (도입부)", 0.0, 0.15),
        ("Verse (전개부)", 0.15, 0.42),
        ("Chorus (메인 드롭)", 0.42, 0.78),
        ("Outro (마무리)", 0.78, 1.00),
    ]
    timeline_sections = []
    total_frames = len(frame_rms)
    for sec_name, r_start, r_end in section_defs:
        f_s = int(total_frames * r_start)
        f_e = max(f_s + 1, int(total_frames * r_end))
        sec_rms = float(np.mean(frame_rms[f_s:f_e]))
        sec_db = round(float(np.clip(20 * np.log10(sec_rms + 1e-6) + 4.5, -30.0, -1.0)), 1)
        sec_energy = int(np.clip(sec_rms * 5.5 * 100, 18, 98))
        s_sec = round(total_duration * r_start, 1)
        e_sec = round(total_duration * r_end, 1)
        timeline_sections.append({
            "name": sec_name,
            "start_sec": s_sec,
            "end_sec": e_sec,
            "time_label": f"{fmt_sec(s_sec)} ~ {fmt_sec(e_sec)}",
            "energy": sec_energy,
            "loudness": sec_db
        })

    # 45초 하이라이트 구간 메모리 슬라이싱 + 22050Hz 리샘플링 (파일 재로드 제거)
    s48 = max(0, int(highlight_offset * 48000))
    e48 = min(len(y_mono_48k), s48 + int(45.0 * 48000))
    y_hl_48k = y_mono_48k[s48:e48]
    if len(y_hl_48k) < 48000 * 2:
        y_hl_48k = y_mono_48k[:min(len(y_mono_48k), int(45.0 * 48000))]
    sr = 22050
    y = librosa.resample(y_hl_48k, orig_sr=48000, target_sr=sr)

    # CLAP용 핵심 30초 구간 추출 (45초 하이라이트 구간 앞쪽 30초 재사용으로 구간 편향 완화)
    y_clap_30s = y_hl_48k[:min(len(y_hl_48k), int(30.0 * 48000))]

    tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
    tempo = float(tempo[0]) if isinstance(tempo, np.ndarray) else float(tempo)

    rms = librosa.feature.rms(y=y)[0]
    mean_rms = float(np.mean(rms))
    loudness = float(np.clip(20 * np.log10(mean_rms + 1e-6) + 4.5, -30.0, -1.0))

    spectral_centroid = librosa.feature.spectral_centroid(y=y, sr=sr)[0]
    norm_centroid = np.mean(spectral_centroid) / 3800.0
    energy = float(np.clip((mean_rms * 5.2 * 0.6) + (norm_centroid * 0.4), 0.10, 0.98))

    y_harm, y_perc = librosa.effects.hpss(y)
    studio_metering = extract_studio_pro_metering(
        y_full,
        highlight_offset=highlight_offset,
        y_scan_11k=y_scan,
        y_harm_22k=y_harm,
        y_perc_22k=y_perc,
        sr_full=48000,
    )

    # 동적 구조 분석 결과가 있으면 전곡 4구간 타임라인 경계를 실제 Intro/Verse/Chorus/Outro로 업그레이드
    dyn_sections = (studio_metering.get("structure_analysis") or {}).get("sections") or []
    if total_duration >= 25.0 and len(dyn_sections) == 4:
        display_names = [
            "Intro (도입부)",
            "Verse (전개부)",
            "Chorus (메인 드롭)",
            "Outro (마무리)",
        ]
        upgraded_timeline = []
        for idx_s, sec_info in enumerate(dyn_sections):
            s_sec = round(float(sec_info.get("start_sec", 0.0)), 1)
            e_sec = round(float(sec_info.get("end_sec", total_duration)), 1)
            f_s = max(0, min(total_frames - 1, int(round((s_sec / max(total_duration, 1e-6)) * total_frames))))
            f_e = max(f_s + 1, min(total_frames, int(round((e_sec / max(total_duration, 1e-6)) * total_frames))))
            sec_rms = float(np.mean(frame_rms[f_s:f_e]))
            sec_db = round(float(np.clip(20 * np.log10(sec_rms + 1e-6) + 4.5, -30.0, -1.0)), 1)
            sec_energy = int(np.clip(sec_rms * 5.5 * 100, 18, 98))
            upgraded_timeline.append({
                "name": display_names[idx_s],
                "start_sec": s_sec,
                "end_sec": e_sec,
                "time_label": f"{fmt_sec(s_sec)} ~ {fmt_sec(e_sec)}",
                "energy": sec_energy,
                "loudness": sec_db,
            })
        timeline_sections = upgraded_timeline

    onset_env = librosa.onset.onset_strength(y=y_perc, sr=sr)
    pulse = librosa.beat.plp(onset_envelope=onset_env, sr=sr)
    beat_clarity = float(np.mean(pulse))
    perc_ratio = float(np.mean(np.abs(y_perc)) / (np.mean(np.abs(y)) + 1e-6))
    danceability = float(np.clip(0.40 + (beat_clarity * 0.35) + (perc_ratio * 0.40), 0.15, 0.96))

    norm_cent = float(np.clip(np.mean(spectral_centroid) / 4000.0, 0.0, 1.0))
    harm_ratio = float(np.mean(np.abs(y_harm)) / (np.mean(np.abs(y)) + 1e-6))
    acousticness = float(np.clip((1.0 - norm_cent) * harm_ratio * 0.9, 0.005, 0.95))

    zcr = float(np.mean(librosa.feature.zero_crossing_rate(y)[0]))
    speechiness = float(np.clip(zcr * 1.6, 0.02, 0.45))
    flatness = float(np.mean(librosa.feature.spectral_flatness(y=y)[0]))
    instrumentalness = float(np.clip(flatness * 2.0, 0.0, 0.85))

    chroma = librosa.feature.chroma_cqt(y=y_harm, sr=sr)
    chroma_vals = np.sum(chroma, axis=1)
    key = int(np.argmax(chroma_vals))
    major_profile = np.roll([1, 0, 1, 0, 1, 1, 0, 1, 0, 1, 0, 1], key)
    minor_profile = np.roll([1, 0, 1, 1, 0, 1, 0, 1, 1, 0, 1, 0], key)
    mode = 1 if np.dot(chroma_vals, major_profile) >= np.dot(chroma_vals, minor_profile) else 0

    bpm_factor = np.clip((tempo - 70) / 100.0, 0.0, 1.0)
    valence = float(np.clip((norm_cent * 0.40) + (bpm_factor * 0.35) + (mode * 0.25), 0.10, 0.95))
    liveness = float(np.clip(np.std(rms) * 2.8, 0.05, 0.60))

    # 5-Band Perceptual FFT 스펙트럼(FabFilter 4.5dB/oct 틸트 보정) + Crest Factor + 실제 스테레오 폭 계측
    stft_mag = np.abs(librosa.stft(y, n_fft=2048))
    raw_spec = np.mean(stft_mag ** 2, axis=1) + 1e-12
    freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)
    # 핑크노이즈(인간 청각 등청감) 틸트 보정으로 전 대역 에너지 비중을 공정하게 산출
    tilt_weights = np.power(np.maximum(freqs, 20.0) / 250.0, 0.72)
    mean_spec = raw_spec * tilt_weights

    def band_energy(f_lo: float, f_hi: float) -> float:
        mask = (freqs >= f_lo) & (freqs < f_hi)
        return float(np.sum(mean_spec[mask])) if np.any(mask) else 1e-12

    def peak_freq_in_band(f_lo: float, f_hi: float, fallback_hz: int) -> int:
        mask = (freqs >= f_lo) & (freqs <= f_hi)
        if not np.any(mask):
            return fallback_hz
        sub_freqs = freqs[mask]
        sub_spec = mean_spec[mask]
        return int(round(float(sub_freqs[int(np.argmax(sub_spec))])))

    e_sub = band_energy(20.0, 68.0)
    e_low = band_energy(68.0, 280.0)
    e_mid = band_energy(280.0, 1200.0)
    e_pres = band_energy(1200.0, 4800.0)
    e_air = band_energy(4800.0, 11000.0)
    e_total = e_sub + e_low + e_mid + e_pres + e_air + 1e-9

    peak_amp = float(np.percentile(np.abs(y), 99.9) + 1e-6)
    crest_factor_db = round(float(np.clip(20.0 * np.log10(peak_amp / (mean_rms + 1e-6)), 3.5, 22.0)), 1)

    # 실제 Mid/Side 스테레오 이미지 폭(Stereo Width %) 계측 (메모리 스테레오 파형 직접 슬라이싱)
    try:
        if y_full.ndim == 2 and y_full.shape[0] >= 2:
            st_end = min(y_full.shape[1], s48 + int(15.0 * 48000))
            y_st = y_full[:, s48:st_end]
            mid_sig = 0.5 * (y_st[0] + y_st[1])
            side_sig = 0.5 * (y_st[0] - y_st[1])
            mid_rms = float(np.sqrt(np.mean(mid_sig ** 2)) + 1e-6)
            side_rms = float(np.sqrt(np.mean(side_sig ** 2)))
            stereo_width_pct = int(round(float(np.clip((side_rms / mid_rms) * 100.0, 3.0, 95.0))))
        else:
            stereo_width_pct = 28
    except Exception:
        stereo_width_pct = 32

    spectral_profile = {
        "sub_pct": round((e_sub / e_total) * 100.0, 1),
        "low_mud_pct": round((e_low / e_total) * 100.0, 1),
        "mid_body_pct": round((e_mid / e_total) * 100.0, 1),
        "presence_pct": round((e_pres / e_total) * 100.0, 1),
        "air_pct": round((e_air / e_total) * 100.0, 1),
        "kick_fund_hz": peak_freq_in_band(48.0, 96.0, 62),
        "mud_peak_hz": peak_freq_in_band(165.0, 360.0, 235),
        "boxy_peak_hz": peak_freq_in_band(360.0, 720.0, 460),
        "harsh_peak_hz": peak_freq_in_band(2400.0, 4800.0, 3350),
        "sibilance_peak_hz": peak_freq_in_band(5500.0, 9200.0, 6800),
        "crest_factor_db": crest_factor_db,
        "stereo_width_pct": stereo_width_pct,
    }

    viral_hook_info = {
        "start_sec": viral_start,
        "end_sec": viral_end,
        "label": f"{fmt_sec(viral_start)} ~ {fmt_sec(viral_end)}",
        "viral_score": int(min(98, round((danceability * 0.55 + energy * 0.45) * 100 + 8)))
    }

    # [v3.0] 엔진 A 전용 RMS=0.18 볼륨 정규화 + 4kHz 이내 4-Band 스펙트럼 대역폭 채움률 기반 구조 피처 추출
    cur_rms_full = float(np.sqrt(np.mean(y_mono_48k ** 2)) + 1e-6)
    y_norm_48k = np.clip((y_mono_48k / cur_rms_full) * 0.18, -0.99, 0.99).astype(np.float32)
    y_hl_norm = y_norm_48k[s48:e48]
    if len(y_hl_norm) < 48000 * 2:
        y_hl_norm = y_norm_48k[:min(len(y_norm_48k), int(45.0 * 48000))]
    y_a = librosa.resample(y_hl_norm, orig_sr=48000, target_sr=sr)
    rms_a = librosa.feature.rms(y=y_a)[0]
    mean_rms_a = float(np.mean(rms_a) + 1e-6)
    liveness_cv = float(np.clip((np.std(rms_a) / mean_rms_a) * 0.25, 0.06, 0.45))

    stft_a = np.abs(librosa.stft(y_a, n_fft=2048)) ** 2
    freqs_a = librosa.fft_frequencies(sr=sr, n_fft=2048)

    def _subband_p(lo: float, hi: float) -> float:
        m = (freqs_a >= lo) & (freqs_a < hi)
        return float(np.sum(np.mean(stft_a[m, :], axis=1))) + 1e-12

    p_arr = np.array([
        _subband_p(40.0, 160.0), _subband_p(160.0, 500.0),
        _subband_p(500.0, 1500.0), _subband_p(1500.0, 4000.0),
    ], dtype=np.float64)
    p_prob = p_arr / np.sum(p_arr)
    band_entropy_4k = float(-np.sum(p_prob * np.log(p_prob + 1e-12)) / np.log(4.0))
    sub_fill = float(np.clip(p_prob[0] / 0.35, 0.0, 1.0))

    y_harm_a, y_perc_a = librosa.effects.hpss(y_a)
    onset_env_a = librosa.onset.onset_strength(y=y_perc_a, sr=sr)
    pulse_a = librosa.beat.plp(onset_envelope=onset_env_a, sr=sr)
    beat_clarity_a = float(np.mean(pulse_a))
    perc_ratio_a = float(np.mean(np.abs(y_perc_a)) / (np.mean(np.abs(y_a)) + 1e-6))
    onset_density_a = float(np.clip(np.mean(onset_env_a) / 2.4, 0.0, 1.0))

    energy_a = float(np.clip(0.18 + (band_entropy_4k * 0.36) + (sub_fill * 0.22) + (onset_density_a * 0.16), 0.22, 0.92))
    danceability_a = float(np.clip(0.36 + (beat_clarity_a * 0.32) + (sub_fill * 0.18) + (perc_ratio_a * 0.22), 0.22, 0.94))

    mask_4k = (freqs_a >= 40.0) & (freqs_a <= 4000.0)
    spec_4k = np.mean(stft_a[mask_4k, :], axis=1) + 1e-12
    centroid_4k = float(np.sum(freqs_a[mask_4k] * spec_4k) / np.sum(spec_4k))
    norm_cent_4k = float(np.clip((centroid_4k - 280.0) / 920.0, 0.0, 1.0))
    acousticness_a = float(np.clip((1.0 - norm_cent_4k) * (float(np.mean(np.abs(y_harm_a))) / (float(np.mean(np.abs(y_a))) + 1e-6)) * 0.65, 0.005, 0.92))
    speechiness_a = float(np.clip(float(np.mean(librosa.feature.zero_crossing_rate(y_a)[0])) * 1.1, 0.03, 0.35))
    instrumentalness_a = float(np.clip(float(np.mean(librosa.feature.spectral_flatness(y=y_a)[0])) * 1.6, 0.0, 0.85))
    tempo_a, _ = librosa.beat.beat_track(y=y_a, sr=sr)
    tempo_a = float(tempo_a[0]) if isinstance(tempo_a, np.ndarray) else float(tempo_a)
    valence_a = float(np.clip((norm_cent_4k * 0.40) + (np.clip((tempo_a - 70.0) / 100.0, 0.0, 1.0) * 0.35) + (mode * 0.25), 0.12, 0.94))

    n_f_scan = len(frame_rms)
    v_rms_rel = float(np.mean(frame_rms[int(n_f_scan * 0.15):max(int(n_f_scan * 0.15) + 1, int(n_f_scan * 0.42))]) + 1e-6)
    c_rms_rel = float(np.mean(frame_rms[int(n_f_scan * 0.42):max(int(n_f_scan * 0.42) + 1, int(n_f_scan * 0.78))]) + 1e-6)
    drop_jump_db = round(float(20.0 * np.log10(c_rms_rel / v_rms_rel)), 2)

    features_dict = {
        "duration_ms": duration_ms,
        "danceability": round(danceability, 3),
        "energy": round(energy, 3),
        "key": key,
        "key_name": f"{KEY_NAMES[key]} {'Major' if mode == 1 else 'Minor'}",
        "loudness": round(loudness, 2),
        "mode": mode,
        "speechiness": round(speechiness, 3),
        "acousticness": round(acousticness, 3),
        "instrumentalness": round(instrumentalness, 3),
        "liveness": round(liveness, 3),
        "valence": round(valence, 3),
        "tempo": round(tempo, 1),
        "spectral_profile": spectral_profile,
        "studio_metering": studio_metering,
        "section_dynamics": {
            "drop_jump_db": drop_jump_db,
            "verse_energy": timeline_sections[1]["energy"] if len(timeline_sections) >= 3 else 60,
            "chorus_energy": timeline_sections[2]["energy"] if len(timeline_sections) >= 3 else 75,
        },
        "engine_a_features": {
            "danceability": round(danceability_a, 4),
            "energy": round(energy_a, 4),
            "liveness": round(liveness_cv, 4),
            "acousticness": round(acousticness_a, 4),
            "speechiness": round(speechiness_a, 4),
            "instrumentalness": round(instrumentalness_a, 5),
            "valence": round(valence_a, 4),
            "tempo": round(tempo_a, 2),
        },
    }
    if cache_master_clip:
        features_dict["_master_preview_id"] = cache_preview_clip_from_full_48k(
            y_full, highlight_offset, total_duration, clip_seconds=30.0
        )

    return features_dict, timeline_sections, viral_hook_info, highlight_offset, y_clap_30s


def run_clap_and_genre_brain(file_path: str, highlight_offset: float, requested_genre: str, audio_feats: dict, y_48k=None) -> dict:
    """우뇌 CLAP 48kHz 정밀 청취(핵심 30초 + 음질 점수 + 6대 믹싱 결함 감지 + 하이브리드 장르 분류)"""
    if y_48k is None or len(y_48k) < 48000 * 2:
        y_48k, _ = librosa.load(file_path, sr=48000, offset=highlight_offset, duration=30.0)
        if len(y_48k) < 48000 * 2:
            y_48k, _ = librosa.load(file_path, sr=48000, duration=30.0)

    req_clean = (requested_genre or "auto").strip().lower()
    is_auto = req_clean == "auto"

    n_hit = len(HIT_PROMPTS)
    n_genre = len(GENRE_CANDIDATES)
    n_diag = len(MIX_DIAG_PROMPTS)
    non_music_prompt = "human phone call conversation, spoken voice memo or everyday talking without musical instruments"
    inst_prompt = "purely instrumental music track with no singing and no human voice"
    vocal_prompt = "human singing voice, vocal melody, or rap lyrics over music"
    all_texts = (
        list(HIT_PROMPTS)
        + [desc for _, desc in GENRE_CANDIDATES]
        + [desc for _, desc in MIX_DIAG_PROMPTS]
        + [non_music_prompt, inst_prompt, vocal_prompt]
    )
    inputs = CLAP_PROCESSOR(
        text=all_texts,
        audio=y_48k,
        sampling_rate=48000,
        return_tensors="pt",
        padding=True
    ).to(DEVICE)

    with torch.no_grad():
        outputs = CLAP_MODEL(**inputs)
        raw_logits = outputs.logits_per_audio[0]
        scaled_logits = raw_logits / 5.0

        hit_probs = torch.softmax(raw_logits[:n_hit] / 7.5, dim=-1).cpu().numpy()
        raw_dl_pct = float(hit_probs[0]) * 100.0

        # 비음악(통화 녹음·일상 대화) 감지 게이트 판별
        spec_p = audio_feats.get("spectral_profile", {})
        low_sum_phys = float(spec_p.get("sub_pct", 15.0) + spec_p.get("low_mud_pct", 25.0))
        dance_val = float(audio_feats.get("danceability", 0.5))
        speech_val = float(audio_feats.get("speechiness", 0.0))
        inst_val = float(audio_feats.get("instrumentalness", 0.0))
        acoust_val = float(audio_feats.get("acousticness", 0.0))

        extra_idx = n_hit + n_genre + n_diag
        non_music_logit = float(raw_logits[extra_idx])
        inst_logit = float(raw_logits[extra_idx + 1])
        vocal_logit = float(raw_logits[extra_idx + 2])
        inst_margin = inst_logit - vocal_logit
        max_music_logit = float(torch.max(raw_logits[:n_hit + n_genre]))
        clap_non_music_wins = (non_music_logit - max_music_logit) >= 0.5

        is_protected_music = (
            low_sum_phys >= 22.0
            or dance_val >= 0.55
            or (acoust_val >= 0.35 and speech_val < 0.28)
        )
        cond_clap = clap_non_music_wins and (low_sum_phys < 18.0 or dance_val < 0.48)
        cond_phys = (
            speech_val >= 0.36
            and inst_val < 0.02
            and low_sum_phys < 15.0
            and dance_val < 0.45
        )
        is_non_music = (not is_protected_music) and (cond_clap or cond_phys)
        is_instrumental = bool(
            (not is_non_music)
            and ((inst_margin >= -0.55 and speech_val < 0.18) or inst_margin >= 0.35)
        )

        # 48kHz 믹싱 결함 진단 로짓 + 5-Band 물리 스펙트럼 하이브리드 결합 (단일 문구 쏠림 방지)
        diag_logits = (raw_logits[n_hit + n_genre : n_hit + n_genre + n_diag] / 6.0).cpu().numpy()
        # CLAP 텍스트 인코더의 기본 문장 편향(Prior bias) 보정 및 실제 스펙트럼 가중치 결합
        phys_adj = {
            "clean_master": 0.35 if (spec_p.get("crest_factor_db", 10.0) <= 11.6 and audio_feats["loudness"] >= -9.5) else -0.20,
            "mud_low": (spec_p.get("sub_pct", 15.0) + spec_p.get("low_mud_pct", 25.0) - 38.0) * 0.045,
            "vocal_buried": (22.0 - spec_p.get("presence_pct", 22.0)) * 0.055 + (spec_p.get("mid_body_pct", 28.0) - 28.0) * 0.03,
            "harsh_high": (spec_p.get("presence_pct", 20.0) + spec_p.get("air_pct", 10.0) - 34.0) * 0.05,
            "narrow_dry": (28.0 - spec_p.get("stereo_width_pct", 32.0)) * 0.045 - 0.35,
            "weak_transient": (0.68 - audio_feats["danceability"]) * 2.2 + (spec_p.get("crest_factor_db", 10.0) - 11.5) * 0.08,
            "over_compressed": (8.5 - spec_p.get("crest_factor_db", 10.0)) * 0.25 + (-5.5 - audio_feats["loudness"]) * -0.08,
        }
        adj_logits = np.array([
            float(diag_logits[i]) + phys_adj.get(MIX_DIAG_PROMPTS[i][0], 0.0)
            for i in range(len(MIX_DIAG_PROMPTS))
        ])
        exp_d = np.exp(adj_logits - np.max(adj_logits))
        diag_probs = exp_d / np.sum(exp_d)
        diag_map = {
            MIX_DIAG_PROMPTS[i][0]: round(float(diag_probs[i]) * 100.0, 1)
            for i in range(len(MIX_DIAG_PROMPTS))
        }
        defect_items = [(k, v) for k, v in diag_map.items() if k != "clean_master"]
        defect_items.sort(key=lambda x: x[1], reverse=True)
        top_defect_key, top_defect_pct = defect_items[0]
        second_defect_key, second_defect_pct = defect_items[1]

        is_yt_normalized_master = (
            spec_p.get("crest_factor_db", 12.5) <= 12.0
            and audio_feats["danceability"] >= 0.60
            and audio_feats["loudness"] >= -13.0
        )
        eff_loud = max(audio_feats["loudness"], -6.4) if is_yt_normalized_master else audio_feats["loudness"]
        eff_energy = max(audio_feats["energy"], 0.74) if is_yt_normalized_master else audio_feats["energy"]
        loud_norm = float(np.clip((eff_loud + 16.5) / 10.5, 0.0, 1.0))
        energy_norm = float(np.clip(eff_energy, 0.1, 0.95))
        spec_completeness = (loud_norm * 0.58 + energy_norm * 0.42) * 100.0

        clean_bonus = (diag_map.get("clean_master", 14.0) - top_defect_pct) * 0.22
        blended_dl = (raw_dl_pct * 0.55) + (spec_completeness * 0.45) + clean_bonus
        dl_hit_score = round(float(np.clip(18.0 + blended_dl * 0.68, 34.0, 86.5)), 1)

        if is_auto:
            genre_logits = scaled_logits[n_hit:n_hit + n_genre].cpu().numpy()
            low_sum_phys = float(spec_p.get("sub_pct", 15.0) + spec_p.get("low_mud_pct", 25.0))
            scores = []
            for idx, (g_key, _) in enumerate(GENRE_CANDIDATES):
                bonus = 0.0
                if g_key == "hip-hop" and (audio_feats["speechiness"] >= 0.11 or (75 <= audio_feats["tempo"] <= 108 and (audio_feats["danceability"] >= 0.64 or low_sum_phys >= 42.0))):
                    bonus += 0.55
                elif g_key == "r-n-b" and 70 <= audio_feats["tempo"] <= 105 and audio_feats["energy"] < 0.78:
                    bonus += 0.45
                elif g_key == "acoustic" and (audio_feats["acousticness"] >= 0.42 or (low_sum_phys < 22.0 and audio_feats["danceability"] < 0.62)):
                    bonus += 0.60
                elif g_key == "edm" and audio_feats["energy"] >= 0.80 and audio_feats["tempo"] >= 118:
                    bonus += 0.75 if (is_instrumental and audio_feats["acousticness"] < 0.38) else 0.45
                scores.append(float(genre_logits[idx]) + bonus)

            exp_s = np.exp(np.array(scores) - np.max(scores))
            g_probs = exp_s / np.sum(exp_s)
            best_idx = int(np.argmax(g_probs))
            final_genre = GENRE_CANDIDATES[best_idx][0]
            genre_confidence = int(np.clip(round(float(g_probs[best_idx]) * 100 + 38), 68, 95))
        else:
            final_genre = req_clean
            genre_confidence = 100

    defect_kr_labels = {
        "mud_low": f"중저역({audio_feats['spectral_profile']['mud_peak_hz']}Hz 부근) 부밍/뭉침 경향",
        "vocal_buried": (
            "중고역(1.2~4.2kHz) 리드 멜로디 존재감 및 탑라인 포켓 여유도 약화"
            if is_instrumental
            else "반주 악기 대비 메인 보컬의 전면 존재감 약화"
        ),
        "harsh_high": f"중고역({audio_feats['spectral_profile']['harsh_peak_hz']}Hz 대역) 피크성 쏘는 질감",
        "narrow_dry": "스테레오 공간감 및 잔향(Ambience) 깊이감 부족",
        "weak_transient": f"드럼 킥({audio_feats['spectral_profile']['kick_fund_hz']}Hz) 및 퍼커션 어택 타격감 약화",
        "over_compressed": f"리미터 과압축(Crest Factor {audio_feats['spectral_profile']['crest_factor_db']}dB)으로 인한 다이내믹 손실",
    }
    top_defect_desc = defect_kr_labels.get(top_defect_key, "일부 대역 마스킹")

    if dl_hit_score >= 74.0:
        dl_comment = f"정밀 파형 청취 결과 상업 차트급 해상도를 갖추었으나, 미세한 '{top_defect_desc}'만 다듬으면 완벽합니다."
    elif dl_hit_score >= 56.0:
        dl_comment = f"전반적인 음향 뼈대는 안정적이나, CLAP 청취에서 '{top_defect_desc}'이(가) 감지되어 정밀 EQ/다이나믹 보정이 권장됩니다."
    else:
        dl_comment = f"데모/가믹스 단계의 거친 질감과 '{top_defect_desc}'이(가) 뚜렷하게 감지되어 믹싱·마스터링 재정비가 필요합니다."

    return {
        "dl_score": dl_hit_score,
        "dl_comment": dl_comment,
        "final_genre": final_genre,
        "genre_confidence": genre_confidence,
        "is_auto_detected": is_auto,
        "is_non_music": bool(is_non_music),
        "is_instrumental": bool(is_instrumental),
        "inst_vocal_margin": round(inst_margin, 2),
        "clap_diag": {
            "top_defect": top_defect_key,
            "top_defect_pct": top_defect_pct,
            "second_defect": second_defect_key,
            "second_defect_pct": second_defect_pct,
            "clean_master_pct": diag_map.get("clean_master", 0.0),
            "all_probs": diag_map,
        },
    }


def compute_percentile_score(raw_pred: float, percentiles: list) -> float:
    if not percentiles or len(percentiles) < 2:
        return round(float(np.clip(raw_pred, 5.0, 98.0)), 1)
    arr = np.array(percentiles, dtype=float)
    pct = float(np.mean(arr <= raw_pred) * 100.0)
    return round(float(np.clip(pct, 5.0, 98.0)), 1)


def find_similar_tracks(features: dict, genre: str):
    if HIT_SONGS_DF is not None and len(HIT_SONGS_DF) > 0:
        genre_df = HIT_SONGS_DF[HIT_SONGS_DF["track_genre"].astype(str).str.lower() == str(genre).lower()]
        df = (genre_df if len(genre_df) >= 15 else HIT_SONGS_DF).reset_index(drop=True)

        d_diff = df["danceability"] - features["danceability"]
        e_diff = df["energy"] - features["energy"]
        v_diff = df["valence"] - features["valence"]
        a_diff = df["acousticness"] - features["acousticness"]
        t_diff = (df["tempo"] - features["tempo"]) / 160.0
        l_diff = (df["loudness"] - features["loudness"]) / 25.0

        dist = np.sqrt(d_diff**2 + e_diff**2 + v_diff**2 + a_diff**2 + t_diff**2 + l_diff**2)
        dist_arr = np.asarray(dist, dtype=float)
        top_indices = np.argsort(dist_arr)[:5]

        results = []
        for rank, idx in enumerate(top_indices):
            idx = int(idx)
            row = df.iloc[idx]
            d_val = float(dist_arr[idx])
            raw_score = (1.0 - (d_val * 0.55)) * 100
            sim = max(72.0, min(89.5 - (rank * 1.1), round(raw_score, 1)))

            artist_clean = str(row["artists"]).replace(";", ", ")
            bpm_val = int(round(float(row["tempo"])))
            loud_val = round(float(row["loudness"]), 1)
            energy_val = int(round(float(row["energy"]) * 100))
            groove_val = int(round(float(row["danceability"]) * 100))

            results.append({
                "title": str(row["track_name"]),
                "artist": artist_clean,
                "genre": str(row["track_genre"]).upper(),
                "similarity": sim,
                "bpm": bpm_val,
                "popularity": int(row["popularity"]),
                "raw_loudness": loud_val,
                "raw_energy": energy_val,
                "raw_danceability": groove_val,
                "raw_valence": int(round(float(row["valence"]) * 100)),
                "raw_acousticness": int(round(float(row["acousticness"]) * 100)),
                "ref_specs": f"{bpm_val} BPM · 음압 {loud_val}dB · 에너지 {energy_val}% · 그루브 {groove_val}%"
            })
        return results

    scored = []
    for rank, ref in enumerate(FALLBACK_TRACKS):
        sim = round(88.5 - (rank * 1.8), 1)
        scored.append({
            "title": ref["title"],
            "artist": ref["artist"],
            "genre": ref["genre"].upper(),
            "similarity": sim,
            "bpm": ref["tempo"],
            "popularity": ref["popularity"],
            "raw_loudness": ref["loudness"],
            "raw_energy": int(ref["energy"] * 100),
            "raw_danceability": int(ref["danceability"] * 100),
            "raw_valence": int(ref["valence"] * 100),
            "raw_acousticness": int(ref["acousticness"] * 100),
            "ref_specs": f"{ref['tempo']} BPM · 음압 {ref['loudness']}dB · 에너지 {int(ref['energy']*100)}% · 그루브 {int(ref['danceability']*100)}%"
        })
    return scored[:5]


def recommend_vocal_match(features: dict, genre: str, is_instrumental: bool = False):
    energy = features["energy"]
    valence = features["valence"]
    dance = features["danceability"]
    inst_prefix = "[보컬 미검출 · 인스트루멘탈] 추후 보컬/피처링을 얹는다면 " if is_instrumental else ""

    if genre in ["hip-hop", "r-n-b"] or features["speechiness"] >= 0.12 or (energy >= 0.60 and valence < 0.50):
        return {
            "tone": "그루비한 싱잉랩(Singing-Rap) & 로우·미드 펀치 보컬",
            "artists": "Lil Wayne, Drake, 박재범(Jay Park), DEAN, The Weeknd 스타일",
            "reason": f"{inst_prefix}중저음역대 비트 밀도와 리듬 어택이 뚜렷해, 박자를 뒤로 밀어 타는(Lay-back) 랩/보컬이나 오토튠 싱잉랩 피처링이 가장 잘 어울립니다."
        }
    elif genre in ["k-pop", "pop", "dance"] and dance >= 0.65:
        return {
            "tone": "트렌디한 에어리(Airy) 팔세토 & 리드미컬 팝 보컬",
            "artists": "NewJeans(하니), 정국(Jung Kook), Sabrina Carpenter 스타일",
            "reason": f"{inst_prefix}높은 그루브({int(dance*100)}%)와 밝은 배음 구조를 살려줄 가볍고 엣지있는 보컬 톤이 숏폼 챌린지 타율을 극대화합니다."
        }
    elif features["acousticness"] >= 0.45 or energy < 0.55:
        return {
            "tone": "담백한 중저음 브레스(Breath) & 감성 인디 보컬",
            "artists": "아이유(IU), 백예린, 10CM, Bruno Major 스타일",
            "reason": f"{inst_prefix}악기 편성이 미니멀하여 보컬의 숨소리와 공간감(Reverb)이 곡의 몰입도를 주도하는 트랙입니다."
        }
    else:
        return {
            "tone": "파워풀한 하이노트 & 청량한 록/팝 보컬",
            "artists": "DAY6(원필/성진), 태연(TAEYEON), Dua Lipa 스타일",
            "reason": f"{inst_prefix}후렴구 에너지({int(energy*100)}%)의 폭발력을 뚫고 나올 수 있는 단단한 진성(Belting) 보컬이 타이틀곡 경쟁력을 높여줍니다."
        }


@app.get("/")
@app.head("/", include_in_schema=False)
def health_check():
    return {"status": "ok", "service": "KKIRI AI Sound Producer Dual-Brain v4.3 (Dynamic Sound Doctor)"}


@app.get("/api/chart-trends")
def get_chart_trends():
    ensure_monthly_chart_fresh()
    monthly_db = get_monthly_chart_db()
    return {
        "status": "success",
        "updated_at": monthly_db.get("updated_at", "최신 차트 기준"),
        "chart_dna_targets": monthly_db.get("chart_dna_targets", DEFAULT_CHART_DNA),
        "charts": monthly_db.get("charts", {}),
    }


def compute_studio_engine_b(
    audio_feats: dict[str, Any],
    studio_metering: dict[str, Any] | None,
    detected_genre: str,
    clap_raw_score: float,
) -> tuple[float, dict[str, Any]]:
    """
    Studio-Anchored Engine B v2:
    Positive Mastering Quality Core (LUFS/Grace, TruePeak+Dynamics, M/S Phase, Pocket+Air)
    combined with CLAP (0.78 / 0.22) minus Studio Hygiene Defect Penalties.
    Falls back cleanly to legacy 5-band physics if studio_metering is unavailable.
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

    genre_lower = detected_genre.lower()
    lufs_target_map = {
        "edm": -6.5,
        "k-pop": -7.5,
        "rock": -7.5,
        "pop": -8.0,
        "hip-hop": -8.0,
        "r-n-b": -9.0,
        "indie": -9.2,
        "acoustic": -8.8,
        "jazz": -11.5,
    }
    target = lufs_target_map.get(genre_lower, -8.5)

    ls = studio_metering["loudness_standard"]
    tp_info = studio_metering["true_peak"]
    sp = studio_metering["stereo_phase"]
    mx = studio_metering["mix_separation_proxy"]

    lufs = float(ls["integrated_lufs"])
    lra = float(ls["lra_lu"])
    tp = float(tp_info["true_peak_dbtp"])

    corr = float(sp["phase_correlation"])
    min_corr = float(sp["min_phase_corr_1s"])
    low_side = float(sp["low_120hz_side_pct"])
    low_corr = float(sp["low_120hz_phase_corr"])
    is_mono = bool(sp["is_mono_source"])

    v_mud = float(mx["vocal_to_mud_db"])
    c_foc = mx["center_vocal_focus_db"]
    perc_harm = float(mx.get("perc_to_harm_db", 0.0))
    punch_db = float(mx.get("transient_punch_db", 12.0))

    # Detect Clean Normalized Commercial Master (e.g., streaming-normalized polished hit)
    is_clean_normalized_master = (
        (-14.8 <= lufs < target - 1.0)
        and (-2.8 <= tp <= -0.8)
        and (not is_mono and 0.35 <= corr <= 0.90 and low_side <= 16.0)
        and (air >= 7.5 and v_mud >= -1.5)
        and (c_foc is not None and 1.5 <= c_foc <= 13.5)
        and (clap_raw_score >= 75.0)
    )

    # 1) Genre-Calibrated ITU-R Integrated LUFS (weight 0.28)
    if lufs < target - 1.0:
        deficit = (target - 1.0) - lufs
        lufs_score = max(18.0, 100.0 - deficit * 9.5)
        if is_clean_normalized_master:
            lufs_score = max(lufs_score, 85.0)
    elif lufs > target + 2.5:
        excess = lufs - (target + 2.5)
        lufs_score = max(62.0, 100.0 - excess * 8.0 - (6.0 if lra < 2.2 else 0.0))
    else:
        lufs_score = 100.0

    # 2) 4x True Peak & Dynamic Range Health (weight 0.14)
    if -2.6 <= tp <= -0.1:
        tp_s = 100.0 if (lufs >= target - 3.5 or is_clean_normalized_master) else 72.0
    elif tp < -2.6:
        tp_s = max(48.0, 88.0 - (-2.6 - tp) * 11.0)
    elif tp <= 1.2:
        tp_s = 88.0 if lufs >= -9.6 else 72.0
    elif tp <= 2.8:
        tp_s = 82.0 if lufs >= -9.0 else 60.0
    else:
        tp_s = 72.0 if lufs >= -9.0 else 52.0

    if 2.8 <= lra <= 8.5:
        lra_s = 100.0
    elif lra < 2.8:
        lra_s = max(55.0, 100.0 - (2.8 - lra) * 18.0)
    else:
        lra_s = max(55.0, 100.0 - (lra - 8.5) * 6.5)

    if 6.0 <= crest <= 11.5:
        crest_s = 100.0
    elif crest < 6.0:
        crest_s = max(55.0, 100.0 - (6.0 - crest) * 14.0)
    else:
        crest_s = max(42.0, 100.0 - (crest - 11.5) * 8.0)

    tp_dyn_score = tp_s * 0.50 + lra_s * 0.25 + crest_s * 0.25

    # 3) M/S Stereo Phase & Sub-120Hz Mono Compatibility (weight 0.20)
    if corr < 0.0 or min_corr < -0.25:
        phase_score = 10.0
    elif is_mono or corr > 0.985:
        phase_score = 26.0
    elif corr > 0.955:
        base_p = max(46.0, 88.0 - (corr - 0.955) * 1100.0)
        if low_side > 18.0 or low_corr < 0.65:
            base_p = min(base_p, 56.0)
        phase_score = base_p
    elif low_side > 22.0 or low_corr < 0.55:
        phase_score = 50.0
    elif low_side > 18.0 or low_corr < 0.65:
        phase_score = 65.0
    else:
        base_p = 97.0 if corr <= 0.92 else max(80.0, 97.0 - (corr - 0.92) * 350.0)
        phase_score = base_p - min(12.0, max(0.0, low_side - 10.0) * 1.4)

    # 4) Spectral Air, Low-Mid Clarity & Center-Vocal Pocket (weight 0.38)
    mud_s = 100.0 if v_mud >= -1.0 else max(20.0, 100.0 - (-1.0 - v_mud) * 10.0)
    if c_foc is None:
        focus_s = 32.0
    elif c_foc < 1.5:
        focus_s = max(35.0, 62.0 - (1.5 - c_foc) * 12.0)
    elif c_foc > 14.0:
        focus_s = max(38.0, 90.0 - (c_foc - 14.0) * 3.5)
    else:
        focus_s = 98.0

    air_s = float(np.clip((air - 1.0) / 9.5, 0.05, 1.0)) * 100.0
    low_bal_s = 100.0 if 14.0 <= low_sum <= 40.0 else max(25.0, 100.0 - abs(low_sum - 27.0) * 2.5)
    pocket_spec_score = mud_s * 0.35 + focus_s * 0.25 + air_s * 0.30 + low_bal_s * 0.10

    studio_phys = (
        lufs_score * 0.28
        + tp_dyn_score * 0.14
        + phase_score * 0.20
        + pocket_spec_score * 0.38
    )

    # 5) Studio Hygiene Defect Penalties
    penalties = 0.0
    if corr < 0.0 or min_corr < -0.25:
        penalties += 18.0
    if is_mono or corr > 0.985:
        penalties += 12.0
    elif corr > 0.965 and (c_foc is None or c_foc > 13.5):
        penalties += 10.0

    # Unmastered peak spikes at sub-commercial loudness
    if lufs < -9.5 and tp > 1.2:
        penalties += min(10.0, (tp - 1.2) * 5.0 + (-9.5 - lufs) * 2.0)

    # Excess headroom / attenuated unmastered ceiling
    if tp < -2.8:
        penalties += min(9.0, (-2.8 - tp) * 4.0)

    # Under-loudness / unmastered quiet floor (unless clean normalized hit)
    if lufs < -12.0 and not is_clean_normalized_master:
        penalties += min(14.0, (-12.0 - lufs) * 3.2)

    # Unmastered low-loudness + high-crest bounce (e.g., unmastered AI/demo mix in pop/hip-hop/k-pop)
    if (
        genre_lower not in {"acoustic", "jazz"}
        and not is_clean_normalized_master
        and lufs < -11.0
        and crest >= 11.2
    ):
        penalties += min(6.5, (-11.0 - lufs) * 2.5 + max(0.0, crest - 11.0) * 1.5)

    # High-frequency deficiency (phone mic / 6kHz LPF / muffled bounce)
    if air < 5.5:
        penalties += min(16.0, (5.5 - air) * 3.5)

    # Combined low-mid mud + dull top-end (muddy bedroom / raw bounce)
    if v_mud < -4.0 and air < 5.0:
        penalties += 4.5

    # Unpolished bedroom/raw acoustic recording (only when real recording defects exist)
    if genre_lower == "acoustic" and not is_clean_normalized_master:
        has_raw_recording_defect = (
            (v_mud < -3.5)
            or (c_foc is None or c_foc > 11.0)
            or (air < 5.5)
        )
        if has_raw_recording_defect and (crest > 11.0 or lufs < -10.0):
            penalties += 10.0

    raw_engine_b = studio_phys * 0.78 + clap_raw_score * 0.22 - penalties
    if corr < 0.0 or min_corr < -0.25:
        raw_engine_b = min(raw_engine_b, 55.0)

    engine_b_v5 = round(float(np.clip(raw_engine_b, 20.0, 95.0)), 1)
    breakdown = {
        "lufs_score": round(lufs_score, 1),
        "tp_dyn_score": round(tp_dyn_score, 1),
        "phase_score": round(phase_score, 1),
        "pocket_spec_score": round(pocket_spec_score, 1),
        "studio_phys": round(studio_phys, 1),
        "clap_raw": round(clap_raw_score, 1),
        "penalties": round(penalties, 1),
        "clean_norm_grace": is_clean_normalized_master,
        "air_pct": round(air, 2),
        "crest_db": round(crest, 2),
        "lra_lu": round(lra, 2),
        "vocal_to_mud_db": round(v_mud, 2),
        "center_vocal_focus_db": c_foc,
        "low_120hz_side_pct": round(low_side, 1),
        "low_120hz_phase_corr": round(low_corr, 3),
        "perc_to_harm_db": round(perc_harm, 2),
        "transient_punch_db": round(punch_db, 1),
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


@app.post("/api/predict")
async def predict_hit(
    request: Request,
    file: UploadFile = File(...),
    genre: str = Form("auto"),
    explicit: int = Form(0),
    authorization: str | None = Header(default=None),
    x_kkiri_device: str | None = Header(default=None),
):
    client_ip = get_client_ip(request)
    check_predict_quota(client_ip)
    ensure_monthly_chart_fresh()

    bearer = extract_bearer_token(authorization)
    delegated_hub = is_delegated_hub_request(request)
    user_info = None
    user_is_admin = False
    if bearer:
        user_info = verify_supabase_user_token(bearer)
        user_is_admin = is_admin_email(user_info.get("email"))
        if not delegated_hub:
            try:
                HUB_ECONOMY.verify_can_use(user_info["user_id"], "single_analysis", is_admin=user_is_admin)
            except EconomyError as exc:
                raise exc.to_http() from exc

    temp_path = None
    try:
        temp_path = await save_checked_audio_upload(
            file,
            empty_detail="빈 파일은 분석할 수 없습니다.",
            unsupported_detail="지원하지 않는 파일 형식입니다. (.mp3, .wav, .m4a, .flac, .ogg, .aac만 가능)",
        )

        # 1~2. 오리지널 Librosa 피처 추출 + 우뇌(LAION-CLAP) 청각 분석 (동시성 슬롯으로 서버 과부하 방지)
        def _run_heavy_audio_analysis():
            feats, tl, hook, hl, y30 = extract_full_audio_features(temp_path, cache_master_clip=True)
            clap = run_clap_and_genre_brain(temp_path, hl, genre, feats, y_48k=y30)
            return feats, tl, hook, hl, clap

        async with audio_concurrency_slot("fast"):
            audio_feats, timeline_sections, viral_hook, highlight_offset, clap_info = await asyncio.to_thread(
                _run_heavy_audio_analysis
            )
        master_preview_id = audio_feats.pop("_master_preview_id", None)
        if clap_info.get("is_non_music"):
            return {
                "status": "non_music",
                "title": "끼리가 48kHz로 귀 기울여 들어봤지만 멜로디나 악기 비트가 잡히지 않았어요!",
                "message": "통화 녹음이나 음성 메모, 혹은 반주가 너무 작은 파일일 수 있어요. 악기 반주나 멜로디가 담긴 음악 파일(.mp3 / .wav)을 다시 올려주시면 제대로 분석해 드릴게요!",
            }
        detected_genre = clap_info["final_genre"]
        is_instrumental = bool(clap_info.get("is_instrumental", False))

        # 3. [v3.0 엔진 A] 볼륨 불변 구조 & 트렌드 포텐셜 점수 산출 (RMS=0.18 정규화 피처 + 장르 표준 음압 치환)
        ea = audio_feats.get("engine_a_features", {})
        spec_prof = audio_feats.get("spectral_profile", {})
        crest_val = float(spec_prof.get("crest_factor_db", 9.5))

        genre_std_loud_map = {
            "k-pop": -6.3, "pop": -6.8, "hip-hop": -6.8, "r-n-b": -8.0,
            "indie": -8.8, "edm": -5.8, "rock": -6.5, "acoustic": -11.0, "jazz": -12.0,
        }
        genre_key_lower = detected_genre.lower()
        std_loud = genre_std_loud_map.get(genre_key_lower, -6.5)

        a_energy = float(ea.get("energy", audio_feats["energy"]))
        a_dance = float(ea.get("danceability", audio_feats["danceability"]))
        a_live = float(ea.get("liveness", audio_feats["liveness"]))
        a_acoust = float(ea.get("acousticness", audio_feats["acousticness"]))
        a_speech = float(ea.get("speechiness", audio_feats["speechiness"]))
        a_inst = float(ea.get("instrumentalness", audio_feats["instrumentalness"]))
        a_val = float(ea.get("valence", audio_feats["valence"]))
        a_tempo = float(ea.get("tempo", audio_feats["tempo"]))

        cal_loud = float(np.clip(std_loud + 1.4, -18.0, -4.8))
        cal_energy = float(np.clip(a_energy * 0.96, 0.20, 0.88))
        cal_dance = float(np.clip(a_dance + 0.05, 0.25, 0.86))
        cal_inst = 0.0001 if a_inst < 0.20 else a_inst * 0.55
        cal_live = float(np.clip(0.08 + (a_live * 0.12), 0.06, 0.16))
        cal_speech = float(np.clip(a_speech * 0.38, 0.035, 0.18))
        cal_acoust = float(np.clip(a_acoust * 0.25, 0.005, 0.82))
        cal_tempo = a_tempo * 0.68 if a_tempo >= 152.0 else a_tempo

        row: dict[str, Any] = {col: 0.0 for col in MODEL_COLUMNS}
        base_map = {
            "duration_ms": 205000,
            "explicit": int(explicit),
            "danceability": cal_dance,
            "energy": cal_energy,
            "key": audio_feats["key"],
            "loudness": cal_loud,
            "mode": audio_feats["mode"],
            "speechiness": cal_speech,
            "acousticness": cal_acoust,
            "instrumentalness": cal_inst,
            "liveness": cal_live,
            "valence": a_val,
            "tempo": cal_tempo,
            "track_genre": str(detected_genre),
            "party_index": cal_dance * cal_energy,
            "emotional_depth": cal_acoust * (1.0 - a_val),
            "bright_energy": a_val * cal_energy,
            "sound_density": cal_loud / (cal_tempo + 1.0),
            "vocal_presence": (1.0 - cal_inst) * cal_speech,
        }
        for k, v in base_map.items():
            if k in row:
                row[k] = v

        input_df = pd.DataFrame([row])[MODEL_COLUMNS]

        struct_fit = float(np.clip((a_dance * 0.50 + a_energy * 0.50 - 0.38) / 0.44, 0.0, 1.0))
        struct_adj = (struct_fit - 0.52) * 7.5
        raw_ml_pred = float(MODEL.predict(input_df)[0]) + struct_adj

        # 4. 엔진 A 백분위 캘리브레이션 (73,975곡 정예 벤치마크 기준)
        global_pcts = DUAL_BENCHMARKS.get("global_percentiles", [20, 35, 50, 65, 80])
        genre_pcts_map = DUAL_BENCHMARKS.get("genre_percentiles", {})
        genre_pcts = genre_pcts_map.get(genre_key_lower, global_pcts)

        raw_genre_pct = compute_percentile_score(raw_ml_pred, genre_pcts)
        engine_a_score = round(float(np.clip(26.0 + raw_genre_pct * 0.62 + (struct_fit * 8.0), 34.0, 90.0)), 1)

        pop_df = input_df.copy()
        if "track_genre" in pop_df.columns:
            pop_df["track_genre"] = "pop"
        raw_pop_pred = float(MODEL.predict(pop_df)[0]) + struct_adj
        pop_pcts = genre_pcts_map.get("pop", global_pcts)
        raw_pop_pct = (
            compute_percentile_score(raw_pop_pred, pop_pcts) * 0.65
            + compute_percentile_score(raw_pop_pred, global_pcts) * 0.35
        )
        raw_global_score = 26.0 + raw_pop_pct * 0.62 + (struct_fit * 8.0)

        major_genres = {"k-pop", "pop", "hip-hop", "edm", "r-n-b", "rock"}
        if genre_key_lower in major_genres:
            anchored_global = np.clip(raw_global_score, engine_a_score - 6.0, engine_a_score + 10.0)
        else:
            anchored_global = np.clip(raw_global_score, engine_a_score - 12.0, engine_a_score + 3.0)
        engine_a_global = round(float(np.clip(anchored_global, 5.0, 92.0)), 1)

        # 5. [v5.0 엔진 B v2] 스튜디오 Pro DSP 미터링(78%) + CLAP 48kHz(22%) - 위생 결함 감점
        raw_loud = float(audio_feats["loudness"])
        clap_raw_score = float(clap_info["dl_score"])
        engine_b_score, engine_b_breakdown = compute_studio_engine_b(
            audio_feats,
            audio_feats.get("studio_metering"),
            detected_genre,
            clap_raw_score,
        )

        # 6. 월간 최신 차트 기준점 대비 트렌드 정렬 보정 & 비율 분리(단일곡 55:45 / 타이틀 선정 75:25) + 원석 게이트
        monthly_db = get_monthly_chart_db()
        targets_map = monthly_db.get("chart_dna_targets", DEFAULT_CHART_DNA)
        chart_target = targets_map.get(genre_key_lower, DEFAULT_CHART_DNA["pop"])

        loud_diff = abs(raw_loud - chart_target["loudness"])
        energy_diff = abs(a_energy - chart_target["energy"])
        dance_diff = abs(a_dance - chart_target["danceability"])
        align_ratio = max(0.0, 1.0 - (loud_diff / 11.0 + energy_diff + dance_diff) / 2.1)
        trend_bonus = float(np.clip(round((align_ratio - 0.55) * 5.0, 1), -2.5, 2.0))

        dl_comment = clap_info["dl_comment"]
        if engine_a_score < 55.0 and engine_b_score >= 65.0:
            dl_comment = f"사운드 해상도({engine_b_score:.1f}점)는 양호하나, 리듬 그루브와 후렴구 편곡 구조 보강이 필요합니다."
        elif engine_a_score >= 75.0 and engine_b_score < 70.0:
            dl_comment = f"작곡·편곡 구조({engine_a_score:.1f}점)는 상업 히트급이나 마스터링 음압·고역 믹싱 보강이 시급합니다."

        # 단일곡 정밀 분석: 작곡·구조 55% + 사운드 45%
        final_genre_score, final_global_score = _combine_dual_scores_with_gate(
            engine_a_score, engine_a_global, engine_b_score, trend_bonus, 0.55, 0.45
        )
        # 타이틀곡 선정(A&R 다중 비교): 상업성·편곡 우선 75% + 사운드 25%
        title_genre_score, title_global_score = _combine_dual_scores_with_gate(
            engine_a_score, engine_a_global, engine_b_score, trend_bonus, 0.75, 0.25
        )

        if engine_a_score >= 74.0 and engine_b_score >= 70.0:
            xray_verdict = "🔥 차트인 마스터피스"
            xray_desc = "작곡 구조와 사운드 프로덕션 모두 상업 차트 상위권 경쟁력을 갖췄습니다."
        elif engine_a_score >= 74.0 and engine_b_score < 70.0:
            xray_verdict = "💎 다이아몬드 원석 (사운드 보강 필요)"
            xray_desc = "곡의 멜로디·편곡 구조는 상업 히트급이나, 믹싱·마스터링 음압 보강 시 점수가 크게 상승합니다."
        elif engine_a_score < 74.0 and engine_b_score >= 72.0:
            xray_verdict = "🎛️ 사운드 장인형 (편곡/훅 보강 권장)"
            xray_desc = "믹싱 해상도와 음압은 훌륭하나, 후렴구 낙차와 리듬 그루브 보강이 유리합니다."
        elif engine_a_score >= 58.0:
            xray_verdict = "✨ 유망 밸런스 트랙"
            xray_desc = "전반적인 균형이 안정적이며, 사운드 닥터의 튜닝 포인트를 다듬으면 상업 발매에 적합합니다."
        else:
            xray_verdict = "🛠️ 기초 리빌딩 권장"
            xray_desc = "곡의 다이내믹 구조 설계와 기초 음향 밸런스 모두 보강이 필요합니다."

        if final_genre_score >= 76.0:
            pred_tier = 2
            grade_label = "🔥 차트인 유력 · 상위권 포텐셜"
        elif final_genre_score >= 54.0:
            pred_tier = 1
            grade_label = "✨ 상업 발매 충분 · 유망 트랙"
        else:
            pred_tier = 0
            grade_label = "🛠️ 사운드 보강 권장 · 원석 단계"

        similar_tracks = find_similar_tracks(audio_feats, detected_genre)
        vocal_match = recommend_vocal_match(audio_feats, detected_genre, is_instrumental=is_instrumental)
        feedback_list = generate_sound_doctor(
            audio_feats,
            timeline_sections,
            detected_genre,
            chart_target,
            clap_info.get("clap_diag"),
            top_ref=similar_tracks[0] if similar_tracks else None,
            final_score=final_genre_score,
            studio_metering=audio_feats.get("studio_metering"),
            is_instrumental=is_instrumental,
        )
        doctor_qa_context = build_doctor_qa_context(
            audio_feats=audio_feats,
            detected_genre=detected_genre,
            chart_target=chart_target,
            feedback_list=feedback_list,
            similar_tracks=similar_tracks,
            engine_a_score=engine_a_score,
            engine_b_score=engine_b_score,
            viral_hook=viral_hook,
        )

        daily_reward = None
        economy_payload = None
        if user_info and not delegated_hub:
            try:
                consume_res = HUB_ECONOMY.consume_feature(
                    user_info["user_id"],
                    "single_analysis",
                    is_admin=user_is_admin,
                )
                economy_payload = consume_res["economy"]
            except EconomyError as exc:
                raise exc.to_http() from exc
            try:
                mission_res = HUB_ECONOMY.complete_mission(
                    user_info["user_id"],
                    "single_analysis",
                    is_admin=user_is_admin,
                )
                economy_payload = mission_res["economy"]
                daily_reward = {
                    "awarded": not bool(mission_res.get("already_completed")),
                    "tokens": economy_payload.get("mission_shells", 0),
                    "shells_added": int(mission_res.get("awarded_shells") or 0),
                    "master_bonus_added": int(mission_res.get("master_bonus_added") or 0),
                    "launch_bonus_awarded": False,
                }
            except Exception as exc:
                print(f"[predict_hit] mission reward warning: {exc}")

        res_payload = {
            "status": "success",
            "file_name": file.filename,
            "genre": detected_genre,
            "detected_genre": detected_genre,
            "genre_confidence": clap_info["genre_confidence"],
            "is_auto_detected": clap_info["is_auto_detected"],
            "is_instrumental": is_instrumental,
            "prediction_tier": pred_tier,
            "prediction_label": grade_label,
            "engine_a_score": engine_a_score,
            "engine_b_score": engine_b_score,
            "xray_verdict": xray_verdict,
            "xray_desc": xray_desc,
            "dual_scores": {
                "genre_score": final_genre_score,
                "global_score": final_global_score,
                "title_genre_score": title_genre_score,
                "title_global_score": title_global_score,
                "engine_a_score": engine_a_score,
                "engine_b_score": engine_b_score,
                "xray_verdict": xray_verdict,
                "xray_desc": xray_desc,
                "trend_bonus": trend_bonus,
                "chart_updated_at": monthly_db.get("updated_at", "최신 차트"),
                "scoring_weights": {
                    "single": {"engine_a": 0.55, "engine_b": 0.45},
                    "title_selector": {"engine_a": 0.75, "engine_b": 0.25},
                },
                "engine_b_breakdown": engine_b_breakdown,
            },
            "dual_brain": {
                "final_hit_score": final_genre_score,
                "left_brain_ml": {
                    "score": engine_a_score,
                    "global_score": engine_a_global,
                    "weight": "55%",
                    "role": "엔진 A · 73,975곡 차트 학습 작곡·편곡 구조 & 장르 백분위"
                },
                "right_brain_dl": {
                    "score": engine_b_score,
                    "weight": "45%",
                    "role": "엔진 B v2 · 스튜디오 Pro 미터링(LUFS·True Peak·M/S 위상·보컬 포켓) + CLAP 48kHz",
                    "comment": dl_comment,
                    "breakdown": engine_b_breakdown,
                }
            },
            "extracted_features": audio_feats,
            "highlight_offset": round(float(highlight_offset), 2),
            "master_preview_id": master_preview_id,
            "studio_metering": audio_feats.get("studio_metering"),
            "section_dynamics": audio_feats.get("section_dynamics", {}),
            "chart_benchmark": chart_target,
            "timeline": timeline_sections,
            "viral_hook": viral_hook,
            "vocal_match": vocal_match,
            "similar_tracks": similar_tracks,
            "feedback": feedback_list,
            "ai_sound_doctor": feedback_list,
            "doctor_qa_context": doctor_qa_context,
        }
        if daily_reward is not None:
            res_payload["daily_analysis_reward"] = daily_reward
        if economy_payload is not None:
            res_payload["economy"] = economy_payload
        return res_payload
    except HTTPException:
        raise
    except Exception as e:
        print(f"[predict_hit] 분석 오류: {e}")
        raise HTTPException(status_code=500, detail="음원 분석 처리 중 오류가 발생했습니다. 파일 형식을 확인해 주세요.")
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


from routers.auth import router as auth_router  # noqa: E402
from routers.billing import router as billing_router  # noqa: E402
from routers.cover import router as cover_router  # noqa: E402
from routers.studio import build_studio_router  # noqa: E402

app.include_router(auth_router)
app.include_router(billing_router)
app.include_router(cover_router)
app.include_router(build_studio_router(extract_full_audio_features))

ensure_monthly_chart_fresh()











def _warmup_audio_pipeline() -> None:
    """서버 기동 직후 백그라운드에서 3초 더미 WAV로 librosa JIT 및 CLAP 첫 추론을 1회 예열한다."""
    import wave

    tmp_wav = None
    try:
        sr = 48000
        t = np.linspace(0.0, 3.0, sr * 3, endpoint=False)
        sig = (0.15 * np.sin(2.0 * np.pi * 440.0 * t)).astype(np.float32)
        pcm = np.clip(sig * 32767.0, -32768, 32767).astype(np.int16)
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as f:
            tmp_wav = f.name
        with wave.open(tmp_wav, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())

        audio_feats, _, _, hl_offset, y_clap = extract_full_audio_features(tmp_wav)
        run_clap_and_genre_brain(tmp_wav, hl_offset, "auto", audio_feats, y_48k=y_clap)
        print("🔥 [Warm-up] librosa JIT & LAION-CLAP 첫 추론 예열 완료!")
    except Exception as exc:
        print(f"⚠️ [Warm-up] 예열 생략(기능 영향 없음): {exc}")
    finally:
        if tmp_wav and os.path.exists(tmp_wav):
            try:
                os.remove(tmp_wav)
            except OSError:
                pass


@app.on_event("startup")
def _schedule_audio_warmup() -> None:
    threading.Thread(target=_warmup_audio_pipeline, daemon=True).start()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=7860)