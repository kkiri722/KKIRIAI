"""Server-enforced email login proxy with 5-attempt / 10-minute brute-force lockout."""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from typing import Any

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from billing import load_billing_config, verify_supabase_user
from runtime import check_billing_quota, extract_bearer_token, get_client_ip, hash_claim_token

router = APIRouter(tags=["auth"])

MAX_LOGIN_ATTEMPTS = int(os.environ.get("AUTH_MAX_LOGIN_ATTEMPTS", "5"))
LOCKOUT_MINUTES = int(os.environ.get("AUTH_LOCKOUT_MINUTES", "10"))
LOCKOUT_SECONDS = max(60, LOCKOUT_MINUTES * 60)
STALE_ATTEMPT_WINDOW_SEC = 1800.0  # Reset non-locked fail counter after 30 min idle
IP_LOGIN_LIMIT_10MIN = int(os.environ.get("AUTH_LOGIN_LIMIT_PER_IP_10MIN", "20"))

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")

_MEM_LOCK = threading.Lock()
_MEM_LOCKOUTS: dict[str, dict[str, float | int]] = {}
_IP_LOGIN_LOG: dict[str, list[float]] = {}


class EmailLoginRequest(BaseModel):
    email: str
    password: str
    lang: str = "ko"


class DeleteAccountRequest(BaseModel):
    lang: str = "ko"


def _fmt_remaining_ko(sec: int) -> str:
    sec = max(1, int(sec))
    mins, rem = divmod(sec, 60)
    if mins > 0 and rem > 0:
        return f"{mins}분 {rem}초"
    if mins > 0:
        return f"{mins}분"
    return f"{rem}초"


def _fmt_remaining_en(sec: int) -> str:
    sec = max(1, int(sec))
    mins, rem = divmod(sec, 60)
    if mins > 0 and rem > 0:
        return f"{mins}m {rem}s"
    if mins > 0:
        return f"{mins}m"
    return f"{rem}s"


def _check_ip_login_quota(ip: str, is_en: bool) -> JSONResponse | None:
    limit = IP_LOGIN_LIMIT_10MIN
    if limit <= 0:
        return None
    now = time.time()
    window = 600.0
    with _MEM_LOCK:
        recent = [ts for ts in _IP_LOGIN_LOG.get(ip, []) if now - ts < window]
        if len(recent) >= limit:
            retry_after = max(1, int(window - (now - recent[0])))
            msg = (
                f"Too many login requests from this network. Please try again in {_fmt_remaining_en(retry_after)}."
                if is_en
                else f"짧은 시간 내 로그인 시도가 너무 많습니다. {_fmt_remaining_ko(retry_after)} 후 다시 시도해 주세요."
            )
            return JSONResponse(
                status_code=429,
                content={
                    "detail": msg,
                    "code": "IP_RATE_LIMITED",
                    "locked": True,
                    "retry_after_sec": retry_after,
                    "max_attempts": MAX_LOGIN_ATTEMPTS,
                },
                headers={"Retry-After": str(retry_after), "Cache-Control": "no-store"},
            )
        recent.append(now)
        _IP_LOGIN_LOG[ip] = recent
        if len(_IP_LOGIN_LOG) > 5000:
            for k in [k for k, v in _IP_LOGIN_LOG.items() if not v or now - v[-1] > window]:
                _IP_LOGIN_LOG.pop(k, None)
    return None


def _supabase_service_rpc(rpc_name: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    """Call a service_role-only Supabase RPC; returns None if unconfigured or RPC not yet migrated."""
    cfg = load_billing_config()
    sb_url = cfg.get("supabase_url") or ""
    service_key = cfg.get("supabase_service_role_key") or ""
    if not sb_url or not service_key:
        return None

    url = f"{sb_url}/rest/v1/rpc/{rpc_name}"
    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=8.0) as resp:
            raw = resp.read().decode("utf-8")
            parsed = json.loads(raw) if raw else None
            return parsed if isinstance(parsed, dict) else None
    except urllib.error.HTTPError as e:
        if e.code in (400, 404):
            # Migration not applied yet — gracefully fall back to in-memory lockout
            return None
        print(f"[auth_lockout] Supabase RPC {rpc_name} HTTP {e.code}")
        return None
    except Exception as e:
        print(f"[auth_lockout] Supabase RPC {rpc_name} fallback: {type(e).__name__}")
        return None


def _mem_check_lock(email_hash: str) -> dict[str, Any]:
    now = time.time()
    with _MEM_LOCK:
        entry = _MEM_LOCKOUTS.get(email_hash)
        if not entry:
            return {"locked": False, "failed_count": 0, "retry_after_sec": 0}
        locked_until = float(entry.get("locked_until", 0.0))
        last_failed = float(entry.get("last_failed_at", 0.0))
        if locked_until > now:
            return {
                "locked": True,
                "failed_count": int(entry.get("failed_count", MAX_LOGIN_ATTEMPTS)),
                "retry_after_sec": max(1, int(locked_until - now)),
            }
        # Lock expired or stale failure window
        if locked_until > 0.0 or (last_failed > 0.0 and now - last_failed > STALE_ATTEMPT_WINDOW_SEC):
            _MEM_LOCKOUTS.pop(email_hash, None)
            return {"locked": False, "failed_count": 0, "retry_after_sec": 0}
        return {
            "locked": False,
            "failed_count": int(entry.get("failed_count", 0)),
            "retry_after_sec": 0,
        }


def _mem_record_attempt(email_hash: str, success: bool) -> dict[str, Any]:
    now = time.time()
    with _MEM_LOCK:
        if success:
            _MEM_LOCKOUTS.pop(email_hash, None)
            return {
                "locked": False,
                "failed_count": 0,
                "remaining_attempts": MAX_LOGIN_ATTEMPTS,
                "retry_after_sec": 0,
            }

        entry = _MEM_LOCKOUTS.get(email_hash)
        prev_count = 0
        if entry:
            locked_until = float(entry.get("locked_until", 0.0))
            last_failed = float(entry.get("last_failed_at", 0.0))
            if locked_until > now:
                return {
                    "locked": True,
                    "failed_count": int(entry.get("failed_count", MAX_LOGIN_ATTEMPTS)),
                    "remaining_attempts": 0,
                    "retry_after_sec": max(1, int(locked_until - now)),
                }
            if locked_until == 0.0 and (now - last_failed) <= STALE_ATTEMPT_WINDOW_SEC:
                prev_count = int(entry.get("failed_count", 0))

        new_count = prev_count + 1
        if new_count >= MAX_LOGIN_ATTEMPTS:
            _MEM_LOCKOUTS[email_hash] = {
                "failed_count": new_count,
                "locked_until": now + LOCKOUT_SECONDS,
                "last_failed_at": now,
            }
            if len(_MEM_LOCKOUTS) > 10000:
                for k in [
                    k
                    for k, v in _MEM_LOCKOUTS.items()
                    if float(v.get("locked_until", 0.0)) < now
                    and now - float(v.get("last_failed_at", 0.0)) > STALE_ATTEMPT_WINDOW_SEC
                ]:
                    _MEM_LOCKOUTS.pop(k, None)
            return {
                "locked": True,
                "failed_count": new_count,
                "remaining_attempts": 0,
                "retry_after_sec": LOCKOUT_SECONDS,
            }

        _MEM_LOCKOUTS[email_hash] = {
            "failed_count": new_count,
            "locked_until": 0.0,
            "last_failed_at": now,
        }
        return {
            "locked": False,
            "failed_count": new_count,
            "remaining_attempts": max(0, MAX_LOGIN_ATTEMPTS - new_count),
            "retry_after_sec": 0,
        }


def _check_login_lock(email_hash: str) -> dict[str, Any]:
    db_res = _supabase_service_rpc("check_auth_login_lock", {"p_email_hash": email_hash})
    if db_res is not None and "locked" in db_res:
        return {
            "locked": bool(db_res.get("locked", False)),
            "failed_count": int(db_res.get("failed_count") or 0),
            "retry_after_sec": int(db_res.get("retry_after_sec") or 0),
        }
    return _mem_check_lock(email_hash)


def _record_login_attempt(email_hash: str, success: bool) -> dict[str, Any]:
    db_res = _supabase_service_rpc(
        "record_auth_login_attempt",
        {
            "p_email_hash": email_hash,
            "p_success": bool(success),
            "p_max_attempts": MAX_LOGIN_ATTEMPTS,
            "p_lock_minutes": LOCKOUT_MINUTES,
        },
    )
    if db_res is not None and "locked" in db_res:
        _mem_record_attempt(email_hash, success)
        return {
            "locked": bool(db_res.get("locked", False)),
            "failed_count": int(db_res.get("failed_count") or 0),
            "remaining_attempts": int(db_res.get("remaining_attempts") or 0),
            "retry_after_sec": int(db_res.get("retry_after_sec") or 0),
        }
    return _mem_record_attempt(email_hash, success)


def _supabase_password_sign_in(email: str, password: str) -> tuple[int, dict[str, Any]]:
    """Call Supabase Auth password grant directly without logging credentials."""
    cfg = load_billing_config()
    sb_url = cfg.get("supabase_url") or ""
    anon_key = cfg.get("supabase_anon_key") or ""
    if not sb_url or not anon_key:
        return 503, {"error": "auth_not_configured"}

    url = f"{sb_url}/auth/v1/token?grant_type=password"
    headers = {
        "apikey": anon_key,
        "Content-Type": "application/json",
    }
    body = json.dumps({"email": email, "password": password}).encode("utf-8")
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=12.0) as resp:
            raw = resp.read().decode("utf-8")
            parsed = json.loads(raw) if raw else {}
            return int(resp.status), parsed if isinstance(parsed, dict) else {}
    except urllib.error.HTTPError as e:
        raw = ""
        try:
            raw = e.read().decode("utf-8", errors="ignore")
        except Exception:
            pass
        try:
            parsed = json.loads(raw) if raw else {}
        except Exception:
            parsed = {}
        return int(e.code), parsed if isinstance(parsed, dict) else {}
    except Exception as e:
        print(f"[auth_login] Supabase auth connection error: {type(e).__name__}")
        return 502, {"error": "auth_upstream_error"}


@router.post("/api/auth/login")
async def login_with_lockout_endpoint(payload: EmailLoginRequest, request: Request):
    is_en = (payload.lang or "ko").strip().lower().startswith("en")
    client_ip = get_client_ip(request)

    ip_blocked = _check_ip_login_quota(client_ip, is_en)
    if ip_blocked is not None:
        return ip_blocked

    email_norm = (payload.email or "").strip().lower()
    password = payload.password or ""
    if not email_norm or not _EMAIL_RE.match(email_norm) or not password:
        msg = (
            "Please enter a valid email address and password."
            if is_en
            else "올바른 이메일 주소와 비밀번호를 입력해 주세요."
        )
        return JSONResponse(
            status_code=400,
            content={"detail": msg, "code": "INVALID_INPUT"},
            headers={"Cache-Control": "no-store"},
        )

    email_hash = hash_claim_token(f"login:{email_norm}")
    lock_state = _check_login_lock(email_hash)
    if lock_state.get("locked") and int(lock_state.get("retry_after_sec") or 0) > 0:
        retry_sec = int(lock_state["retry_after_sec"])
        msg = (
            f"Account login temporarily locked after {MAX_LOGIN_ATTEMPTS} consecutive failed attempts. Try again in {_fmt_remaining_en(retry_sec)}."
            if is_en
            else f"로그인 {MAX_LOGIN_ATTEMPTS}회 연속 실패로 {LOCKOUT_MINUTES}분간 로그인이 제한되었습니다. ({_fmt_remaining_ko(retry_sec)} 후 다시 시도)"
        )
        return JSONResponse(
            status_code=429,
            content={
                "detail": msg,
                "code": "LOGIN_LOCKED",
                "locked": True,
                "retry_after_sec": retry_sec,
                "failed_count": int(lock_state.get("failed_count") or MAX_LOGIN_ATTEMPTS),
                "remaining_attempts": 0,
                "max_attempts": MAX_LOGIN_ATTEMPTS,
            },
            headers={"Retry-After": str(retry_sec), "Cache-Control": "no-store"},
        )

    status_code, sb_data = _supabase_password_sign_in(email_norm, password)

    if status_code == 200 and sb_data.get("access_token") and sb_data.get("refresh_token"):
        _record_login_attempt(email_hash, success=True)
        return JSONResponse(
            status_code=200,
            content={
                "status": "success",
                "access_token": sb_data["access_token"],
                "refresh_token": sb_data["refresh_token"],
                "user": sb_data.get("user"),
            },
            headers={"Cache-Control": "no-store"},
        )

    err_code = str(sb_data.get("error_code") or sb_data.get("error") or "").lower()
    err_desc = str(sb_data.get("msg") or sb_data.get("error_description") or "").lower()

    if status_code == 429 or "rate_limit" in err_code or "over_request_rate_limit" in err_code:
        msg = (
            "Too many authentication requests. Please wait a moment and try again."
            if is_en
            else "인증 요청이 잠시 집중되었습니다. 잠시 후 다시 시도해 주세요."
        )
        return JSONResponse(
            status_code=429,
            content={"detail": msg, "code": "UPSTREAM_RATE_LIMITED", "locked": False, "retry_after_sec": 60},
            headers={"Retry-After": "60", "Cache-Control": "no-store"},
        )

    if "email_not_confirmed" in err_code or "email not confirmed" in err_desc:
        msg = (
            "Please verify your email address from your inbox before signing in."
            if is_en
            else "이메일 인증이 완료되지 않았습니다. 메일함에서 가입 확인 링크를 먼저 눌러 주세요."
        )
        return JSONResponse(
            status_code=403,
            content={"detail": msg, "code": "EMAIL_NOT_CONFIRMED", "locked": False},
            headers={"Cache-Control": "no-store"},
        )

    if status_code in (400, 401):
        rec = _record_login_attempt(email_hash, success=False)
        if rec.get("locked"):
            retry_sec = int(rec.get("retry_after_sec") or LOCKOUT_SECONDS)
            msg = (
                f"Too many failed attempts ({MAX_LOGIN_ATTEMPTS}/{MAX_LOGIN_ATTEMPTS}). Login is locked for {LOCKOUT_MINUTES} minutes."
                if is_en
                else f"로그인 {MAX_LOGIN_ATTEMPTS}회 연속 실패로 {LOCKOUT_MINUTES}분간 로그인이 제한됩니다. ({_fmt_remaining_ko(retry_sec)} 후 다시 시도)"
            )
            return JSONResponse(
                status_code=429,
                content={
                    "detail": msg,
                    "code": "LOGIN_LOCKED",
                    "locked": True,
                    "retry_after_sec": retry_sec,
                    "failed_count": int(rec.get("failed_count") or MAX_LOGIN_ATTEMPTS),
                    "remaining_attempts": 0,
                    "max_attempts": MAX_LOGIN_ATTEMPTS,
                },
                headers={"Retry-After": str(retry_sec), "Cache-Control": "no-store"},
            )

        rem = int(rec.get("remaining_attempts") or 0)
        failed_cnt = int(rec.get("failed_count") or 1)
        msg = (
            f"Invalid email or password. ({rem} of {MAX_LOGIN_ATTEMPTS} attempts remaining)"
            if is_en
            else f"이메일 또는 비밀번호가 올바르지 않습니다. (남은 시도: {rem}/{MAX_LOGIN_ATTEMPTS}회 · {MAX_LOGIN_ATTEMPTS}회 실패 시 {LOCKOUT_MINUTES}분 잠금)"
        )
        return JSONResponse(
            status_code=401,
            content={
                "detail": msg,
                "code": "INVALID_CREDENTIALS",
                "locked": False,
                "failed_count": failed_cnt,
                "remaining_attempts": rem,
                "max_attempts": MAX_LOGIN_ATTEMPTS,
            },
            headers={"Cache-Control": "no-store"},
        )

    msg = (
        "Authentication server is temporarily unavailable. Please try again shortly."
        if is_en
        else "인증 서버 연결이 일시적으로 원활하지 않습니다. 잠시 후 다시 시도해 주세요."
    )
    return JSONResponse(
        status_code=502,
        content={"detail": msg, "code": "AUTH_UPSTREAM_ERROR"},
        headers={"Cache-Control": "no-store"},
    )


def _supabase_service_delete(
    sb_url: str,
    service_key: str,
    path: str,
    *,
    allow_not_found: bool = False,
) -> int:
    url = f"{sb_url.rstrip('/')}{path}"
    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
    }
    req = urllib.request.Request(url, headers=headers, method="DELETE")
    try:
        with urllib.request.urlopen(req, timeout=12.0) as resp:
            return int(resp.status)
    except urllib.error.HTTPError as e:
        if allow_not_found and int(e.code) == 404:
            return 404
        raise


@router.post("/api/auth/delete-account")
async def delete_account_endpoint(
    request: Request,
    payload: DeleteAccountRequest | None = None,
    authorization: str | None = Header(default=None),
):
    is_en = ((payload.lang if payload else "ko") or "ko").strip().lower().startswith("en")
    check_billing_quota(get_client_ip(request))
    bearer = extract_bearer_token(authorization)
    user_info = verify_supabase_user(bearer)

    user_id = str(user_info.get("user_id") or "").strip()
    if not _UUID_RE.match(user_id):
        msg = "Invalid user identifier." if is_en else "유효하지 않은 사용자 식별자입니다."
        return JSONResponse(status_code=400, content={"detail": msg}, headers={"Cache-Control": "no-store"})

    cfg = load_billing_config()
    sb_url = (cfg.get("supabase_url") or "").strip()
    service_key = (cfg.get("supabase_service_role_key") or "").strip()
    if not sb_url or not service_key:
        msg = (
            "Account deletion service is temporarily unavailable."
            if is_en
            else "계정 삭제 서버 설정이 아직 완료되지 않았습니다."
        )
        return JSONResponse(status_code=503, content={"detail": msg}, headers={"Cache-Control": "no-store"})

    email_norm = str(user_info.get("email") or "").strip().lower()
    email_hash = hash_claim_token(f"login:{email_norm}") if email_norm else ""

    try:
        # Delete personal profile/activity rows; keep shell_purchases, launch_bonus_claims,
        # and shell_usage_logs untouched so ON DELETE SET NULL anonymizes them cleanly.
        for path in (
            f"/rest/v1/analysis_history?user_id=eq.{user_id}",
            f"/rest/v1/attendance_logs?user_id=eq.{user_id}",
            f"/rest/v1/user_wallets?user_id=eq.{user_id}",
        ):
            _supabase_service_delete(sb_url, service_key, path, allow_not_found=True)

        if email_hash:
            with _MEM_LOCK:
                _MEM_LOCKOUTS.pop(email_hash, None)
            try:
                _supabase_service_delete(
                    sb_url,
                    service_key,
                    f"/rest/v1/auth_login_lockouts?email_hash=eq.{email_hash}",
                    allow_not_found=True,
                )
            except Exception:
                pass

        _supabase_service_delete(
            sb_url,
            service_key,
            f"/auth/v1/admin/users/{user_id}",
            allow_not_found=False,
        )
    except Exception as e:
        print(f"[auth_delete_account] failed: {type(e).__name__}")
        msg = (
            "Failed to delete account due to a temporary server error. Please try again shortly or contact support."
            if is_en
            else "계정 삭제 처리 중 일시적인 오류가 발생했습니다. 잠시 후 다시 시도하거나 고객센터로 문의해 주세요."
        )
        return JSONResponse(status_code=502, content={"detail": msg}, headers={"Cache-Control": "no-store"})

    return JSONResponse(
        status_code=200,
        content={"ok": True, "status": "deleted"},
        headers={"Cache-Control": "no-store"},
    )
