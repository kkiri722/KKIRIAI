import os
import sys
import hmac
import json
import asyncio
import tempfile
import threading
import warnings
from datetime import datetime
from typing import Any
import joblib
import librosa
import numpy as np
import pandas as pd
import torch
from fastapi import FastAPI, UploadFile, File, Form, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from catboost import CatBoostRegressor
from transformers import ClapModel, ClapProcessor

# 로컬 개발용 backend/.env 로더 (키는 서버 환경변수로만 사용, 이미 설정된 값은 덮어쓰지 않음)
def _load_dotenv(path: str = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")):
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()

warnings.filterwarnings("ignore")

app = FastAPI(title="KKIRI AI Sound Producer - Dual-Brain Hit Predictor API")

ALLOWED_ORIGINS = [
    "https://kkiri-ai.netlify.app",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Accept", "Origin"],
    expose_headers=[
        "Content-Disposition",
        "X-KKIRI-Master-Metrics",
        "X-KKIRI-Shells-Spent",
        "X-KKIRI-Tokens-Remaining",
    ],
)

_ALLOWED_AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac", ".webm", ".mp4"}
_MAX_AUDIO_BYTES = int(os.environ.get("MAX_AUDIO_MB", "50")) * 1024 * 1024
_PREDICT_LIMIT_LOCK = threading.Lock()
_PREDICT_IP_LOG: dict = {}


def _get_client_ip(request: Request | None) -> str:
    """프록시가 뒤에 붙인 실제 클라이언트 IP 우선 추출 (선두 X-Forwarded-For 스푸핑 완화)."""
    if request is None:
        return "unknown"
    fwd = request.headers.get("x-forwarded-for", "").strip()
    if fwd:
        parts = [p.strip() for p in fwd.split(",") if p.strip()]
        if parts:
            return parts[-1]
    real_ip = request.headers.get("x-real-ip", "").strip()
    if real_ip:
        return real_ip
    return request.client.host if request.client else "unknown"


def _check_predict_quota(ip: str):
    """음원 분석 엔드포인트 과도한 연속 호출(DoS) 방지 (기본 IP당 분당 20회)."""
    import time
    per_min = int(os.environ.get("PREDICT_LIMIT_PER_IP_MIN", "20"))
    if per_min <= 0:
        return
    now = time.time()
    with _PREDICT_LIMIT_LOCK:
        recent = [t for t in _PREDICT_IP_LOG.get(ip, []) if now - t < 60]
        if len(recent) >= per_min:
            raise HTTPException(status_code=429, detail=f"요청이 너무 많습니다. 잠시 후 다시 시도해 주세요. (분당 최대 {per_min}회)")
        recent.append(now)
        _PREDICT_IP_LOG[ip] = recent
        if len(_PREDICT_IP_LOG) > 5000:
            for k in [k for k, v in _PREDICT_IP_LOG.items() if not v or now - v[-1] > 60]:
                _PREDICT_IP_LOG.pop(k, None)

# =====================================================================
# 1. 좌뇌(CatBoostRegressor v1.0 검증 모델) + 듀얼 스코어 벤치마크 로드
# =====================================================================
_HERE_DIR = os.path.dirname(os.path.abspath(__file__))
if _HERE_DIR not in sys.path:
    sys.path.insert(0, _HERE_DIR)

from pro_dsp import extract_studio_pro_metering
from deep_coach import (
    SupabaseShellGuard,
    generate_deep_audio_coaching,
    slice_highlight_mp3_bytes,
)
from mastering_engine import (
    VALID_INTENSITIES as _MASTER_INTENSITIES,
    VALID_STYLES as _MASTER_STYLES,
    cache_preview_clip_from_full_48k,
    render_master_full,
    render_master_preview,
    render_master_preview_from_cache,
)
from billing import (
    fetch_purchase_history as _fetch_billing_history,
    get_catalog_payload as _get_billing_catalog,
    load_billing_config as _load_billing_config,
    sync_google_play_voided_purchases as _sync_voided_purchases,
    verify_and_credit_google_play_purchase as _verify_and_credit_google_play,
)

_DEEP_COACH_GUARD = SupabaseShellGuard()
_DEEP_COACH_SHELL_COST = 3
_COVER_SHELL_COST = 10
_TITLE_SHELL_COST = 5
_MASTER_MP3_SHELL_COST = 3
_MASTER_WAV_SHELL_COST = 5
_MASTER_CONCURRENCY_SEM = asyncio.Semaphore(2)
_MASTER_PREVIEW_LOCK = threading.Lock()
_MASTER_PREVIEW_IP_LOG: dict[str, list[float]] = {}

print("🧠 [좌뇌] CatBoostRegressor(73,975곡 정예 모델) & 듀얼 벤치마크 로딩 중...")
MODEL = CatBoostRegressor()
MODEL.load_model(os.path.join(_HERE_DIR, "best_catboost_regressor.cbm"))
MODEL_COLUMNS = joblib.load(os.path.join(_HERE_DIR, "model_columns.pkl"))

with open(os.path.join(_HERE_DIR, "dual_score_benchmarks.json"), "r", encoding="utf-8") as f:
    DUAL_BENCHMARKS = json.load(f)

DEFAULT_CHART_DNA = {
    "k-pop": {"bpm": 122.0, "loudness": -6.5, "energy": 0.78, "danceability": 0.74, "valence": 0.62},
    "pop": {"bpm": 118.0, "loudness": -7.2, "energy": 0.74, "danceability": 0.72, "valence": 0.58},
    "hip-hop": {"bpm": 96.0, "loudness": -7.0, "energy": 0.71, "danceability": 0.80, "valence": 0.48},
    "r-n-b": {"bpm": 92.0, "loudness": -8.4, "energy": 0.58, "danceability": 0.68, "valence": 0.45},
    "rock": {"bpm": 132.0, "loudness": -6.5, "energy": 0.84, "danceability": 0.54, "valence": 0.52},
    "edm": {"bpm": 128.0, "loudness": -5.8, "energy": 0.88, "danceability": 0.82, "valence": 0.60},
    "indie": {"bpm": 110.0, "loudness": -9.2, "energy": 0.60, "danceability": 0.62, "valence": 0.50},
    "acoustic": {"bpm": 98.0, "loudness": -11.5, "energy": 0.42, "danceability": 0.52, "valence": 0.48},
    "jazz": {"bpm": 105.0, "loudness": -13.0, "energy": 0.40, "danceability": 0.56, "valence": 0.55},
}

_MONTHLY_CHART_PATH = os.path.join(_HERE_DIR, "monthly_chart_benchmark.json")
_MUSICDATA_CSV_PATH = os.path.join(_HERE_DIR, "musicdata.csv")

if os.path.exists(_MONTHLY_CHART_PATH):
    with open(_MONTHLY_CHART_PATH, "r", encoding="utf-8") as f:
        MONTHLY_CHART_DB = json.load(f)
    print("✅ 월간 인기 차트 캐시(monthly_chart_benchmark.json) 로드 완료!")
else:
    MONTHLY_CHART_DB = {"updated_at": "최신 차트 기준", "chart_dna_targets": DEFAULT_CHART_DNA, "charts": {}}

_DOCTOR_KB_PATH = os.path.join(_HERE_DIR, "doctor_qa_kb.json")
try:
    with open(_DOCTOR_KB_PATH, "r", encoding="utf-8") as f:
        DOCTOR_KB = json.load(f)
    print(f"✅ AI Sound Doctor 지식 뱅크(doctor_qa_kb.json) 로드 완료! (모듈 {len(DOCTOR_KB.get('defect_modules', {}))}종)")
except Exception as _kb_err:
    print(f"⚠️ doctor_qa_kb.json 로드 실패(폴백 사용): {_kb_err}")
    DOCTOR_KB = {"genre_benchmarks": {}, "defect_modules": {}, "ar_playbooks": {}, "decision_tree": {}}

_CHART_REFRESH_LOCK = threading.Lock()
_LAST_ATTEMPTED_YM = ""


def _background_chart_refresh_worker(target_ym: str):
    global MONTHLY_CHART_DB
    try:
        from update_monthly_chart_db import build_monthly_chart_benchmark
        build_monthly_chart_benchmark(_MONTHLY_CHART_PATH)
        if os.path.exists(_MONTHLY_CHART_PATH):
            with open(_MONTHLY_CHART_PATH, "r", encoding="utf-8") as f:
                MONTHLY_CHART_DB = json.load(f)
            print(f"✅ [{target_ym}] 월간 인기 차트 DB 백그라운드 자동 갱신 완료!")
    except Exception as e:
        print(f"⚠️ 월간 인기 차트 자동 갱신 예외 (기존 캐시 유지): {e}")

    try:
        from build_cover_trends import refresh_cover_trends_delta
        added = refresh_cover_trends_delta()
        if added > 0 and "_load_cover_trends" in globals():
            _load_cover_trends()
            print(f"✅ [{target_ym}] 앨범 커버 빅데이터 CSV 증분 자동 갱신 완료! (+{added}곡)")
    except Exception as e:
        print(f"⚠️ 앨범 커버 빅데이터 자동 갱신 예외 (기존 CSV 유지): {e}")


def ensure_monthly_chart_fresh():
    """달(YYYY-MM)이 바뀌었을 때 월 1회 백그라운드에서 안전하게 차트 DB를 자동 갱신"""
    global _LAST_ATTEMPTED_YM
    current_ym = datetime.now().strftime("%Y-%m")
    saved_ym = str(MONTHLY_CHART_DB.get("updated_at", ""))[:7]
    if saved_ym == current_ym or _LAST_ATTEMPTED_YM == current_ym:
        return
    with _CHART_REFRESH_LOCK:
        if _LAST_ATTEMPTED_YM == current_ym:
            return
        _LAST_ATTEMPTED_YM = current_ym
        t = threading.Thread(target=_background_chart_refresh_worker, args=(current_ym,), daemon=True)
        t.start()


ensure_monthly_chart_fresh()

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
        dl_comment = f"48kHz 파형 청취 결과 상업 차트급 해상도를 갖추었으나, 미세한 '{top_defect_desc}'만 다듬으면 완벽합니다."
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


def generate_sound_doctor(
    features: dict,
    timeline: list,
    genre: str,
    chart_target: dict,
    clap_diag: dict | None = None,
    top_ref: dict | None = None,
    final_score: float = 65.0,
    studio_metering: dict | None = None,
    is_instrumental: bool = False,
):
    """동적 AI Sound Doctor:
    - 1위 유사 히트곡(similar_tracks[0])과 1:1 델타 비교
    - 18종 음향·구조·스튜디오(pro_dsp) 결함 모듈 중 심각도(Severity) 상위 3개 동적 선별
    - 보컬 트랙 vs 인스트루멘탈(보컬 미검출) 자동 분기
    - 이원화 출력: 상단(ar_summary / text: A&R 대중성·멜로디 각인·숏폼 바이럴·차트인 포텐셜) + 하단(pro_prescription: 프로듀서 DAW 실전 수치)
    """
    dance = float(features["danceability"])
    energy = float(features["energy"])
    loudness = float(features["loudness"])
    tempo = max(60.0, float(features["tempo"]))
    speech = float(features["speechiness"])
    acoust = float(features["acousticness"])
    valence = float(features.get("valence", 0.5))
    key_name = features.get("key_name", "C Major")
    spec = features.get("spectral_profile", {})
    sm = studio_metering or features.get("studio_metering") or {}
    ls = sm.get("loudness_standard") or {}
    tp_info = sm.get("true_peak") or {}
    sp_info = sm.get("stereo_phase") or {}
    mx_info = sm.get("mix_separation_proxy") or {}

    lufs_val = round(float(ls.get("integrated_lufs", loudness)), 1)
    lra_lu = round(float(ls.get("lra_lu", 5.5)), 1)
    tp_db = round(float(tp_info.get("true_peak_dbtp", -1.0)), 2)
    phase_corr = round(float(sp_info.get("phase_correlation", 0.75)), 3)
    low_120_side = round(float(sp_info.get("low_120hz_side_pct", 10.0)), 1)
    low_120_corr = round(float(sp_info.get("low_120hz_phase_corr", 0.85)), 3)
    v_mud_db = round(float(mx_info.get("vocal_to_mud_db", 0.0)), 2)
    c_foc_db = mx_info.get("center_vocal_focus_db")
    punch_db = round(float(mx_info.get("transient_punch_db", 12.0)), 1)

    sub_pct = float(spec.get("sub_pct", 18.0))
    low_mud_pct = float(spec.get("low_mud_pct", 32.0))
    mid_body_pct = float(spec.get("mid_body_pct", 28.0))
    presence_pct = float(spec.get("presence_pct", 14.0))
    air_pct = float(spec.get("air_pct", 4.5))
    kick_hz = int(spec.get("kick_fund_hz", 62))
    mud_hz = int(spec.get("mud_peak_hz", 235))
    boxy_hz = int(spec.get("boxy_peak_hz", 460))
    harsh_hz = int(spec.get("harsh_peak_hz", 3350))
    sib_hz = int(spec.get("sibilance_peak_hz", 6800))
    crest_db = float(spec.get("crest_factor_db", 9.5))
    stereo_w = int(spec.get("stereo_width_pct", 32))
    low_sum = round(sub_pct + low_mud_pct, 1)

    sc_release_ms = int(round((60000.0 / tempo) / 4.0))
    predelay_ms = int(round((60000.0 / tempo) / 8.0))
    dotted_8th_ms = int(round((60000.0 / tempo) * 0.75))

    # 1위 유사 히트곡(similar_tracks[0])과 1:1 델타 기준점 설정
    ref_title = f"{top_ref['title']} ({top_ref['artist']})" if top_ref else f"{genre.upper()} 차트 1위권 평균"
    ref_loud = float(top_ref.get("raw_loudness", chart_target.get("loudness", -6.8))) if top_ref else float(chart_target.get("loudness", -6.8))
    ref_bpm = int(top_ref.get("bpm", chart_target.get("bpm", 118))) if top_ref else int(chart_target.get("bpm", 118))
    ref_energy = int(top_ref.get("raw_energy", int(chart_target.get("energy", 0.74) * 100))) if top_ref else int(chart_target.get("energy", 0.74) * 100)
    ref_groove = int(top_ref.get("raw_danceability", int(chart_target.get("danceability", 0.72) * 100))) if top_ref else int(chart_target.get("danceability", 0.72) * 100)

    my_energy = int(round(energy * 100))
    my_dance = int(round(dance * 100))
    loud_vs_ref = round(loudness - ref_loud, 1)
    energy_vs_ref = my_energy - ref_energy
    groove_vs_ref = my_dance - ref_groove
    bpm_vs_ref = int(round(tempo)) - ref_bpm

    ref_delta_str = f"근접 히트곡 [{ref_title}] 대비 음압 {loud_vs_ref:+.1f}dB · 에너지 {energy_vs_ref:+d}%p · 그루브 {groove_vs_ref:+d}%p"

    top_defect = (clap_diag or {}).get("top_defect", "mud_low")
    all_probs = (clap_diag or {}).get("all_probs", {})
    clean_pct = float((clap_diag or {}).get("clean_master_pct", 18.0))

    intro_e = timeline[0]["energy"] if len(timeline) >= 4 else 50
    verse_e = timeline[1]["energy"] if len(timeline) >= 4 else 60
    chorus_e = timeline[2]["energy"] if len(timeline) >= 4 else 75
    outro_e = timeline[3]["energy"] if len(timeline) >= 4 else 55
    verse_db = timeline[1]["loudness"] if len(timeline) >= 4 else -10.0
    chorus_db = timeline[2]["loudness"] if len(timeline) >= 4 else -8.0
    drop_jump = chorus_e - verse_e
    db_jump = round(chorus_db - verse_db, 1)

    # 15종 음향·구조 진단 모듈 (severity 점수가 높은 TOP 3를 동적 선별)
    modules = []

    # [M01] 중저역 부밍/마스킹 (mud_low) - 5-Band 저역 42% 초과 또는 pro_dsp vocal_to_mud_db < -2.2dB
    sev_mud_band = (low_sum - 42.5) * 2.2 + (8.0 if top_defect == "mud_low" else 0.0) if low_sum > 42.0 else -10.0
    sev_mud_dsp = (-2.2 - v_mud_db) * 2.4 + (3.0 if top_defect == "mud_low" else 0.0) if v_mud_db < -2.2 else -10.0
    sev_mud = max(sev_mud_band, sev_mud_dsp)
    modules.append((sev_mud, {
        "module_id": "M01_MUD_LOW",
        "category": f"🎛️ 중저역 부밍 해소 & 멜로디 각인력 강화 ({mud_hz}Hz · 저역 {low_sum}%)",
        "status": "warning",
        "delta_badge": f"저역 점유율 {low_sum}% · 포켓 대 저역비 {v_mud_db:+.1f}dB · 공명 {mud_hz}Hz",
        "expected_gain": "+5.8%p",
        "ar_summary": (
            f"초반 15초 숏폼 구간에서 {mud_hz}Hz 중저역 먹먹함이 리드 멜로디의 선명도를 가리고 있습니다. 중저역 안개를 걷어내면 탑라인/비트 각인력이 즉시 살아납니다."
            if is_instrumental
            else f"초반 15초 숏폼 구간에서 {mud_hz}Hz 먹먹함이 보컬 멜로디의 첫인상을 가리고 있습니다. 중저역 안개를 걷어내면 후렴구 대중성과 귀에 꽂히는 멜로디 각인력이 즉시 살아납니다."
        ),
        "text": (
            f"중저역({mud_hz}Hz) 에너지가 과밀집(저역 {low_sum}%, 포켓비 {v_mud_db:+.1f}dB)되어 리드 멜로디와 스네어 어택을 마스킹하고 있습니다."
            if is_instrumental
            else f"중저역({mud_hz}Hz) 에너지가 과밀집(전체 {low_sum}%)되어 보컬 전달력과 스네어 어택을 마스킹하고 있습니다."
        ),
        "pro_prescription": {
            "step1": f"다이나믹 EQ 컷: 베이스·신스 버스 {mud_hz}Hz(Q=2.8) 대역을 -2.8dB ~ -3.5dB 다이나믹 감쇄",
            "step2": f"킥·베이스 분리: 킥 기본주파수({kick_hz}Hz) 기준 사이드체인 릴리즈를 {sc_release_ms}ms({int(tempo)}BPM 1/16음표)로 설정",
            "step3": "초저역 위상 정리: 마스터 Mid 30Hz, Side 110Hz 이하 24dB/oct 하이패스 필터 적용"
        }
    }))

    # [M02] 보컬/리드 매몰 / 존재감 부족 (vocal_buried) - 인스트루멘탈은 16% 미만일 때만 리드 멜로디 부족으로 발동
    m02_thresh = 16.0 if is_instrumental else 18.0
    sev_voc = (
        (m02_thresh + 0.5 - presence_pct) * (1.8 if is_instrumental else 2.5)
        + (4.0 if (is_instrumental and top_defect == "vocal_buried") else (8.0 if top_defect == "vocal_buried" else 0.0))
        if presence_pct < m02_thresh
        else -10.0
    )
    modules.append((sev_voc, {
        "module_id": "M02_VOCAL_BURIED",
        "category": (
            f"🎹 리드 악기 존재감 & 센터 멜로디 포켓 보강 (Presence {presence_pct}%)"
            if is_instrumental
            else f"🎤 메인 보컬 전면 배치 & 가사 전달력 강화 (Presence {presence_pct}%)"
        ),
        "status": "warning",
        "delta_badge": (
            f"리드 Presence 대역 {presence_pct}% (권장 16~40%)"
            if is_instrumental
            else f"보컬 존재감 대역 {presence_pct}% (권장 18~40%)"
        ),
        "expected_gain": "+5.5%p",
        "ar_summary": (
            f"보컬이 없는 인스트루멘탈 트랙 기준, 반주 중역대({boxy_hz}Hz)가 두터워 리드 악기 멜로디가 한 발짝 뒤로 물러나 있습니다. 핵심 멜로디 대역을 열어주면 비트 완성도가 올라갑니다."
            if is_instrumental
            else f"대중이 노래를 기억하는 핵심은 보컬 탑라인입니다. 현재 반주 악기({boxy_hz}Hz)에 보컬이 반 발짝 뒤로 밀려 있어, 보컬을 전면으로 끌어당기면 차트인 포텐셜이 크게 상승합니다."
        ),
        "text": (
            f"반주의 {boxy_hz}Hz 중역대({mid_body_pct}%) 밀도가 높아 리드 멜로디 핵심 대역(1.2~4.8kHz, 현재 {presence_pct}%)이 묻히고 있습니다."
            if is_instrumental
            else f"반주 트랙의 {boxy_hz}Hz 중역대({mid_body_pct}%) 밀도가 높아 보컬 핵심 전달 대역(1.2~4.8kHz, 현재 {presence_pct}%)이 마스킹되고 있습니다."
        ),
        "pro_prescription": {
            "step1": (
                f"센터 포켓 정리: 패드·코드 버스 {boxy_hz}Hz(Q=1.8, -2.0dB)를 리드 악기 또는 추후 보컬 탑라인용으로 비워두기"
                if is_instrumental
                else f"반주 포켓 덕킹: 악기 버스 {boxy_hz}Hz(Q=1.8, -2.2dB) 및 {harsh_hz}Hz(Q=2.2, -1.8dB)를 보컬 사이드체인으로 덕킹"
            ),
            "step2": (
                f"리드 선명도 보강: 메인 신스/기타 {harsh_hz}Hz(+1.5dB, Q=1.2) 및 11kHz 하이쉘프(+1.5dB)로 윤곽 확보"
                if is_instrumental
                else f"보컬 에어 부스트: 리드 보컬 {harsh_hz}Hz(+1.5dB, Q=1.2) 및 11kHz 하이쉘프(+1.8dB)로 전면 존재감 확보"
            ),
            "step3": (
                f"공간감 분리: 리드 악기 리버브 Pre-delay를 {predelay_ms}ms로 설정해 어택이 번지지 않게 분리"
                if is_instrumental
                else f"자음 분리: 보컬 리버브 Pre-delay를 {predelay_ms}ms로 설정해 가사 첫 자음이 묻히지 않게 분리"
            ),
        }
    }))

    # [M03] 중고역 하쉬니스 피크 (harsh_high) - 틸트 보정 스펙트럼 실측 기준(41% 초과 시 발동)
    sev_harsh = (presence_pct - 40.5) * 2.2 + (6.0 if top_defect == "harsh_high" else 0.0) if presence_pct > 40.5 else -10.0
    modules.append((sev_harsh, {
        "module_id": "M03_HARSH_HIGH",
        "category": f"⚡ 중고역 피로도({harsh_hz}Hz) 제어 & 스트리밍 청감 개선",
        "status": "warning",
        "delta_badge": f"중고역 비중 {presence_pct}% (권장 18~40%) · 공명 피크 {harsh_hz}Hz",
        "expected_gain": "+4.2%p",
        "ar_summary": f"볼륨을 높였을 때 {harsh_hz}Hz 대역의 날카로운 질감이 청취 피로도를 높여 반복 재생(리텐션)을 방해할 수 있습니다. 고역을 매끄럽게 다듬으면 장시간 스트리밍 잔존율이 올라갑니다.",
        "text": f"{harsh_hz}Hz 공명 피크가 강하게 검출되어 스트리밍 AAC/Opus 인코딩 시 고역 거칠음이 부각될 수 있습니다.",
        "pro_prescription": {
            "step1": f"공명 억제: Soothe 또는 다이나믹 EQ로 {harsh_hz}Hz(Q=4.0) 피크 발생 시에만 -2.2dB 자동 감쇄",
            "step2": f"하모닉 보상: 깎인 중고역 대신 {mud_hz + 40}Hz 대역에 테이프 새추레이션을 살짝 더해 따뜻한 밀도감 유지",
            "step3": "트루피크 제어: 고역 트랜지언트 클리핑 방지를 위해 오버샘플링(4x) 리미터 적용"
        }
    }))

    # [M04] 치찰음/고역 피크 과다 (sibilance_peak) - Air 대역이 23%를 초과할 때만 발동
    sev_sib = (air_pct - 22.5) * 2.0 + (5.0 if sib_hz >= 6500 else 0.0) if air_pct > 23.0 else -10.0
    modules.append((sev_sib, {
        "module_id": "M04_SIBILANCE",
        "category": (
            f"🐍 심벌·신스 고역 스파이크({sib_hz}Hz) 정밀 디에싱"
            if is_instrumental
            else f"🐍 보컬·심벌 치찰음({sib_hz}Hz) 정밀 디에싱"
        ),
        "status": "warning",
        "delta_badge": f"고역 피크 {sib_hz}Hz · 고역 Air {air_pct}% (권장 6~22%)",
        "expected_gain": "+4.1%p",
        "ar_summary": (
            f"스마트폰 스피커 환경에서 하이햇·신스 고역({sib_hz}Hz)이 날카롭게 튀면 AI/디지털 특유의 거친 질감이 도드라집니다. 초고역 피크만 정돈해도 훨씬 고급스러운 마스터링이 됩니다."
            if is_instrumental
            else f"스마트폰 스피커 환경에서 ㅅ·ㅈ·ㅊ 발음({sib_hz}Hz)이 날카롭게 튀면 믹스 완성도가 떨어져 보입니다. 치찰음만 매끄럽게 정돈해도 상업 발매급 보컬 퀄리티로 격상됩니다."
        ),
        "text": (
            f"하이햇 및 신스 배음이 겹치는 {sib_hz}Hz 대역에서 순간적인 고역 스파이크가 감지되었습니다."
            if is_instrumental
            else f"보컬 및 하이햇이 겹치는 {sib_hz}Hz 대역에서 순간적인 고역 스파이크가 감지되었습니다."
        ),
        "pro_prescription": {
            "step1": f"Split-Band 디에싱: {'신스/하이햇 버스' if is_instrumental else '보컬 트랙'} {sib_hz}Hz(5.5~9kHz 밴드)에 Threshold를 맞춰 최대 -3.8dB 감쇄",
            "step2": f"심벌 고역 제어: 오버헤드·하이햇 버스 {sib_hz}Hz 대역을 다이나믹 EQ로 -2.0dB 부드럽게 제어",
            "step3": "리버브 프리필터: 리버브 Send 앞단에 6.5kHz 로우패스 필터를 걸어 고역 거칠음이 공간에 번지는 현상 차단"
        }
    }))

    # [M05] 스테레오 공간감 협소 (narrow_stereo)
    sev_narrow = (22.0 - stereo_w) * 1.9 + (11.0 if top_defect == "narrow_dry" else 0.0)
    modules.append((sev_narrow, {
        "module_id": "M05_NARROW_STEREO",
        "category": f"🌌 와이드 스테레오 스케일 확장 (현재 폭 {stereo_w}%)",
        "status": "warning",
        "delta_badge": f"스테레오 폭 {stereo_w}% (권장 24~58%)",
        "expected_gain": "+4.5%p",
        "ar_summary": "사운드가 가운데로만 몰려 있어 상업 히트곡 특유의 탁 트인 입체감이 부족합니다. 후렴구 좌우 공간감을 넓히면 곡의 체급과 몰입도가 단숨에 커집니다.",
        "text": f"Mid/Side 에너지 분석 결과 Side 채널 비율({stereo_w}%)이 낮아 후렴구 공간 스케일이 좁게 형성되어 있습니다.",
        "pro_prescription": {
            "step1": "Mid/Side EQ: 마스터 Side 채널 8.5kHz 이상을 +2.0dB 하이쉘프 부스트해 좌우 개방감 확보",
            "step2": f"박자 동기화 공간감: {predelay_ms}ms Pre-delay와 {dotted_8th_ms}ms 점8분 딜레이를 코러스 더블링 트랙에 14% 블렌딩",
            "step3": (
                "코러스 와이드닝: 패드·서브 리드 악기를 좌/우 65% 이상 패닝해 센터 멜로디 공간 분리"
                if is_instrumental
                else "코러스 와이드닝: 백업 보컬 및 패드 악기를 좌/우 65% 이상 패닝해 센터 리드 보컬 공간 분리"
            ),
        }
    }))

    # [M06] 드럼 트랜지언트/어택 약화 (weak_transient) - danceability 또는 pro_dsp transient_punch_db < 9.5dB 연동
    sev_trans_dance = (0.62 - dance) * 42.0 + (11.0 if top_defect == "weak_transient" else 0.0)
    sev_trans_punch = (9.5 - punch_db) * 2.6 if punch_db < 9.5 else -10.0
    sev_trans = max(sev_trans_dance, sev_trans_punch)
    modules.append((sev_trans, {
        "module_id": "M06_WEAK_TRANSIENT",
        "category": f"🥁 드럼 어택 타격감 & 숏폼 리듬 그루브 보강 (킥 {kick_hz}Hz · 펀치 {punch_db}dB)",
        "status": "warning",
        "delta_badge": f"트랜지언트 펀치 {punch_db}dB · 내 그루브 {my_dance}% (레퍼런스 {ref_groove}%)",
        "expected_gain": "+5.2%p",
        "ar_summary": f"릴스·틱톡 15초 챌린지에서 리스너의 고개를 끄덕이게 만드는 건 드럼 첫 박의 펀치감입니다. 레퍼런스(그루브 {ref_groove}%) 대비 어택이 무디므로 타격감을 살려야 바이럴 타율이 올라납니다.",
        "text": f"파형 분석에서 드럼 어택 초기 트랜지언트 펀치({punch_db}dB)가 둔화되어 {kick_hz}Hz 킥의 리듬 추진력이 약화되었습니다.",
        "pro_prescription": {
            "step1": "트랜지언트 쉐이퍼: 드럼 버스 Attack을 +3.5dB 강조하고 Sustain을 -1.5dB 조여 선명한 타격감 확보",
            "step2": f"킥 배음 부스트: {kick_hz}Hz 펀치(+2.0dB)와 스마트폰 스피커 가청 대역인 {max(1800, harsh_hz - 600)}Hz 클릭 배음(+1.5dB) 보강",
            "step3": f"사이드체인 정밀화: 베이스 트랙에 {sc_release_ms}ms 릴리즈 사이드체인을 걸어 킥 첫머리 마스킹 제거"
        }
    }))

    # [M07] 리미터 과압축 (over_compressed)
    sev_overcomp = (7.2 - crest_db) * 5.5 + (11.0 if top_defect == "over_compressed" else 0.0)
    modules.append((sev_overcomp, {
        "module_id": "M07_OVER_COMPRESSED",
        "category": f"⚠️ 리미터 과압축(Crest {crest_db}dB) 완화 & 다이내믹 복원",
        "status": "warning",
        "delta_badge": f"Crest Factor {crest_db}dB (권장 7.5~11.5dB)",
        "expected_gain": "+3.9%p",
        "ar_summary": "음압을 키우려다 파형이 과도하게 눌려 곡의 생동감과 그루브가 답답해졌습니다. 스트리밍 플랫폼은 어차피 볼륨을 자동 평준화하므로 압축을 살짝 풀어야 탄력 있는 사운드가 됩니다.",
        "text": f"피크 대비 평균 음압 격차(Crest Factor {crest_db}dB)가 낮아 트랜지언트 펀치와 공간감이 손실되고 있습니다.",
        "pro_prescription": {
            "step1": "리미터 Threshold 완화: 마스터 리미터 Gain Reduction이 최대 -3.0dB를 넘지 않도록 입력 게인 1.5dB 감쇄",
            "step2": f"멀티밴드 익스팬션: {kick_hz}Hz 저역과 스네어 중역대에 Upward Expander(+1.5dB)로 어택 복원",
            "step3": "클리퍼 분담: 리미터 단독 압축 대신 앞단 소프트 클리퍼에서 피크 1.5dB만 정리"
        }
    }))

    # [M08] 마스터링 음압 미달 & 가믹스 헤드룸 (Crest >= 11.2dB로 압축이 덜 된 가믹스일 때만 발동하여 M09와 중복 방지)
    sev_underloud = (-2.0 - loud_vs_ref) * 4.5 + (crest_db - 11.2) * 2.5 if (loud_vs_ref < -2.0 and crest_db >= 11.2) else -10.0
    modules.append((sev_underloud, {
        "module_id": "M08_UNDER_LOUDNESS",
        "category": f"🎚️ 상업 차트 표준 음압 확보 (내 곡 {loudness}dB vs 기준 {ref_loud}dB)",
        "status": "warning",
        "delta_badge": f"내 음압 {loudness}dB (레퍼런스 대비 {loud_vs_ref:+.1f}dB) · Crest {crest_db}dB",
        "expected_gain": "+5.3%p",
        "ar_summary": f"상업 히트곡({ref_loud}dB) 다음에 내 곡({loudness}dB)이 재생되면 볼륨과 체급이 줄어들어 데모곡처럼 느껴집니다. 상업 마스터링 음압 기준까지 밀도를 끌어올려야 차트 경쟁력이 생깁니다.",
        "text": f"레퍼런스 대비 음압이 {abs(loud_vs_ref):.1f}dB 낮고 Crest Factor({crest_db}dB)가 커서 가믹스(Rough Mix) 단계의 헤드룸이 남아 있습니다.",
        "pro_prescription": {
            "step1": f"클리퍼+리미터 2단 체인: 소프트 클리퍼로 튀는 피크 2.0dB 정리 후 리미터에서 +{round(min(5.5, abs(loud_vs_ref)*0.8), 1)}dB 게인 확보",
            "step2": f"버스 글루 컴프레션: 마스터 버스에 Ratio 2:1, Attack 30ms, Release {sc_release_ms}ms로 2.0dB 글루 압축",
            "step3": f"타겟 정렬: True Peak -1.0dBTP 실링 유지하며 {ref_loud}dB 부근까지 음압 확보"
        }
    }))

    # [M09] 출력 Ceiling 게인 저하 (Crest < 11.2dB로 압축은 되었으나 볼륨만 낮을 때 발동, 유튜브 노멀라이제이션된 76점+ 마스터는 제외)
    sev_normdrop = (-2.0 - loud_vs_ref) * 4.2 if (loud_vs_ref < -2.0 and crest_db < 11.2 and final_score < 76.0) else -12.0
    modules.append((sev_normdrop, {
        "module_id": "M09_GAIN_CEILING",
        "category": f"🔊 마스터 출력 Ceiling 복원 ({loudness}dB · 압축밀도 양호)",
        "status": "warning",
        "delta_badge": f"음압 {loud_vs_ref:+.1f}dB · 파형 밀도 Crest {crest_db}dB (상업 기준 부합)",
        "expected_gain": "+3.6%p",
        "ar_summary": "믹스 밸런스와 압축 밀도는 이미 상업 수준에 근접했으나 최종 추출 볼륨(Ceiling)만 낮게 뽑혔습니다. 리미터 게인만 복원하면 음질 손상 없이 즉시 차트 표준 음압에 도달합니다.",
        "text": f"파형 압축률(Crest {crest_db}dB)은 상업 마스터 수준이나 전체 파일 출력 게인이 레퍼런스 대비 {loud_vs_ref:+.1f}dB 낮습니다.",
        "pro_prescription": {
            "step1": f"출력 게인 복원: 추가 압축 없이 마스터 리미터 Output/Gain을 +{round(min(4.5, abs(loud_vs_ref)*0.85), 1)}dB 부스트",
            "step2": f"저역 헤드룸 확보: {mud_hz}Hz(-1.5dB)만 미세 정리해 게인 상승 시 왜곡 방지",
            "step3": f"최종 레벨링: {ref_loud}dB 타겟과 A/B 청취하며 True Peak -1.0dBTP 정렬"
        }
    }))

    # [M10] 후렴구(Chorus) 다이내믹 폭발력 평탄화 (전 구간 고에너지 업템포 곡은 오진 방지를 위해 제외)
    sev_flat = (8.0 - drop_jump) * 1.6 + (1.0 - db_jump) * 3.0 if (drop_jump < 6 and chorus_e < 74 and energy < 0.72) else -10.0
    modules.append((sev_flat, {
        "module_id": "M10_FLAT_CHORUS",
        "category": f"📈 후렴구(Chorus) 킬링파트 폭발력 & 기승전결 낙차 설계 ({db_jump:+.1f}dB)",
        "status": "warning",
        "delta_badge": f"Verse({verse_db}dB) → Chorus({chorus_db}dB) 상승폭 {db_jump:+.1f}dB",
        "expected_gain": "+5.6%p",
        "ar_summary": (
            "벌스와 후렴의 에너지 차이가 작아 리스너가 '여기가 하이라이트다!'라고 느낄 카타르시스가 부족합니다. 드롭 직전 반 박자 정적(Silence)과 좌우 와이드 신스·퍼커션 레이어를 투입해 15초 숏폼 구간을 터뜨려야 합니다."
            if is_instrumental
            else "벌스와 후렴의 에너지 차이가 작아 리스너가 '여기가 하이라이트다!'라고 느낄 카타르시스가 부족합니다. 후렴 직전 반 박자 정적(Silence)과 좌우 더블링 보컬을 투입해 15초 숏폼 구간을 터뜨려야 합니다."
        ),
        "text": f"Verse({verse_e}%)에서 Chorus({chorus_e}%)로의 에너지 점프(+{drop_jump}%p, {db_jump:+.1f}dB)가 차트 상위권 기준(+1.5~3.0dB)보다 평탄합니다.",
        "pro_prescription": {
            "step1": f"벌스 다이어트: Verse에서 하이햇·서브 패드를 덜어내고 스테레오 폭을 {max(18, stereo_w - 12)}%로 좁혀 후렴 마진 확보",
            "step2": f"드롭 직전 정적(Silence Gap): 후렴 진입 직전 반 박자({sc_release_ms * 2}ms) 동안 리버브 테일과 드럼 일제 뮤트",
            "step3": (
                f"코러스 풀투입: 후렴 첫 박에 {kick_hz}Hz 서브드롭 + 메인 리드 레이어(+2.0dB) + Side 채널 +1.5dB 확장"
                if is_instrumental
                else f"코러스 풀투입: 후렴 첫 박에 {kick_hz}Hz 서브드롭 + 좌우 더블링 보컬(+2.0dB) + Side 채널 +1.5dB 확장"
            ),
        }
    }))

    # [M11] 리듬 바운스 & 템포 그루브 정체 (weak_groove)
    sev_groove = (-groove_vs_ref - 6.0) * 1.6 if groove_vs_ref < -8 else -6.0
    modules.append((sev_groove, {
        "module_id": "M11_WEAK_GROOVE",
        "category": f"🕺 {int(tempo)} BPM 리듬 포켓 & 당김음 바운스 강화 (그루브 {my_dance}%)",
        "status": "warning",
        "delta_badge": f"내 곡 {int(tempo)}BPM · 그루브 {my_dance}% (레퍼런스 {ref_groove}%)",
        "expected_gain": "+4.3%p",
        "ar_summary": f"상업 차트 기준(그루브 {ref_groove}%) 대비 리듬이 정박에 정직하게 머물러 있습니다. 미세한 스윙과 고스트 노트를 더하면 몸이 먼저 반응하는 트렌디한 바운스가 완성됩니다.",
        "text": f"{int(tempo)} BPM 템포에서 퍼커션 아티큘레이션({my_dance}%)이 레퍼런스({ref_groove}%) 대비 {abs(groove_vs_ref)}%p 낮게 측정되었습니다.",
        "pro_prescription": {
            "step1": "벨로시티 그루브: 16분음표 하이햇·셰이커에 강약 편차(70~118)와 6~10% 스윙(Swing) 적용",
            "step2": f"고스트 노트 배치: 메인 스네어 직전 1/16 박자({sc_release_ms}ms 앞)에 고스트 림샷을 넣어 당김음 강화",
            "step3": "베이스 포켓 조정: 베이스 노트를 드럼 킥보다 5~8ms 뒤에 배치(Lay-back)해 쫀득한 포켓감 형성"
        }
    }))

    # [M12] 초저역(Sub-bass) 과다 점유 (sub_bass_excess)
    sev_sub = (sub_pct - 26.5) * 2.2
    modules.append((sev_sub, {
        "module_id": "M12_SUB_EXCESS",
        "category": f"🔊 808/서브베이스 초저역({kick_hz}Hz 이하 {sub_pct}%) 헤드룸 제어",
        "status": "warning",
        "delta_badge": f"초저역(20~90Hz) 비중 {sub_pct}% (권장 14~25%)",
        "expected_gain": "+4.0%p",
        "ar_summary": (
            "초저역 에너지가 리미터의 헤드룸을 독식하고 있어 정작 메인 리드와 중역대 타격감이 손해를 보고 있습니다. 보이지 않는 초저역 군살만 정리해도 단단하고 큰 음압을 얻을 수 있습니다."
            if is_instrumental
            else "초저역 에너지가 리미터의 헤드룸을 독식하고 있어 정작 보컬과 중역대 음압이 손해를 보고 있습니다. 보이지 않는 초저역 군살만 정리해도 단단하고 큰 음압을 얻을 수 있습니다."
        ),
        "text": f"20~90Hz 서브 대역이 전체 에너지의 {sub_pct}%를 차지해 마스터 리미터가 조기 작동(Pumping)하고 있습니다.",
        "pro_prescription": {
            "step1": f"서브 타이트닝: 32Hz 이하 초저역을 24dB/oct 하이패스 필터로 컷하고 {kick_hz}Hz 서스테인 길이를 {sc_release_ms * 2}ms 이내로 단축",
            "step2": "배음 새추레이션: 50Hz 원음 레벨을 -2.0dB 줄이는 대신 110~180Hz 2·3차 배음을 살려 모바일 가청성 확보",
            "step3": "모노 호환성: 120Hz 이하 저역은 스테레오 이미지 플러그인으로 100% Mono 고정"
        }
    }))

    # [M13] 고역 공기감(Air) 부족 및 고음역 답답함 (air_deficiency)
    sev_air = (5.5 - air_pct) * 3.0 if acoust < 0.65 else -8.0
    modules.append((sev_air, {
        "module_id": "M13_AIR_DEFICIENCY",
        "category": f"✨ 초고역 공기감(10kHz+ Air {air_pct}%) & 윤기 보강",
        "status": "warning",
        "delta_badge": f"고역 Air 비중 {air_pct}% (권장 6.0~14%)",
        "expected_gain": "+3.8%p",
        "ar_summary": (
            "심벌·하이햇과 리드 신스의 반짝이는 고역 윤기(Air)가 부족해 막이 한 겹 씌워진 듯 들립니다. 10kHz 이상 공기감을 살짝 열어주면 메이저 스튜디오 특유의 개방감이 살아납니다."
            if is_instrumental
            else "보컬 숨소리와 심벌의 반짝이는 고역 윤기(Air)가 부족해 막이 한 겹 씌워진 듯 들립니다. 10kHz 이상 공기감을 살짝 열어주면 메이저 스튜디오 특유의 개방감이 살아납니다."
        ),
        "text": (
            f"4.8kHz 이상 고역 에너지 비율이 {air_pct}%로 낮아 리드 악기와 공간계 배음이 어둡게 감쇄되어 있습니다."
            if is_instrumental
            else f"4.8kHz 이상 고역 에너지 비율이 {air_pct}%로 낮아 보컬 브레스와 공간계 배음이 어둡게 감쇄되어 있습니다."
        ),
        "pro_prescription": {
            "step1": f"엑사이터/하이쉘프: {'리드 버스 및 ' if is_instrumental else '보컬 및 '}마스터 Side 채널 11kHz 대역을 Pultec 스타일 EQ로 +2.0dB 부스트",
            "step2": f"고역 마스킹 해제: {mud_hz}Hz 중저역 공명을 -1.8dB 감쇄해 고역 배음이 자연스럽게 들리도록 유도",
            "step3": f"쉬머 레이어링: 후렴 리드/공간계에 {predelay_ms}ms 프리딜레이의 밝은 Plate 리버브를 8% 블렌딩"
        }
    }))

    # [M14] 초반 인트로(Intro) 이탈 주의 (intro_drag)
    sev_intro = (46.0 - intro_e) * 1.5 if (intro_e < 44 and verse_e < 58) else -8.0
    modules.append((sev_intro, {
        "module_id": "M14_INTRO_HOOK",
        "category": f"⏱️ 첫 5초 인트로 스킵 방지 & 시그니처 훅 배치 (Intro {intro_e}%)",
        "status": "warning",
        "delta_badge": f"Intro 에너지 {intro_e}% → Chorus {chorus_e}%",
        "expected_gain": "+4.4%p",
        "ar_summary": (
            f"스트리밍 리스너의 40%는 첫 7초 안에 스킵 여부를 결정합니다. 현재 인트로({intro_e}%)가 다소 차분하게 시작되므로, 초반 3초 안에 시그니처 리프나 임팩트 사운드를 던져주는 편곡이 유리합니다."
            if is_instrumental
            else f"스트리밍 리스너의 40%는 첫 7초 안에 스킵 여부를 결정합니다. 현재 인트로({intro_e}%)가 다소 차분하게 시작되므로, 초반 3초 안에 시그니처 사운드나 보컬 훅을 던져주는 편곡이 유리합니다."
        ),
        "text": f"도입부(Intro) 평균 에너지가 {intro_e}%로 낮아 플레이리스트 첫 재생 시 초반 주목도가 떨어질 수 있습니다.",
        "pro_prescription": {
            "step1": (
                "티저 훅(Teaser Hook) 배치: 메인 드롭 리프 1마디를 필터링해 0:00~0:04 인트로 최전방에 배치"
                if is_instrumental
                else "티저 훅(Teaser Hook) 배치: 후렴 킬링파트 보컬 1마디를 필터링해 0:00~0:04 인트로 최전방에 배치"
            ),
            "step2": f"라이저/임팩트 연출: Verse 진입 직전 {dotted_8th_ms}ms 리버스 리버브 테일로 긴장감 유도",
            "step3": (
                "인트로 길이 단축: 전주가 14초를 넘기지 않도록 4마디 이내에서 메인 리듬/테마 진입 권장"
                if is_instrumental
                else "인트로 길이 단축: 전주가 14초를 넘기지 않도록 4마디 이내에서 메인 보컬 진입 권장"
            ),
        }
    }))

    # [M16] True Peak 인터샘플 클리핑 위험 (pro_dsp 연동)
    sev_tp = (3.0 + tp_db * 6.5) if tp_db > 0.1 else -10.0
    modules.append((sev_tp, {
        "module_id": "M16_TRUE_PEAK_CLIP",
        "category": f"⚡ True Peak({tp_db:+.1f}dBTP) 인터샘플 클리핑 방지 & 스트리밍 헤드룸 확보",
        "status": "warning",
        "delta_badge": f"True Peak {tp_db:+.2f}dBTP (권장 -1.0dBTP 이하) · 통합 {lufs_val} LUFS",
        "expected_gain": "+3.7%p",
        "ar_summary": f"현재 최대 피크가 {tp_db:+.2f}dBTP로 0dBTP를 초과해 스포티파이·유튜브 AAC/Opus 인코딩 변환 시 고역이 찢어지거나 거친 디지털 왜곡(AI/리미터 클리핑)이 발생할 수 있습니다.",
        "text": f"4x 오버샘플링 계측 결과 True Peak가 {tp_db:+.2f}dBTP로 스트리밍 안전 실링(-1.0dBTP)을 초과했습니다.",
        "pro_prescription": {
            "step1": "리미터 실링(Ceiling) 재설정: 마스터 리미터 Out Ceiling을 -1.0dBTP로 고정하고 Oversampling(4x) 활성화",
            "step2": f"순간 피크 정리: 스네어·하이햇 버스 피크만 소프트 클리퍼로 1.2dB 눌러 통합 음압({lufs_val} LUFS) 손실 없이 피크 제어",
            "step3": "코덱 모니터링: -1.0dBTP 출력 후 AAC/MP3 프리뷰로 고역 왜곡 여부 최종 점검"
        }
    }))

    # [M17] 120Hz 이하 저역 스테레오 위상 번짐 / 모노 호환성 저하 (pro_dsp 연동)
    sev_lphase = max(
        (low_120_side - 15.0) * 1.4,
        (0.70 - low_120_corr) * 35.0,
        (0.25 - phase_corr) * 40.0,
    )
    if low_120_side <= 15.0 and low_120_corr >= 0.70 and phase_corr >= 0.25:
        sev_lphase = -10.0
    modules.append((sev_lphase, {
        "module_id": "M17_LOW_MONO_PHASE",
        "category": f"🧭 120Hz 이하 저역 위상 정리 & 모노 호환성 보강 (Side {low_120_side}%)",
        "status": "warning",
        "delta_badge": f"저역 Side 비중 {low_120_side}% · 저역 상관계수 {low_120_corr:.2f} (권장 ≥0.75)",
        "expected_gain": "+4.2%p",
        "ar_summary": "120Hz 이하 저역이 좌우로 퍼져 있어 클럽 PA나 스마트폰 모노 스피커에서 재생할 때 킥과 베이스 힘이 얇아지거나 위상 상쇄가 일어날 수 있습니다.",
        "text": f"120Hz 이하 저역 Side 에너지({low_120_side}%) 및 위상 상관계수({low_120_corr:.2f})가 불안정해 저역 펀치가 분산되고 있습니다.",
        "pro_prescription": {
            "step1": "Bass Mono 고정: 마스터 M/S EQ 또는 Imager로 110~120Hz 이하 Side 성분을 100% Mono(컷) 처리",
            "step2": f"저역 코러스/리버브 제거: 베이스·킥({kick_hz}Hz)에 걸린 스테레오 코러스·리버브의 150Hz 이하를 하이패스 컷",
            "step3": f"위상 정렬: 전체 M/S 상관계수({phase_corr:.2f})를 0.45~0.85 범위로 안정화해 모노 재생 시 펀치 유지"
        }
    }))

    # [M15] 상업 차트 스펙트럼 & 기승전결 밸런스 우수 (최종 등급 final_score와 1:1 동기화)
    if final_score >= 76.0:
        sev_good_spec = 99.0
    elif final_score >= 54.0:
        sev_good_spec = 4.5
    else:
        sev_good_spec = -10.0

    modules.append((sev_good_spec, {
        "module_id": "M15_CHART_READY_STRENGTH",
        "category": (
            f"✅ 인스트루멘탈 마스터 스펙 & {key_name} 사운드 밸런스 양호"
            if is_instrumental
            else f"✅ 상업 차트 표준 스펙트럼 & {key_name} 마스터 완성도 양호"
        ),
        "status": "good",
        "delta_badge": (
            f"저역 {low_sum}% · 리드 대역 {presence_pct}% · Crest {crest_db}dB"
            if is_instrumental
            else f"저역 {low_sum}% · 보컬 존재감 {presence_pct}% · Crest {crest_db}dB"
        ),
        "expected_gain": "최상 유지 (+2.0%p 디테일 여지)",
        "ar_summary": (
            f"보컬이 없는 인스트루멘탈 트랙 기준, 반주 밀도·주파수 밸런스·{int(tempo)}BPM 그루브가 상업 트랙 수준에 안정적으로 들어와 있습니다."
            if is_instrumental
            else f"사운드 밀도, 주파수 밸런스, {int(tempo)}BPM 그루브가 상업 차트 기준선에 안정적으로 들어와 있습니다. 15초 숏폼 구간을 중심으로 즉시 프로모션이 가능한 체급입니다."
        ),
        "text": "물리 스펙과 48kHz 청취 분석 결과, 전체 주파수 밸런스와 음압 정합도가 상업 발매 기준에 부합합니다.",
        "pro_prescription": {
            "step1": f"후렴 공간 디테일: 킬링파트 진입 시 {predelay_ms}ms 프리딜레이 리버브와 Side +1.0dB 오토메이션으로 입체감 극대화",
            "step2": f"저역 위상 최종 점검: {kick_hz}Hz 이하 서브 대역 모노 호환성 및 True Peak -1.0dBTP 안전 마진 유지",
            "step3": f"모바일 전달력 보존: {max(1800, harsh_hz - 500)}Hz 배음을 유지해 스마트폰 스피커에서도 {my_dance}% 그루브가 선명히 들리도록 고정"
        }
    }))

    # [M18] 인스트루멘탈(보컬 미검출) 전용 탑라인/포켓 & 마스터링 안내
    pocket_open = c_foc_db is None or float(c_foc_db) <= 8.5
    modules.append((-20.0, {
        "module_id": "M18_INSTRUMENTAL_POCKET",
        "category": (
            f"🎹 인스트루멘탈(보컬 미검출) · {'보컬 탑라인 진입 공간 양호' if pocket_open else '센터 1.2~4.2kHz 포켓 정리 권장'} ({lufs_val} LUFS)"
        ),
        "status": "tip",
        "delta_badge": f"포켓 대비 저역 {v_mud_db:+.1f}dB · True Peak {tp_db:+.1f}dBTP · {lufs_val} LUFS",
        "expected_gain": "인스트루멘탈 진단",
        "ar_summary": (
            f"보컬이 감지되지 않은 인스트루멘탈/비트 트랙입니다. {'센터 중역 포켓 여유가 있어 추후 보컬/랩을 얹기 좋은 구조입니다.' if pocket_open else '리드 악기가 센터 1.2~4.2kHz를 강하게 점유 중이라, 보컬을 추가할 경우 2~3dB 덕킹 공간 확보가 필요합니다.'}"
        ),
        "text": f"인스트루멘탈 기준 계측: 통합 음압 {lufs_val} LUFS, True Peak {tp_db:+.2f}dBTP, 120Hz 이하 Side {low_120_side}%.",
        "pro_prescription": {
            "step1": (
                f"보컬 추가 시: 1.2~4.2kHz 센터 대역에서 리드 신스/기타를 -1.8dB ~ -2.5dB 다이나믹 덕킹해 탑라인 자리 확보"
                if not pocket_open
                else f"보컬 추가 시: 현재 센터 포켓 여유가 양호하므로 리드 멜로디와 {boxy_hz}Hz 대역만 살짝 겹치지 않게 정리"
            ),
            "step2": f"단독 BGM/인스트 발매 시: {ref_loud}dB 기준 대비 음압({lufs_val} LUFS)과 True Peak({tp_db:+.2f}dBTP → -1.0dBTP) 정렬",
            "step3": f"저역·공간 점검: 120Hz 이하 Side({low_120_side}%) 모노 유지 및 15초 하이라이트 구간 전환 임팩트 강조"
        }
    }))

    # 심각도(severity) 순으로 정렬: 결함(sev >= 2.5)은 디테일 튜닝 이상으로 포착하고, 억지 경고 채우기는 방지
    modules.sort(key=lambda x: x[0], reverse=True)
    selected = []
    for sev, item in modules:
        if len(selected) >= 3:
            break
        if item["status"] == "good" and sev > 0.0:
            selected.append((sev, item))
        elif item["status"] != "good" and sev >= 2.5:
            selected.append((sev, item))

    if is_instrumental:
        non_good_count = sum(1 for _, it in selected if it.get("status") != "good")
        if non_good_count == 0:
            inst_item = next((it for _, it in modules if it.get("module_id") == "M18_INSTRUMENTAL_POCKET"), None)
            if inst_item is not None:
                if len(selected) >= 3:
                    selected = selected[:2] + [(3.2, inst_item)]
                else:
                    selected.append((3.2, inst_item))

    if not selected:
        selected.append(modules[0])

    feedback_list = []
    for rank_idx, (sev, item) in enumerate(selected[:3], start=1):
        if item["status"] == "good":
            prio = "합격 · CHART READY"
        elif item.get("module_id") == "M18_INSTRUMENTAL_POCKET":
            prio = "🎹 인스트루멘탈 · TOP-LINE GUIDE"
            item["status"] = "tip"
        elif final_score >= 76.0:
            # 76점 이상 상위권 트랙은 CRITICAL 빨간불 대신 디테일 튜닝으로 부드럽게 제안
            prio = "💡 디테일 튜닝 · 선택 제안"
            item["status"] = "tip"
        elif rank_idx == 1 and (sev >= 15.0 or (final_score < 54.0 and sev >= 9.5)):
            prio = "우선순위 1 · CRITICAL"
            item["status"] = "critical"
        elif sev >= 8.5 or (final_score < 54.0 and rank_idx == 1):
            prio = f"우선순위 {rank_idx} · HIGH"
            item["status"] = "warning"
        else:
            prio = "💡 디테일 튜닝 · 선택 제안"
            item["status"] = "tip"
        item["priority"] = prio
        item["ref_track"] = ref_title
        item["ref_delta_summary"] = ref_delta_str
        feedback_list.append(item)

    return feedback_list


@app.get("/")
def health_check():
    return {"status": "ok", "service": "KKIRI AI Sound Producer Dual-Brain v4.3 (Dynamic Sound Doctor)"}


@app.get("/api/chart-trends")
def get_chart_trends():
    ensure_monthly_chart_fresh()
    return {
        "status": "success",
        "updated_at": MONTHLY_CHART_DB.get("updated_at", "최신 차트 기준"),
        "chart_dna_targets": MONTHLY_CHART_DB.get("chart_dna_targets", DEFAULT_CHART_DNA),
        "charts": MONTHLY_CHART_DB.get("charts", {}),
    }


class _SafeFormatDict(dict):
    def __missing__(self, key):
        return f"{{{key}}}"


def build_doctor_qa_context(
    audio_feats: dict,
    detected_genre: str,
    chart_target: dict,
    feedback_list: list,
    similar_tracks: list,
    engine_a_score: float,
    engine_b_score: float,
    viral_hook: dict | None = None,
) -> dict:
    """DOCTOR_KB 기반 O(1) 선택지형 챗봇 컨텍스트(doctor_qa_context) 조립."""
    kb_benchmarks = DOCTOR_KB.get("genre_benchmarks", {})
    kb_defects = DOCTOR_KB.get("defect_modules", {})
    kb_playbooks = DOCTOR_KB.get("ar_playbooks", {})
    kb_tree = DOCTOR_KB.get("decision_tree", {})

    genre_key = (detected_genre or "default").lower()
    bench = kb_benchmarks.get(genre_key) or kb_benchmarks.get("default") or {}
    spec = audio_feats.get("spectral_profile", {})

    tempo = max(60.0, float(audio_feats.get("tempo", 120.0)))
    loudness = float(audio_feats.get("loudness", -8.5))
    target_lufs = float(bench.get("target_lufs", chart_target.get("loudness", -7.5)))
    lufs_delta = round(loudness - target_lufs, 1)
    gain_needed = round(max(0.5, target_lufs - loudness), 1)

    peak_freq = int(spec.get("mud_peak_hz", 235))
    harsh_hz = int(spec.get("harsh_peak_hz", 3350))
    sib_hz = int(spec.get("sibilance_peak_hz", 6800))
    kick_hz = int(spec.get("kick_fund_hz", 62))
    crest_db = round(float(spec.get("crest_factor_db", 9.5)), 1)
    stereo_w = int(spec.get("stereo_width_pct", 32))

    sc_release_ms = int(round((60000.0 / tempo) / 4.0))
    predelay_ms = int(round((60000.0 / tempo) / 8.0))
    dotted_8th_ms = int(round((60000.0 / tempo) * 0.75))

    top_ref = similar_tracks[0] if similar_tracks else None
    ref_song = f"{top_ref['title']} ({top_ref['artist']})" if top_ref else f"{genre_key.upper()} 차트 1위권 평균"
    top_fb = feedback_list[0] if feedback_list else {}
    top_issue_title = top_fb.get("category") or "사운드 밸런스 최적화"
    viral_label = (viral_hook or {}).get("label", "하이라이트 15초")

    variables = {
        "top_issue": top_issue_title,
        "peak_freq": peak_freq,
        "ref_song": ref_song,
        "ref_title": ref_song,
        "engine_a_score": round(float(engine_a_score), 1),
        "engine_b_score": round(float(engine_b_score), 1),
        "lufs_delta": lufs_delta,
        "stereo_width": stereo_w,
        "stereo_w": stereo_w,
        "genre_upper": genre_key.upper(),
        "sc_release_ms": sc_release_ms,
        "predelay_ms": predelay_ms,
        "dotted_8th_ms": dotted_8th_ms,
        "target_lufs": target_lufs,
        "current_lufs": round(loudness, 1),
        "gain_needed": gain_needed,
        "harsh_hz": harsh_hz,
        "sib_hz": sib_hz,
        "kick_hz": kick_hz,
        "crest_db": crest_db,
        "viral_label": viral_label,
        "tempo": int(round(tempo)),
        "energy": int(round(float(audio_feats.get("energy", 0.65)) * 100)),
        "groove": int(round(float(audio_feats.get("danceability", 0.65)) * 100)),
    }
    fmt_vars = _SafeFormatDict(variables)

    spotlight_issue = {
        "module_id": top_fb.get("module_id", "M15_CHART_READY_STRENGTH"),
        "title": top_issue_title,
        "one_line_summary": top_fb.get("ar_summary") or top_fb.get("text") or "상업 차트 기준에 맞춘 마스터링 밸런스 점검 결과입니다.",
        "expected_gain": top_fb.get("expected_gain", "+4.5%p"),
    }

    matched_defects = []
    for item in (feedback_list or [])[:3]:
        mod_id = item.get("module_id")
        mod_data = kb_defects.get(mod_id)
        if not mod_data:
            continue
        raw_presets = mod_data.get("daw_presets", {})
        formatted_presets = {
            daw_key: str(tmpl).format_map(fmt_vars)
            for daw_key, tmpl in raw_presets.items()
        }
        matched_defects.append({
            "module_id": mod_id,
            "title": mod_data.get("title", item.get("category", "")),
            "root_cause": str(mod_data.get("root_cause", "")).format_map(fmt_vars),
            "listening_impact": str(mod_data.get("listening_impact", "")).format_map(fmt_vars),
            "expected_gain": mod_data.get("expected_gain", item.get("expected_gain", "+4.0%p")),
            "daw_presets": formatted_presets,
        })

    if engine_a_score >= 72.0 and engine_b_score >= 72.0:
        pb_key = "both_high"
    elif engine_a_score - engine_b_score >= 8.0:
        pb_key = "high_a_low_b"
    elif engine_b_score - engine_a_score >= 8.0:
        pb_key = "low_a_high_b"
    else:
        pb_key = "both_low"

    raw_pb = kb_playbooks.get(pb_key, {})
    ar_strategy = {
        "playbook_id": pb_key,
        "title": raw_pb.get("title", ""),
        "diagnosis": str(raw_pb.get("diagnosis", "")).format_map(fmt_vars),
        "action_plan": [str(step).format_map(fmt_vars) for step in raw_pb.get("action_plan", [])],
        "promotion_tip": str(raw_pb.get("promotion_tip", "")).format_map(fmt_vars),
    }

    return {
        "spotlight_issue": spotlight_issue,
        "urgent_summary": spotlight_issue["one_line_summary"],
        "variables": variables,
        "matched_defects": matched_defects,
        "ar_strategy": ar_strategy,
        "decision_tree": kb_tree,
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
):
    _check_predict_quota(_get_client_ip(request))
    ensure_monthly_chart_fresh()
    suffix = os.path.splitext(file.filename or "audio.mp3")[1].lower() or ".mp3"
    if suffix not in _ALLOWED_AUDIO_EXTS:
        raise HTTPException(status_code=400, detail="지원하지 않는 파일 형식입니다. (.mp3, .wav, .m4a, .flac, .ogg, .aac만 가능)")

    total_bytes = 0
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            temp_path = tmp.name
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > _MAX_AUDIO_BYTES:
                    max_mb = _MAX_AUDIO_BYTES // (1024 * 1024)
                    raise HTTPException(status_code=413, detail=f"음원 파일 크기가 너무 큽니다. (최대 {max_mb}MB)")
                tmp.write(chunk)
        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="빈 파일은 분석할 수 없습니다.")

        # 1. 오리지널 Librosa 피처 추출 (단일 48kHz 로드 통합)
        audio_feats, timeline_sections, viral_hook, highlight_offset, y_clap_30s = extract_full_audio_features(
            temp_path, cache_master_clip=True
        )
        master_preview_id = audio_feats.pop("_master_preview_id", None)

        # 2. 우뇌(LAION-CLAP 48kHz 핵심 30초) 청각 분석 & Zero-Latency 자동 장르 감지
        clap_info = run_clap_and_genre_brain(temp_path, highlight_offset, genre, audio_feats, y_48k=y_clap_30s)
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
        targets_map = MONTHLY_CHART_DB.get("chart_dna_targets", DEFAULT_CHART_DNA)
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

        bearer = _extract_bearer_token(authorization)
        daily_reward = _DEEP_COACH_GUARD.reward_daily_analysis_shell(bearer) if bearer else None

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
                "chart_updated_at": MONTHLY_CHART_DB.get("updated_at", "최신 차트"),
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
        return res_payload
    except HTTPException:
        raise
    except Exception as e:
        print(f"[predict_hit] 분석 오류: {e}")
        raise HTTPException(status_code=500, detail="음원 분석 처리 중 오류가 발생했습니다. 파일 형식을 확인해 주세요.")
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


def _extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        return ""
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return ""


class GooglePlayVerifyRequest(BaseModel):
    product_id: str
    purchase_token: str
    price_amount_micros: int | None = None
    currency_code: str | None = None
    terms_version: str | None = None


@app.get("/api/billing/catalog")
async def get_billing_catalog():
    return _get_billing_catalog()


@app.post("/api/billing/google-play/verify")
async def verify_google_play_purchase_endpoint(
    payload: GooglePlayVerifyRequest,
    authorization: str | None = Header(default=None),
):
    bearer = _extract_bearer_token(authorization)
    return _verify_and_credit_google_play(
        bearer_token=bearer,
        product_id=payload.product_id,
        purchase_token=payload.purchase_token,
        price_amount_micros=payload.price_amount_micros,
        currency_code=payload.currency_code,
        terms_version=payload.terms_version,
    )


@app.get("/api/billing/history")
async def get_billing_history(
    limit: int = 20,
    authorization: str | None = Header(default=None),
):
    bearer = _extract_bearer_token(authorization)
    items = _fetch_billing_history(bearer_token=bearer, limit=limit)
    return {"status": "success", "items": items}


@app.post("/api/billing/google-play/sync-voided")
async def sync_google_play_voided_endpoint(
    max_results: int = 100,
    x_kkiri_admin_secret: str | None = Header(default=None, alias="X-KKIRI-Admin-Secret"),
):
    cfg = _load_billing_config()
    expected = str(cfg.get("billing_admin_secret") or "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="BILLING_ADMIN_SECRET is not configured")
    provided = (x_kkiri_admin_secret or "").strip()
    if not provided or not hmac.compare_digest(expected, provided):
        raise HTTPException(status_code=403, detail="Forbidden")
    return _sync_voided_purchases(max_results=max_results)


@app.post("/api/verify-title-shells")
async def verify_title_shells(authorization: str | None = Header(default=None)):
    bearer = _extract_bearer_token(authorization)
    wallet = _DEEP_COACH_GUARD.verify_user_and_balance(bearer, required_shells=_TITLE_SHELL_COST)
    return {"status": "ok", "tokens": wallet["tokens"]}


@app.post("/api/consume-title-shells")
async def consume_title_shells(authorization: str | None = Header(default=None)):
    bearer = _extract_bearer_token(authorization)
    _DEEP_COACH_GUARD.verify_user_and_balance(bearer, required_shells=_TITLE_SHELL_COST)
    deduct = _DEEP_COACH_GUARD.consume_user_shells(
        bearer,
        cost=_TITLE_SHELL_COST,
        feature="title_picker",
        meta={"cost": _TITLE_SHELL_COST},
    )
    return {
        "status": "success",
        "shells_spent": _TITLE_SHELL_COST,
        "tokens_remaining": deduct.get("tokens"),
    }


@app.post("/api/deep-coach")
async def deep_coach_endpoint(
    request: Request,
    file: UploadFile = File(...),
    daw_id: str = Form("universal"),
    lang: str = Form("ko"),
    detected_genre: str = Form("auto"),
    bpm: str = Form(""),
    key_name: str = Form(""),
    highlight_offset: str = Form(""),
    studio_metering_json: str = Form(""),
    spectral_profile_json: str = Form("{}"),
    is_instrumental: str = Form(""),
    authorization: str | None = Header(default=None),
):
    bearer = _extract_bearer_token(authorization)
    wallet = _DEEP_COACH_GUARD.verify_user_and_balance(bearer, required_shells=_DEEP_COACH_SHELL_COST)
    user_id = wallet["user_id"]

    _DEEP_COACH_GUARD.check_quota(_get_client_ip(request))
    if not _DEEP_COACH_GUARD.acquire_user_inflight(user_id):
        raise HTTPException(status_code=429, detail="이전 정밀 청음 코칭을 처리 중입니다. 잠시 후 다시 시도해 주세요.")

    suffix = os.path.splitext(file.filename or "audio.mp3")[1].lower() or ".mp3"
    if suffix not in _ALLOWED_AUDIO_EXTS:
        _DEEP_COACH_GUARD.release_user_inflight(user_id)
        raise HTTPException(status_code=400, detail="지원하지 않는 파일 형식입니다.")

    total_bytes = 0
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            temp_path = tmp.name
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > _MAX_AUDIO_BYTES:
                    max_mb = _MAX_AUDIO_BYTES // (1024 * 1024)
                    raise HTTPException(status_code=413, detail=f"음원 파일 크기가 너무 큽니다. (최대 {max_mb}MB)")
                tmp.write(chunk)
        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="빈 파일은 분석할 수 없습니다.")

        parsed_metering = None
        if studio_metering_json:
            try:
                cand_m = json.loads(studio_metering_json)
                if isinstance(cand_m, dict) and "loudness_standard" in cand_m:
                    parsed_metering = cand_m
            except Exception:
                parsed_metering = None

        parsed_hl = None
        if highlight_offset != "":
            try:
                hl_cand = float(highlight_offset)
                if hl_cand >= 0.0:
                    parsed_hl = hl_cand
            except Exception:
                parsed_hl = None

        try:
            spec_prof = json.loads(spectral_profile_json) if spectral_profile_json else {}
        except Exception:
            spec_prof = {}

        if parsed_metering is not None and parsed_hl is not None:
            metering = parsed_metering
            hl_offset = parsed_hl
            bpm_val = float(bpm) if bpm else None
            key_val = key_name or None
        else:
            audio_feats, _, _, hl_offset, _ = extract_full_audio_features(temp_path)
            metering = audio_feats.get("studio_metering") or {}
            bpm_val = float(bpm) if bpm else audio_feats.get("tempo")
            key_val = key_name or audio_feats.get("key_name")
            if not spec_prof:
                spec_prof = audio_feats.get("spectral_profile") or {}

        mp3_bytes, clip_dur = slice_highlight_mp3_bytes(
            source_audio_path=temp_path,
            highlight_offset=hl_offset,
            clip_seconds=36.0,
        )

        context_info = {
            "file_name": file.filename or "Untitled Track",
            "detected_genre": detected_genre,
            "bpm": bpm_val,
            "key_name": key_val,
            "is_instrumental": str(is_instrumental).strip().lower() in {"1", "true", "yes"},
            "spectral_profile": spec_prof if isinstance(spec_prof, dict) else {},
        }

        coach_res = generate_deep_audio_coaching(
            mp3_bytes=mp3_bytes,
            clip_dur=clip_dur,
            highlight_offset=hl_offset,
            metering=metering,
            context_info=context_info,
            daw_id=daw_id,
            lang=lang,
        )

        deduct = _DEEP_COACH_GUARD.consume_user_shells(
            bearer,
            cost=_DEEP_COACH_SHELL_COST,
            feature="deep_coach",
            meta={"daw": daw_id, "lang": lang},
        )
        return {
            "status": "success",
            "file_name": file.filename,
            "highlight_offset": round(float(hl_offset), 2),
            "deep_coach": coach_res,
            "shells_spent": _DEEP_COACH_SHELL_COST,
            "tokens_remaining": deduct.get("tokens"),
        }
    except HTTPException:
        raise
    except Exception as e:
        print(f"[deep_coach] 코칭 오류: {e}")
        raise HTTPException(status_code=500, detail="AI 정밀 청음 코칭 처리 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.")
    finally:
        _DEEP_COACH_GUARD.release_user_inflight(user_id)
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


# =====================================================================
# ✨ KKIRI MASTER — 30초 무료 A/B 미리듣기 & 전곡 마스터링 다운로드 (🐚 5개)
# =====================================================================
def _check_master_preview_quota(ip: str):
    import time as _t
    max_calls = int(os.environ.get("MASTER_PREVIEW_LIMIT_10MIN", "30"))
    if max_calls <= 0:
        return
    now = _t.time()
    with _MASTER_PREVIEW_LOCK:
        recent = [ts for ts in _MASTER_PREVIEW_IP_LOG.get(ip, []) if now - ts < 600]
        if len(recent) >= max_calls:
            raise HTTPException(
                status_code=429,
                detail="무료 마스터링 미리듣기 요청이 잠시 집중되었습니다. 몇 분 후 다시 시도해 주세요.",
            )
        recent.append(now)
        _MASTER_PREVIEW_IP_LOG[ip] = recent
        if len(_MASTER_PREVIEW_IP_LOG) > 3000:
            for k in [k for k, v in _MASTER_PREVIEW_IP_LOG.items() if not v or now - v[-1] > 600]:
                _MASTER_PREVIEW_IP_LOG.pop(k, None)


@app.post("/api/master-preview")
async def master_preview_endpoint(
    request: Request,
    file: UploadFile | None = File(default=None),
    style: str = Form("balanced"),
    intensity: str = Form("standard"),
    highlight_offset: str = Form(""),
    preview_id: str = Form(""),
    skip_before: str = Form("0"),
):
    _check_master_preview_quota(_get_client_ip(request))
    style_norm = style.strip().lower() if style.strip().lower() in _MASTER_STYLES else "balanced"
    inten_norm = intensity.strip().lower() if intensity.strip().lower() in _MASTER_INTENSITIES else "standard"
    pid_clean = preview_id.strip()
    skip_b = skip_before.strip() == "1"

    if pid_clean and file is None:
        async with _MASTER_CONCURRENCY_SEM:
            cached_preview = await asyncio.to_thread(
                render_master_preview_from_cache,
                pid_clean,
                style_norm,
                inten_norm,
                skip_b,
            )
        if cached_preview is None:
            raise HTTPException(status_code=404, detail="PREVIEW_CACHE_EXPIRED")
        return {
            "status": "success",
            "style": style_norm,
            "intensity": inten_norm,
            **cached_preview,
        }

    if file is None:
        raise HTTPException(status_code=400, detail="마스터링할 음원 파일을 업로드해 주세요.")

    suffix = os.path.splitext(file.filename or "audio.mp3")[1].lower() or ".mp3"
    if suffix not in _ALLOWED_AUDIO_EXTS:
        raise HTTPException(status_code=400, detail="지원하지 않는 오디오 파일 형식입니다.")

    parsed_hl = None
    if highlight_offset != "":
        try:
            hl_val = float(highlight_offset)
            if hl_val >= 0.0:
                parsed_hl = hl_val
        except Exception:
            parsed_hl = None

    total_bytes = 0
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            temp_path = tmp.name
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > _MAX_AUDIO_BYTES:
                    max_mb = _MAX_AUDIO_BYTES // (1024 * 1024)
                    raise HTTPException(status_code=413, detail=f"음원 파일 크기가 너무 큽니다. (최대 {max_mb}MB)")
                tmp.write(chunk)
        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="빈 파일은 마스터링할 수 없습니다.")

        async with _MASTER_CONCURRENCY_SEM:
            preview = await asyncio.to_thread(
                render_master_preview,
                temp_path,
                style_norm,
                inten_norm,
                parsed_hl,
                30.0,
            )

        return {
            "status": "success",
            "file_name": file.filename or "track.mp3",
            "style": style_norm,
            "intensity": inten_norm,
            **preview,
        }
    except HTTPException:
        raise
    except Exception as e:
        print(f"[master_preview] 마스터링 미리듣기 오류: {e}")
        raise HTTPException(status_code=500, detail="마스터링 미리듣기 처리 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.")
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


@app.post("/api/master-full")
async def master_full_endpoint(
    request: Request,
    file: UploadFile = File(...),
    style: str = Form("balanced"),
    intensity: str = Form("standard"),
    output_format: str = Form("mp3"),
    authorization: str | None = Header(default=None),
):
    fmt_norm = "wav" if str(output_format).strip().lower() == "wav" else "mp3"
    master_cost = _MASTER_WAV_SHELL_COST if fmt_norm == "wav" else _MASTER_MP3_SHELL_COST

    bearer = _extract_bearer_token(authorization)
    wallet = _DEEP_COACH_GUARD.verify_user_and_balance(bearer, required_shells=master_cost)
    user_id = wallet["user_id"]

    _DEEP_COACH_GUARD.check_quota(_get_client_ip(request))
    if not _DEEP_COACH_GUARD.acquire_user_inflight(user_id):
        raise HTTPException(status_code=429, detail="이전 마스터링/분석 작업을 처리 중입니다. 잠시 후 다시 시도해 주세요.")

    style_norm = style.strip().lower() if style.strip().lower() in _MASTER_STYLES else "balanced"
    inten_norm = intensity.strip().lower() if intensity.strip().lower() in _MASTER_INTENSITIES else "standard"

    suffix = os.path.splitext(file.filename or "audio.mp3")[1].lower() or ".mp3"
    if suffix not in _ALLOWED_AUDIO_EXTS:
        _DEEP_COACH_GUARD.release_user_inflight(user_id)
        raise HTTPException(status_code=400, detail="지원하지 않는 오디오 파일 형식입니다.")

    total_bytes = 0
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            temp_path = tmp.name
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > _MAX_AUDIO_BYTES:
                    max_mb = _MAX_AUDIO_BYTES // (1024 * 1024)
                    raise HTTPException(status_code=413, detail=f"음원 파일 크기가 너무 큽니다. (최대 {max_mb}MB)")
                tmp.write(chunk)
        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="빈 파일은 마스터링할 수 없습니다.")

        async with _MASTER_CONCURRENCY_SEM:
            audio_bytes, media_type, ext, metrics = await asyncio.to_thread(
                render_master_full,
                temp_path,
                style_norm,
                inten_norm,
                fmt_norm,
            )

        deduct = _DEEP_COACH_GUARD.consume_user_shells(
            bearer,
            cost=master_cost,
            feature=f"master_{fmt_norm}",
            meta={"style": style_norm, "intensity": inten_norm, "format": fmt_norm},
        )
        tokens_rem = deduct.get("tokens")

        import base64 as _m_b64
        import re as _m_re
        import urllib.parse as _m_urlparse

        raw_stem = os.path.splitext(os.path.basename(file.filename or "track"))[0]
        safe_ascii = _m_re.sub(r"[^A-Za-z0-9._-]+", "_", raw_stem).strip("_") or "kkiri_track"
        dl_name_ascii = f"{safe_ascii}_KKIRI_MASTER_{style_norm}.{ext}"
        dl_name_utf8 = _m_urlparse.quote(f"{raw_stem}_KKIRI_MASTER_{style_norm}.{ext}")
        metrics_b64 = _m_b64.b64encode(json.dumps(metrics, ensure_ascii=False).encode("utf-8")).decode("ascii")

        headers = {
            "Content-Disposition": f'attachment; filename="{dl_name_ascii}"; filename*=UTF-8\'\'{dl_name_utf8}',
            "X-KKIRI-Master-Metrics": metrics_b64,
            "X-KKIRI-Shells-Spent": str(master_cost),
            "X-KKIRI-Tokens-Remaining": "" if tokens_rem is None else str(tokens_rem),
            "Cache-Control": "no-store",
        }
        return Response(content=audio_bytes, media_type=media_type, headers=headers)
    except HTTPException:
        raise
    except Exception as e:
        print(f"[master_full] 전곡 마스터링 오류: {e}")
        raise HTTPException(status_code=500, detail="전곡 마스터링 처리 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.")
    finally:
        _DEEP_COACH_GUARD.release_user_inflight(user_id)
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


# =====================================================================
# 🎨 AI 빅데이터 앨범 커버 스튜디오 (BM2) - POST /api/generate-cover
# =====================================================================
import base64 as _b64
import html as _html
import re as _re
import urllib.parse as _urlparse
import urllib.request as _urlreq
from concurrent.futures import ThreadPoolExecutor as _TPE

_COVER_GENRES = {"k-pop", "pop", "hip-hop", "r-n-b", "indie-pop", "edm", "rock", "acoustic", "singer-songwriter"}

_ART_STYLES = {
    "y2k_chrome": "glossy 3D chrome Y2K aesthetic, liquid metal shapes, iridescent reflections, high saturation",
    "analog_film": "analog 35mm film photography, natural grain, soft halation, candid realistic photo",
    "emotional_anime": "emotional anime-style illustration, painterly sky, soft cel shading, cinematic atmosphere",
    "minimal_typo": "minimalist graphic design, single object, vast negative space, bold clean composition",
    "dark_cyberpunk": "dark cyberpunk, neon signage, wet streets, deep shadows, cyan and magenta glow",
}

_STYLE_LABELS = {
    "y2k_chrome": "고채도 Y2K 크롬 + 네온 블루 포인트",
    "analog_film": "아날로그 필름 실사 + 웜 그레인",
    "emotional_anime": "감성 일러스트 + 파스텔 하늘",
    "minimal_typo": "미니멀 타이포 + 여백 구도",
    "dark_cyberpunk": "다크 사이버펑크 + 네온 글로우",
}

# 안전 필터: 실존 아티스트명 / 선정적·폭력적 단어 사전 치환
_ARTIST_BLOCKLIST = [
    "bts", "blackpink", "newjeans", "aespa", "ive", "twice", "iu", "taylor swift", "drake", "beyonce",
    "the weeknd", "billie eilish", "dua lipa", "ariana grande", "bruno mars", "ed sheeran", "justin bieber",
    "방탄소년단", "블랙핑크", "뉴진스", "에스파", "아이브", "트와이스", "아이유", "지드래곤", "싸이", "테일러 스위프트",
]
_UNSAFE_WORDS = {
    "nude": "silhouette", "naked": "silhouette", "sex": "romance", "sexy": "elegant", "porn": "art",
    "blood": "red light", "gore": "dark mood", "kill": "fade", "gun": "object", "weapon": "object",
    "suicide": "melancholy", "drug": "haze", "violence": "tension", "corpse": "shadow",
    "누드": "실루엣", "나체": "실루엣", "섹시": "우아한", "야한": "우아한", "살인": "긴장감",
    "마약": "안개", "자살": "우수", "시체": "그림자", "폭력": "긴장감",
}
_KO_EN_HINTS = {
    "비오는": "rainy", "비 오는": "rainy", "새벽": "dawn", "서울": "Seoul", "네온사인": "neon signs", "네온": "neon",
    "밤하늘": "night sky", "몽환": "dreamy", "빈티지": "vintage", "필름": "film", "크롬": "chrome",
    "미니멀": "minimal", "오브제": "object", "바다": "ocean", "도시": "city", "꽃": "flowers", "하늘": "sky",
    "달": "moon", "별": "stars", "거리": "street", "자동차": "car", "여름": "summer", "겨울": "winter",
}


def _sanitize_text(text: str) -> str:
    t = (text or "").strip()[:200]
    for name in _ARTIST_BLOCKLIST:
        pat = (r"\b" + _re.escape(name) + r"\b") if name.isascii() else _re.escape(name)
        t = _re.sub(pat, "famous artist", t, flags=_re.IGNORECASE)
    for bad, good in _UNSAFE_WORDS.items():
        if _re.fullmatch(r"[A-Za-z ]+", bad):
            t = _re.sub(r"\b" + _re.escape(bad) + r"\b", good, t, flags=_re.IGNORECASE)
        else:
            t = t.replace(bad, good)
    for ko, en in _KO_EN_HINTS.items():
        t = t.replace(ko, en)
    t = _re.sub(r"[#]", " ", t)
    return _re.sub(r"\s+", " ", t).strip()


_COVER_TRENDS = {"global": {}, "kr": {}, "meta": {"total_rows": 0, "kr_rows": 0, "countries": 0}}


def _load_cover_trends():
    """backend/cover_trends.csv(15,824곡+)를 읽어 TF-IDF(상대 빈도 Lift) 기반 장르 고유 시그니처 컬러 및 국내/글로벌 마켓 통계 생성."""
    import csv
    import colorsys as _cs
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cover_trends.csv")
    if not os.path.isfile(path):
        return
    try:
        rows = []
        countries = set()
        with open(path, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                rows.append(row)
                if row.get("country"):
                    countries.add(row["country"])

        def _compute_scope(filter_kr: bool):
            acc = {}
            global_bins = {}
            global_color_mass = 0.0
            for row in rows:
                cc = row.get("country", "us")
                is_kr_focused = (cc in ("kr", "jp")) or (row.get("genre") == "k-pop")
                if filter_kr and not is_kr_focused:
                    continue
                w_row = 3.0 if (filter_kr and cc == "kr") else (2.0 if (filter_kr and row.get("genre") == "k-pop") else (1.8 if cc == "kr" else 1.0))
                g = acc.setdefault(row["genre"], {"n": 0, "w": 0.0, "b": 0.0, "s": 0.0, "neutral": 0.0, "bins": {}, "color_mass": 0.0})
                g["n"] += 1
                g["w"] += w_row
                g["b"] += float(row.get("brightness") or 0.5) * w_row
                g["s"] += float(row.get("saturation") or 0.35) * w_row
                for i in (1, 2, 3):
                    hx = row.get(f"color{i}", "")
                    share = float(row.get(f"share{i}") or 0) * w_row
                    if len(hx) == 7 and share > 0:
                        r, gg, b = int(hx[1:3], 16), int(hx[3:5], 16), int(hx[5:7], 16)
                        _h, _s, _v = _cs.rgb_to_hsv(r / 255, gg / 255, b / 255)
                        if _s < 0.22 or _v < 0.16 or (_v > 0.90 and _s < 0.18):
                            g["neutral"] += share
                            continue
                        # 12색상환 × 2명도(Vivid / Deep) 버킷으로 정교하게 양자화
                        hue_bin = int(_h * 12) % 12
                        val_bin = 1 if _v >= 0.55 else 0
                        key = (hue_bin, val_bin)
                        bin_ = g["bins"].setdefault(key, [0.0, 0.0, 0.0, 0.0])
                        bin_[0] += share
                        bin_[1] += r * share
                        bin_[2] += gg * share
                        bin_[3] += b * share
                        g["color_mass"] += share
                        global_bins[key] = global_bins.get(key, 0.0) + share
                        global_color_mass += share

            out = {}
            for genre, g in acc.items():
                if g["w"] <= 0:
                    continue
                scored = []
                g_mass = max(g["color_mass"], 1e-6)
                tot_mass = max(global_color_mass, 1e-6)
                for key, t in g["bins"].items():
                    if t[0] <= 0:
                        continue
                    p_g = t[0] / g_mass
                    p_all = global_bins.get(key, t[0]) / tot_mass
                    # TF-IDF Lift: 해당 장르에서 유독 두드러지는 시그니처 컬러 우선 선발
                    lift = (p_g / max(p_all, 1e-6)) ** 0.65 * (p_g ** 0.35)
                    hx_avg = "#%02x%02x%02x" % (int(t[1] / t[0]), int(t[2] / t[0]), int(t[3] / t[0]))
                    scored.append((lift, hx_avg, round(p_g, 3)))
                scored.sort(key=lambda x: -x[0])
                colors = [(hx, sh) for _, hx, sh in scored[:3]]
                out[genre] = {
                    "n": g["n"],
                    "brightness": round(g["b"] / g["w"], 3),
                    "saturation": round(g["s"] / g["w"], 3),
                    "neutral": round(g["neutral"] / (3 * g["w"]), 3),
                    "colors": colors,
                }
            return out

        _COVER_TRENDS["global"] = _compute_scope(filter_kr=False)
        _COVER_TRENDS["kr"] = _compute_scope(filter_kr=True)
        # 하위 호환: _COVER_TRENDS[genre] 직접 접근 시 global 통계 반환
        for k, v in _COVER_TRENDS["global"].items():
            _COVER_TRENDS[k] = v
        _COVER_TRENDS["meta"] = {
            "total_rows": len(rows),
            "kr_rows": sum(1 for r in rows if r.get("country") in ("kr", "jp") or r.get("genre") == "k-pop"),
            "countries": len(countries) or 21,
        }
    except Exception as e:
        print(f"[cover-trends] CSV 로드 실패: {e}")


def _color_name(hexcode: str) -> str:
    import colorsys
    r, g, b = int(hexcode[1:3], 16) / 255, int(hexcode[3:5], 16) / 255, int(hexcode[5:7], 16) / 255
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if v < 0.2:
        return "deep black"
    if s < 0.14:
        return "pure white" if v > 0.8 else "cool gray"
    d = h * 360
    names = [
        (15, "crimson red"), (42, "amber orange"), (68, "golden yellow"),
        (155, "emerald green"), (198, "cyber cyan"), (252, "electric blue"),
        (292, "neon purple"), (338, "magenta pink"), (361, "crimson red"),
    ]
    name = next(n for lim, n in names if d < lim)
    prefix = "pastel " if (v > 0.82 and s < 0.55) else ("deep " if v < 0.5 else "vivid ")
    return prefix + name


_load_cover_trends()


def _get_genre_trend(genre: str, market: str = "kr") -> dict:
    scope = _COVER_TRENDS.get("kr" if market == "kr" else "global", {})
    return scope.get(genre) or _COVER_TRENDS.get("global", {}).get(genre) or {}


def _chart_mood_keywords(genre: str, market: str = "kr") -> list:
    """사전 수집한 15,824곡 차트 커버 CSV 기반 시각 무드 키워드 (TF-IDF 시그니처 컬러 반영)."""
    t = _get_genre_trend(genre, market)
    if not t:
        return []
    kws = []
    if t.get("colors"):
        kws.append("signature chart cover palette: " + ", ".join(_color_name(c) for c, _ in t["colors"]))
    if t.get("neutral", 0) >= 0.35:
        kws.append("high-contrast neutral base with striking signature accent colors")
    kws.append("bright, airy lighting" if t["brightness"] >= 0.56 else ("dark, moody dramatic lighting" if t["brightness"] < 0.46 else "balanced cinematic lighting"))
    kws.append("highly saturated vivid colors" if t["saturation"] >= 0.36 else ("muted vintage desaturated colors" if t["saturation"] < 0.26 else "moderately saturated modern colors"))
    if market == "kr":
        kws.append("Korean streaming chart (Melon/Genie) trendy visual sensibility, clean focal point")
    else:
        kws.append("Global Billboard/Apple Music chart-topping cover aesthetic")
    return kws


_GENRE_BASE_MOOD = {
    "k-pop": "glossy pastel-to-neon palette, centered hero object, trendy idol-era album look",
    "pop": "vivid color blocking, clean centered composition, modern pop cover",
    "hip-hop": "high contrast, gritty street texture, bold off-center composition",
    "r-n-b": "moody warm light, soft shadows, intimate close framing",
    "indie-pop": "dreamy soft focus, muted pastels, handmade texture",
    "edm": "electric neon beams, kinetic light trails, dark background with glowing center",
    "rock": "raw grain, dramatic lighting, strong diagonal composition",
    "acoustic": "warm natural light, wood and fabric textures, calm still life",
    "singer-songwriter": "quiet intimate scene, soft window light, film-like melancholy",
}


def _palette_from_dna(genre: str, valence: float, energy: float, acousticness: float, art_style: str) -> dict:
    """오디오 DNA → 색채 팔레트/질감/구도."""
    if valence >= 0.65:
        hue_words, colors = "warm sunny", ["#ffd166", "#ff7aa8", "#7cf2ff"]
    elif valence >= 0.4:
        hue_words, colors = "balanced twilight", ["#a78bfa", "#38bdf8", "#f9a8d4"]
    else:
        hue_words, colors = "cool melancholic", ["#1e3a8a", "#6d28d9", "#0ea5e9"]
    if energy >= 0.7:
        sat, comp = "highly saturated, high contrast", "dynamic diagonal composition, motion"
    elif energy >= 0.45:
        sat, comp = "moderately saturated", "balanced centered composition"
    else:
        sat, comp = "desaturated, soft", "calm minimal composition with generous negative space"
    if acousticness >= 0.55:
        texture = "organic paper and film grain texture"
    elif acousticness >= 0.25:
        texture = "mixed soft grain and subtle gloss"
    else:
        texture = "clean digital gloss, sharp reflections"
    if art_style == "y2k_chrome":
        colors = ["#c7d2fe", "#38bdf8", "#e879f9"]
    elif art_style == "dark_cyberpunk":
        colors = ["#06b6d4", "#d946ef", "#0f172a"]
    elif art_style == "analog_film":
        colors = ["#f59e0b", "#b45309", "#78716c"]
    elif art_style == "minimal_typo":
        colors = ["#f4f4f5", "#18181b", colors[0]]
    return {"hue": hue_words, "sat": sat, "comp": comp, "texture": texture, "colors": colors}


def _build_prompts(genre, valence, energy, acousticness, tempo, user_prompt, art_style, title, artist, typography, market="kr"):
    pal = _palette_from_dna(genre, valence, energy, acousticness, art_style)
    trend = _get_genre_trend(genre, market)
    sig_colors = [c for c, _ in trend.get("colors", [])]
    if sig_colors:
        pal["signature_colors"] = sig_colors
        pal["colors"] = [sig_colors[0], pal["colors"][1], sig_colors[1] if len(sig_colors) > 1 else pal["colors"][2]]
    base_mood = _GENRE_BASE_MOOD.get(genre, _GENRE_BASE_MOOD["pop"])
    chart_kws = _chart_mood_keywords(genre, market)
    safe_user = _sanitize_text(user_prompt)
    style_desc = _ART_STYLES.get(art_style, _ART_STYLES["y2k_chrome"])
    safe_title = _sanitize_text(title)[:40]
    safe_artist = _sanitize_text(artist)[:30]
    if typography and safe_title:
        typo = f'The ONLY text on the cover is exactly "{safe_title}"'
        if safe_artist:
            typo += f' with a smaller line "{safe_artist}"'
        typo += ", spelled exactly, in clean legible typography. Do not add any other words, subtitles or invented text."
    else:
        typo = "Absolutely no text, no letters, no logos, no watermark."
    tail = ("Square 1:1 commercial music album cover, ultra high resolution, professional. "
            "Full-bleed artwork filling the entire canvas edge to edge, no borders, no frames, no inner boxes. " + typo)
    a = (f"Album cover, {base_mood}, {', '.join(chart_kws)}, {pal['hue']} palette, {pal['sat']}. "
         f"Trending chart-topping {genre} cover aesthetic. {tail}")
    b = (f"Artistic album artwork, {pal['hue']} color mood, {pal['sat']}, {pal['texture']}, {pal['comp']}, "
         f"emotional and evocative, fine-art feeling, tempo feel {int(tempo)} BPM. {tail}")
    c = (f"Album cover featuring {safe_user or 'an iconic symbolic object'}, {style_desc}, "
         f"{pal['hue']} palette, {pal['texture']}, bold and striking. {tail}")
    return pal, [
        {"id": "A", "label": "시안 A · 차트 트렌드형", "prompt": a},
        {"id": "B", "label": "시안 B · 감성·아트워크형", "prompt": b},
        {"id": "C", "label": "시안 C · 유저 커스텀 집중형", "prompt": c},
    ]


def _mock_cover_svg(variant_id: str, colors: list, genre: str, valence: float, energy: float,
                    art_style: str, title: str, artist: str, typography: bool, seed: int) -> str:
    """API 키가 없을 때 사용하는 고퀄리티 샘플 앨범 아트(SVG data URI). 1:1, 1024x1024."""
    import random
    rnd = random.Random(seed + ord(variant_id))
    c1, c2, c3 = colors[0], colors[1], colors[2]
    if variant_id == "B":
        c1, c2, c3 = c2, c3, c1
    elif variant_id == "C":
        c1, c2, c3 = c3, c1, c2
    dark = art_style == "dark_cyberpunk" or valence < 0.4
    bg_a, bg_b = ("#05050a", c3) if dark else (c1, c2)
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">',
        '<defs>',
        f'<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{bg_a}"/><stop offset="1" stop-color="{bg_b}"/></linearGradient>',
        f'<radialGradient id="orb" cx="0.35" cy="0.3" r="0.8"><stop offset="0" stop-color="#ffffff"/><stop offset="0.35" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></radialGradient>',
        f'<linearGradient id="chrome" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="0.45" stop-color="{c1}"/><stop offset="0.5" stop-color="#1e1b4b"/><stop offset="1" stop-color="{c2}"/></linearGradient>',
        '<filter id="blur"><feGaussianBlur stdDeviation="60"/></filter>',
        '<filter id="grain"><feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2"/><feColorMatrix values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 0.09 0"/></filter>',
        '</defs>',
        '<rect width="1024" height="1024" fill="url(#bg)"/>',
    ]
    for _ in range(5):
        parts.append(f'<circle cx="{rnd.randint(100, 924)}" cy="{rnd.randint(100, 924)}" r="{rnd.randint(140, 300)}" fill="{rnd.choice([c1, c2, c3])}" opacity="0.45" filter="url(#blur)"/>')
    cx, cy = 512, 470
    if art_style == "y2k_chrome" or variant_id == "A":
        parts.append(f'<ellipse cx="{cx}" cy="{cy}" rx="300" ry="300" fill="url(#chrome)" opacity="0.95"/>')
        parts.append(f'<ellipse cx="{cx - 80}" cy="{cy - 120}" rx="120" ry="60" fill="#fff" opacity="0.55" transform="rotate(-25 {cx - 80} {cy - 120})"/>')
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="360" fill="none" stroke="{c1}" stroke-width="6" opacity="0.8"/>')
    elif art_style == "dark_cyberpunk":
        for i in range(9):
            x = 90 + i * 100
            h = rnd.randint(260, 700)
            parts.append(f'<rect x="{x}" y="{1024 - h}" width="76" height="{h}" fill="#0b0b16" stroke="{rnd.choice([c1, c2])}" stroke-width="3"/>')
        parts.append(f'<circle cx="{cx}" cy="300" r="150" fill="url(#orb)" opacity="0.9"/>')
    elif art_style == "minimal_typo":
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="170" fill="{c3}"/>')
        parts.append(f'<rect x="170" y="760" width="684" height="6" fill="{c3}"/>')
    elif art_style == "analog_film":
        parts.append(f'<circle cx="{cx}" cy="400" r="210" fill="url(#orb)" opacity="0.92"/>')
        parts.append(f'<rect x="0" y="720" width="1024" height="304" fill="#000" opacity="0.25"/>')
    else:
        parts.append(f'<path d="M0 700 Q 256 {520 + int(energy * -150)} 512 700 T 1024 700 L1024 1024 L0 1024Z" fill="{c2}" opacity="0.85"/>')
        parts.append(f'<circle cx="{cx}" cy="360" r="190" fill="url(#orb)"/>')
        for _ in range(26):
            parts.append(f'<circle cx="{rnd.randint(20, 1004)}" cy="{rnd.randint(20, 500)}" r="{rnd.randint(2, 5)}" fill="#fff" opacity="0.8"/>')
    for i in range(int(3 + energy * 6)):
        y = rnd.randint(40, 980)
        parts.append(f'<line x1="0" y1="{y}" x2="1024" y2="{y}" stroke="#fff" stroke-width="1" opacity="0.08"/>')
    parts.append('<rect width="1024" height="1024" filter="url(#grain)"/>')
    if typography:
        t = _html.escape((title or "UNTITLED")[:22].upper())
        ar = _html.escape((artist or "")[:28].upper())
        fill = "#ffffff" if (dark or art_style != "minimal_typo") else "#18181b"
        parts.append(f'<text x="80" y="880" font-family="Arial Black, Helvetica, sans-serif" font-size="96" font-weight="900" fill="{fill}" letter-spacing="4">{t}</text>')
        if ar:
            parts.append(f'<text x="84" y="940" font-family="Helvetica, Arial, sans-serif" font-size="38" fill="{fill}" opacity="0.8" letter-spacing="10">{ar}</text>')
    parts.append('</svg>')
    svg = "".join(parts)
    return "data:image/svg+xml;base64," + _b64.b64encode(svg.encode("utf-8")).decode("ascii")


def _http_json(url, payload, headers, timeout=45):
    req = _urlreq.Request(url, data=json.dumps(payload).encode("utf-8"),
                          headers={"Content-Type": "application/json", **headers}, method="POST")
    with _urlreq.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _encode_compact_image_uri(raw: bytes, fallback_mime: str = "image/png") -> str:
    """대용량 PNG(장당 ~2.4MB, 3장 합산 7MB+)로 인한 프록시/모바일 끊김 방지를 위해 고화질 JPEG로 경량화."""
    try:
        import io
        from PIL import Image
        with Image.open(io.BytesIO(raw)) as img:
            if img.mode != "RGB":
                img = img.convert("RGB")
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=90, optimize=True)
            return "data:image/jpeg;base64," + _b64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return f"data:{fallback_mime};base64," + _b64.b64encode(raw).decode("ascii")


def _download_as_data_uri(url: str, mime="image/png") -> str:
    with _urlreq.urlopen(url, timeout=60) as resp:
        raw = resp.read()
        mime = resp.headers.get_content_type() or mime
    return _encode_compact_image_uri(raw, mime)


def _resolve_image_provider():
    """(provider, api_key) 반환. 키가 없으면 (None, None) → Mock 모드."""
    provider = (os.environ.get("IMAGE_API_PROVIDER") or "").strip().lower()
    generic = os.environ.get("IMAGE_API_KEY", "").strip()
    env_keys = {
        "replicate": os.environ.get("REPLICATE_API_TOKEN", "").strip(),
        "google": (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip(),
        "openai": os.environ.get("OPENAI_API_KEY", "").strip(),
    }
    if not provider:
        for p in ("replicate", "google", "openai"):
            if env_keys[p]:
                provider = p
                break
    if provider not in env_keys:
        return None, None
    key = generic or env_keys[provider]
    return (provider, key) if key else (None, None)


def _generate_real_image(provider: str, key: str, prompt: str) -> str:
    if provider == "replicate":
        model = os.environ.get("REPLICATE_MODEL", "black-forest-labs/flux-schnell")
        data = _http_json(
            f"https://api.replicate.com/v1/models/{model}/predictions",
            {"input": {"prompt": prompt, "aspect_ratio": "1:1", "output_format": "png", "num_outputs": 1}},
            {"Authorization": f"Bearer {key}", "Prefer": "wait"},
        )
        out = data.get("output")
        if not out and data.get("urls", {}).get("get"):
            import time
            for _ in range(40):
                time.sleep(2)
                req = _urlreq.Request(data["urls"]["get"], headers={"Authorization": f"Bearer {key}"})
                with _urlreq.urlopen(req, timeout=30) as r:
                    data = json.loads(r.read().decode("utf-8"))
                if data.get("status") in ("succeeded", "failed", "canceled"):
                    out = data.get("output")
                    break
        if isinstance(out, list):
            out = out[0] if out else None
        if not out:
            raise RuntimeError("replicate: empty output")
        return _download_as_data_uri(out)
    if provider == "google":
        model = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")
        data = _http_json(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            {"contents": [{"parts": [{"text": prompt}]}],
             "generationConfig": {"responseModalities": ["IMAGE"]}},
            {"x-goog-api-key": key},
        )
        for cand in data.get("candidates", []):
            for part in cand.get("content", {}).get("parts", []):
                inline = part.get("inlineData") or part.get("inline_data")
                if inline and inline.get("data"):
                    mime = inline.get("mimeType") or inline.get("mime_type") or "image/png"
                    return _encode_compact_image_uri(_b64.b64decode(inline["data"]), mime)
        raise RuntimeError("google: no image in response")
    if provider == "openai":
        data = _http_json(
            "https://api.openai.com/v1/images/generations",
            {"model": os.environ.get("OPENAI_IMAGE_MODEL", "gpt-image-1"), "prompt": prompt,
             "size": "1024x1024", "n": 1},
            {"Authorization": f"Bearer {key}"},
        )
        item = (data.get("data") or [{}])[0]
        if item.get("b64_json"):
            return _encode_compact_image_uri(_b64.b64decode(item["b64_json"]), "image/png")
        if item.get("url"):
            return _download_as_data_uri(item["url"])
        raise RuntimeError("openai: empty result")
    raise RuntimeError("unknown provider")


_COVER_LIMIT_LOCK = threading.Lock()
_COVER_IP_LOG: dict = {}      # ip -> [timestamps]
_COVER_DAY_COUNT = {"day": "", "n": 0}


def _check_cover_quota(ip: str):
    """실제 이미지 API 호출(유료) 남용 방지: IP당 시간당 한도 + 서버 전체 일일 한도.
    환경변수: COVER_LIMIT_PER_IP_HOUR(기본 5), COVER_LIMIT_PER_DAY(기본 100). 0이면 해당 제한 해제."""
    import time
    per_ip = int(os.environ.get("COVER_LIMIT_PER_IP_HOUR", "5"))
    per_day = int(os.environ.get("COVER_LIMIT_PER_DAY", "100"))
    now = time.time()
    today = datetime.now().strftime("%Y-%m-%d")
    with _COVER_LIMIT_LOCK:
        if _COVER_DAY_COUNT["day"] != today:
            _COVER_DAY_COUNT.update(day=today, n=0)
        if per_day and _COVER_DAY_COUNT["n"] >= per_day:
            raise HTTPException(status_code=429, detail="오늘 앨범 커버 생성 한도에 도달했습니다. 내일 다시 이용해 주세요.")
        recent = [t for t in _COVER_IP_LOG.get(ip, []) if now - t < 3600]
        if per_ip and len(recent) >= per_ip:
            raise HTTPException(status_code=429, detail=f"시간당 생성 한도({per_ip}회)를 초과했습니다. 잠시 후 다시 시도해 주세요.")
        recent.append(now)
        _COVER_IP_LOG[ip] = recent
        _COVER_DAY_COUNT["n"] += 1
        if len(_COVER_IP_LOG) > 5000:  # 메모리 정리
            for k in [k for k, v in _COVER_IP_LOG.items() if not v or now - v[-1] > 3600]:
                _COVER_IP_LOG.pop(k, None)


@app.get("/api/cover-trends-stats")
def get_cover_trends_stats():
    if "ensure_monthly_chart_fresh" in globals():
        ensure_monthly_chart_fresh()
    return {
        "status": "success",
        "meta": _COVER_TRENDS.get("meta", {"total_rows": 15824, "kr_rows": 890, "countries": 21}),
        "kr": _COVER_TRENDS.get("kr", {}),
        "global": _COVER_TRENDS.get("global", {}),
    }


@app.post("/api/generate-cover")
def generate_cover(
    request: Request = None,
    genre: str = Form("pop"),
    valence: float = Form(0.5),
    energy: float = Form(0.5),
    acousticness: float = Form(0.3),
    tempo: float = Form(110.0),
    album_title: str = Form(""),
    artist_name: str = Form(""),
    include_typography: bool = Form(False),
    user_prompt: str = Form(""),
    art_style: str = Form("y2k_chrome"),
    market: str = Form("kr"),
    authorization: str | None = Header(default=None),
):
    bearer = _extract_bearer_token(authorization)
    wallet = _DEEP_COACH_GUARD.verify_user_and_balance(bearer, required_shells=_COVER_SHELL_COST)
    cover_lock_key = f"cover:{wallet['user_id']}"
    if not _DEEP_COACH_GUARD.acquire_user_inflight(cover_lock_key):
        raise HTTPException(status_code=429, detail="이전 앨범 커버 생성 요청을 처리 중입니다. 잠시만 기다려 주세요.")

    try:
        if "ensure_monthly_chart_fresh" in globals():
            ensure_monthly_chart_fresh()
        genre = (genre or "pop").lower()
        if genre not in _COVER_GENRES:
            genre = {"indie": "indie-pop", "jazz": "acoustic"}.get(genre, "pop")
        if art_style not in _ART_STYLES:
            art_style = "y2k_chrome"
        market = "global" if (market or "").lower() == "global" else "kr"
        valence, energy, acousticness = [min(1.0, max(0.0, float(v))) for v in (valence, energy, acousticness)]
        tempo = min(240.0, max(40.0, float(tempo)))

        pal, variants = _build_prompts(genre, valence, energy, acousticness, tempo, user_prompt, art_style,
                                       album_title, artist_name, include_typography, market=market)
        provider, key = _resolve_image_provider()
        if provider:
            _check_cover_quota(_get_client_ip(request))
        seed = int(valence * 1000) * 7 + int(energy * 1000) * 13 + int(tempo)

        def _make(v):
            used = "mock"
            image = None
            if provider:
                try:
                    image = _generate_real_image(provider, key, v["prompt"])
                    used = provider
                except Exception as e:
                    print(f"[generate-cover] {provider} 실패, Mock 대체: {e}")
            if image is None:
                image = _mock_cover_svg(v["id"], pal["colors"], genre, valence, energy, art_style,
                                        album_title, artist_name, include_typography, seed)
            return {"id": v["id"], "label": v["label"], "image": image, "source": used, "prompt": v["prompt"]}

        with _TPE(max_workers=3) as ex:
            covers = list(ex.map(_make, variants))

        all_mock = all(c["source"] == "mock" for c in covers)
        if provider and all_mock:
            raise HTTPException(
                status_code=503,
                detail="AI 앨범 커버 생성 서버 연결이 일시적으로 지연되고 있습니다. 잠시 후 다시 시도해 주세요. (조개는 차감되지 않았습니다.)",
            )

        if all_mock:
            shells_spent = 0
            tokens_remaining = wallet.get("tokens")
        else:
            deduct = _DEEP_COACH_GUARD.consume_user_shells(
                bearer,
                cost=_COVER_SHELL_COST,
                feature="cover_studio",
                meta={"genre": genre, "market": market, "art_style": art_style},
            )
            shells_spent = _COVER_SHELL_COST
            tokens_remaining = deduct.get("tokens")

        trend_info = _get_genre_trend(genre, market)
        return {
            "status": "success",
            "mode": "mock" if all_mock else (provider or "mock"),
            "genre": genre,
            "market": market,
            "art_style": art_style,
            "style_label": _STYLE_LABELS[art_style],
            "palette": pal["colors"],
            "signature_colors": [c for c, _ in trend_info.get("colors", [])],
            "trend_sample_count": trend_info.get("n", 0),
            "total_db_count": _COVER_TRENDS.get("meta", {}).get("total_rows", 15824),
            "covers": covers,
            "shells_spent": shells_spent,
            "tokens_remaining": tokens_remaining,
        }
    finally:
        _DEEP_COACH_GUARD.release_user_inflight(cover_lock_key)


class RhymeAnalyzeRequest(BaseModel):
    lyrics: str
    bpm: float | None = None
    genre: str | None = None
    lang: str = "ko"


@app.post("/api/analyze-rhyme")
@app.post("/api/check-rhyme")
def analyze_rhyme_endpoint(payload: RhymeAnalyzeRequest, request: Request = None):
    _check_predict_quota(_get_client_ip(request))
    try:
        from rhyme_engine import analyze_rhyme_payload
        return analyze_rhyme_payload(
            lyrics=payload.lyrics,
            bpm=payload.bpm,
            genre=payload.genre,
            lang=payload.lang,
        )
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"라임 분석 중 오류가 발생했습니다: {exc}")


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