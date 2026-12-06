"""Lightweight shared runtime config, rate limiters, shell guard, and chart cache."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sys
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Callable

from fastapi import HTTPException, Request

HERE_DIR = os.path.dirname(os.path.abspath(__file__))
if HERE_DIR not in sys.path:
    sys.path.insert(0, HERE_DIR)


def load_dotenv(path: str = os.path.join(HERE_DIR, ".env")) -> None:
    """Load local backend/.env without overriding existing environment variables."""
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_dotenv()

from deep_coach import SupabaseShellGuard  # noqa: E402

ALLOWED_AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac", ".webm", ".mp4"}
MAX_AUDIO_BYTES = int(os.environ.get("MAX_AUDIO_MB", "50")) * 1024 * 1024

DEEP_COACH_SHELL_COST = 3
COVER_SHELL_COST = 10
TITLE_SHELL_COST = 5
MASTER_MP3_SHELL_COST = 3
MASTER_WAV_SHELL_COST = 5

DEEP_COACH_GUARD = SupabaseShellGuard()

_AUDIO_SEMS: dict[tuple[int, str], asyncio.Semaphore] = {}

_LANE_CONFIGS = {
    "fast": ("MAX_CONCURRENT_AUDIO_JOBS", 3, "AUDIO_QUEUE_WAIT_SEC", 35.0),
    "heavy": ("MAX_CONCURRENT_MASTER_FULL", 2, "MASTER_FULL_QUEUE_WAIT_SEC", 45.0),
}


def hash_claim_token(raw: str | None) -> str:
    """Hash a device ID or IP address with an optional server salt for abuse checks."""
    clean = (raw or "").strip()
    if not clean or clean.lower() == "unknown":
        return ""
    salt = os.environ.get("CLAIM_HASH_SALT", "kkiri-launch-v1")
    return hashlib.sha256(f"{salt}:{clean}".encode("utf-8")).hexdigest()[:32]


def _get_lane_semaphore(lane: str) -> tuple[asyncio.Semaphore, float]:
    limit_env, default_limit, wait_env, default_wait = _LANE_CONFIGS.get(lane, _LANE_CONFIGS["fast"])
    try:
        limit = max(1, int(os.environ.get(limit_env, str(default_limit))))
    except Exception:
        limit = default_limit
    try:
        wait_sec = max(0.01, float(os.environ.get(wait_env, str(default_wait))))
    except Exception:
        wait_sec = default_wait

    loop_id = id(asyncio.get_running_loop())
    key = (loop_id, lane)
    sem = _AUDIO_SEMS.get(key)
    if sem is None:
        if len(_AUDIO_SEMS) > 32:
            _AUDIO_SEMS.clear()
        sem = asyncio.Semaphore(limit)
        _AUDIO_SEMS[key] = sem
    return sem, wait_sec


@asynccontextmanager
async def audio_concurrency_slot(lane: str = "fast", wait_sec: float | None = None):
    """Bound concurrent CPU/RAM-heavy audio jobs and queue overflow cleanly before raising 503."""
    sem, default_wait = _get_lane_semaphore(lane)
    effective_wait = default_wait if wait_sec is None else max(0.01, float(wait_sec))
    try:
        await asyncio.wait_for(sem.acquire(), timeout=effective_wait)
    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=503,
            detail="현재 사운드 분석·마스터링 요청이 몰려 있습니다. 10초 뒤 다시 시도해 주세요.",
        )
    try:
        yield
    finally:
        sem.release()

_PREDICT_LIMIT_LOCK = threading.Lock()
_PREDICT_IP_LOG: dict[str, list[float]] = {}
_BILLING_LIMIT_LOCK = threading.Lock()
_BILLING_IP_LOG: dict[str, list[float]] = {}


def get_client_ip(request: Request | None) -> str:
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


def extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        return ""
    parts = authorization.strip().split(None, 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return ""


def check_predict_quota(ip: str) -> None:
    """음원 분석 엔드포인트 과도한 연속 호출(DoS) 방지 (기본 IP당 분당 20회)."""
    per_min = int(os.environ.get("PREDICT_LIMIT_PER_IP_MIN", "20"))
    if per_min <= 0:
        return
    now = time.time()
    with _PREDICT_LIMIT_LOCK:
        recent = [t for t in _PREDICT_IP_LOG.get(ip, []) if now - t < 60]
        if len(recent) >= per_min:
            raise HTTPException(
                status_code=429,
                detail=f"요청이 너무 많습니다. 잠시 후 다시 시도해 주세요. (분당 최대 {per_min}회)",
            )
        recent.append(now)
        _PREDICT_IP_LOG[ip] = recent
        if len(_PREDICT_IP_LOG) > 5000:
            for k in [k for k, v in _PREDICT_IP_LOG.items() if not v or now - v[-1] > 60]:
                _PREDICT_IP_LOG.pop(k, None)


def check_billing_quota(ip: str) -> None:
    """결제·보상 엔드포인트 과도한 연속 호출 방지 (기본 IP당 분당 30회)."""
    per_min = int(os.environ.get("BILLING_LIMIT_PER_IP_MIN", "30"))
    if per_min <= 0:
        return
    now = time.time()
    with _BILLING_LIMIT_LOCK:
        recent = [t for t in _BILLING_IP_LOG.get(ip, []) if now - t < 60]
        if len(recent) >= per_min:
            raise HTTPException(
                status_code=429,
                detail="요청이 너무 많습니다. 잠시 후 다시 시도해 주세요.",
            )
        recent.append(now)
        _BILLING_IP_LOG[ip] = recent
        if len(_BILLING_IP_LOG) > 5000:
            for k in [k for k, v in _BILLING_IP_LOG.items() if not v or now - v[-1] > 60]:
                _BILLING_IP_LOG.pop(k, None)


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

_MONTHLY_CHART_PATH = os.path.join(HERE_DIR, "monthly_chart_benchmark.json")
if os.path.exists(_MONTHLY_CHART_PATH):
    with open(_MONTHLY_CHART_PATH, "r", encoding="utf-8") as f:
        MONTHLY_CHART_DB = json.load(f)
    print("✅ 월간 인기 차트 캐시(monthly_chart_benchmark.json) 로드 완료!")
else:
    MONTHLY_CHART_DB = {"updated_at": "최신 차트 기준", "chart_dna_targets": DEFAULT_CHART_DNA, "charts": {}}

_CHART_REFRESH_LOCK = threading.Lock()
_LAST_ATTEMPTED_YM = ""
_COVER_TRENDS_RELOADERS: list[Callable[[], None]] = []


def get_monthly_chart_db() -> dict:
    """Always return the latest MONTHLY_CHART_DB reference."""
    return MONTHLY_CHART_DB


def register_cover_trends_reloader(fn: Callable[[], None]) -> None:
    """Register callback to reload cover trends after background delta refresh."""
    if fn not in _COVER_TRENDS_RELOADERS:
        _COVER_TRENDS_RELOADERS.append(fn)


def _background_chart_refresh_worker(target_ym: str) -> None:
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
        if added > 0:
            for reloader in list(_COVER_TRENDS_RELOADERS):
                reloader()
            print(f"✅ [{target_ym}] 앨범 커버 빅데이터 CSV 증분 자동 갱신 완료! (+{added}곡)")
    except Exception as e:
        print(f"⚠️ 앨범 커버 빅데이터 자동 갱신 예외 (기존 CSV 유지): {e}")


def ensure_monthly_chart_fresh() -> None:
    """달(YYYY-MM)이 바뀌었을 때 월 1회 백그라운드에서 안전하게 차트 DB를 자동 갱신."""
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
