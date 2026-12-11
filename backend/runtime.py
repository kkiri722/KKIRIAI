"""Lightweight shared runtime config, rate limiters, shell guard, and chart cache."""

from __future__ import annotations

import asyncio
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Callable

from fastapi import HTTPException, Request, UploadFile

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

from deep_coach import SupabaseShellGuard, _resolve_ffmpeg_binary  # noqa: E402

ALLOWED_AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac", ".webm", ".mp4"}
MAX_AUDIO_BYTES = int(os.environ.get("MAX_AUDIO_MB", "50")) * 1024 * 1024
MAX_AUDIO_DURATION_SEC = float(os.environ.get("MAX_AUDIO_DURATION_SEC", "360"))

DEEP_COACH_SHELL_COST = 3
COVER_SHELL_COST = 5
TITLE_SHELL_COST = 3
MASTER_MP3_SHELL_COST = 2
MASTER_WAV_SHELL_COST = 2

DEEP_COACH_GUARD = SupabaseShellGuard()

_AUDIO_SEMS: dict[tuple[int, str], asyncio.Semaphore] = {}

_LANE_CONFIGS = {
    "fast": ("MAX_CONCURRENT_AUDIO_JOBS", 3, "AUDIO_QUEUE_WAIT_SEC", 35.0),
    "heavy": ("MAX_CONCURRENT_MASTER_FULL", 2, "MASTER_FULL_QUEUE_WAIT_SEC", 45.0),
}


def format_duration_mmss(seconds: float) -> str:
    """Format seconds cleanly as m:ss."""
    total_sec = max(0, int(round(float(seconds))))
    return f"{total_sec // 60}:{total_sec % 60:02d}"


def _resolve_ffprobe_binary() -> str:
    """Locate ffprobe on PATH or alongside the resolved ffmpeg binary."""
    found = shutil.which("ffprobe")
    if found:
        return found
    try:
        ffmpeg_bin = _resolve_ffmpeg_binary()
        if ffmpeg_bin and os.path.isabs(ffmpeg_bin):
            ext = ".exe" if os.name == "nt" else ""
            sibling = os.path.join(os.path.dirname(ffmpeg_bin), f"ffprobe{ext}")
            if os.path.isfile(sibling):
                return sibling
    except Exception:
        pass
    return ""


def probe_audio_duration_sec(file_path: str) -> float | None:
    """Inspect audio container/header duration in seconds without full PCM decoding."""
    try:
        import soundfile as sf

        info = sf.info(file_path)
        dur = float(getattr(info, "duration", 0.0) or 0.0)
        if math.isfinite(dur) and dur > 0.0:
            return dur
    except Exception:
        pass

    ffprobe_bin = _resolve_ffprobe_binary()
    if ffprobe_bin:
        try:
            proc = subprocess.run(
                [
                    ffprobe_bin,
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    file_path,
                ],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if proc.returncode == 0:
                dur = float((proc.stdout or "").strip())
                if math.isfinite(dur) and dur > 0.0:
                    return dur
        except Exception:
            pass

    try:
        import audioread

        with audioread.audio_open(file_path) as af:
            dur = float(getattr(af, "duration", 0.0) or 0.0)
            if math.isfinite(dur) and dur > 0.0:
                return dur
    except Exception:
        pass

    return None


def validate_audio_duration(file_path: str, max_duration_sec: float | None = None) -> float | None:
    """Reject excessively long tracks (> MAX_AUDIO_DURATION_SEC) before heavy librosa/DSP decoding."""
    limit = MAX_AUDIO_DURATION_SEC if max_duration_sec is None else float(max_duration_sec)
    if limit <= 0.0:
        return None
    dur = probe_audio_duration_sec(file_path)
    if dur is not None and dur > limit + 0.5:
        max_min = max(1, int(round(limit / 60.0)))
        raise HTTPException(
            status_code=400,
            detail=(
                f"음원 길이가 너무 깁니다({format_duration_mmss(dur)}). "
                f"원활한 분석·마스터링을 위해 최대 {max_min}분 이하 곡만 업로드해 주세요!"
            ),
        )
    return dur


async def save_checked_audio_upload(
    file: UploadFile,
    *,
    empty_detail: str = "빈 파일은 분석할 수 없습니다.",
    unsupported_detail: str = "지원하지 않는 파일 형식입니다.",
    max_bytes: int | None = None,
    max_duration_sec: float | None = None,
) -> str:
    """Stream UploadFile to a temp path while enforcing extension, byte size, and duration limits."""
    suffix = os.path.splitext(file.filename or "audio.mp3")[1].lower() or ".mp3"
    if suffix not in ALLOWED_AUDIO_EXTS:
        raise HTTPException(status_code=400, detail=unsupported_detail)

    byte_limit = MAX_AUDIO_BYTES if max_bytes is None else int(max_bytes)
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
                if total_bytes > byte_limit:
                    max_mb = byte_limit // (1024 * 1024)
                    raise HTTPException(status_code=413, detail=f"음원 파일 크기가 너무 큽니다. (최대 {max_mb}MB)")
                tmp.write(chunk)
        if total_bytes == 0:
            raise HTTPException(status_code=400, detail=empty_detail)

        await asyncio.to_thread(validate_audio_duration, temp_path, max_duration_sec)
        return temp_path
    except Exception:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass
        raise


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


_DELEGATED_HUB_HOSTS = {
    "kkiriplug.com",
    "www.kkiriplug.com",
    "kkiri-plug.pages.dev",
}


def is_delegated_hub_request(request: Request | None) -> bool:
    """Return True when a request comes from the unified KKIRI the plug web app,
    which already manages daily pass & mission shell deductions on its Hub backend."""
    if request is None:
        return False
    headers = getattr(request, "headers", None)
    if headers is None:
        return False
    if str(headers.get("x-kkiri-hub-consumed") or "").strip() == "1":
        return True
    origin = str(headers.get("origin") or "").strip()
    if not origin:
        return False
    try:
        host = (urllib.parse.urlparse(origin).hostname or "").strip().lower()
    except Exception:
        return False
    return (
        host in _DELEGATED_HUB_HOSTS
        or host.endswith(".kkiriplug.pages.dev")
        or host.endswith(".kkiri-plug.pages.dev")
    )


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
