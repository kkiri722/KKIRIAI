"""Server-authoritative daily pass, mission shell wallet (cap 20, FIFO 30d lot expiry), and streak ledger.

Matches kkiri722/total_kkiri (`hub_daily_passes`, `hub_mission_wallets`, `hub_mission_shell_lots`,
`hub_daily_missions`, `hub_attendance_streaks`) so KKIRI AI standalone and KKIRI the plug share
100% of daily passes, mission shells, and attendance streaks via the same Supabase DB.

Uses stdlib `urllib.request` for Supabase PostgREST (`SUPABASE_SERVICE_ROLE_KEY`), with automatic
SQLite fallback for local dev/unit tests, plus lazy one-time migration from legacy `user_wallets`.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import urllib.error
import urllib.parse
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator, Literal, Protocol

from fastapi import HTTPException

logger = logging.getLogger(__name__)

_HERE_DIR = Path(__file__).resolve().parent
KST = timezone(timedelta(hours=9))

MAX_MISSION_SHELLS = 20
SHELL_EXPIRE_DAYS = 30
INACTIVITY_EXPIRE_DAYS = SHELL_EXPIRE_DAYS

_DEFAULT_ADMIN_EMAILS = "436dus@gmail.com"

DAILY_SINGLE_LIMIT = 10
DAILY_MASTER_BASE = 1
DAILY_DEEP_COACH_FREE = 1
DAILY_DEEP_COACH_MAX = 3
DAILY_COVER_MAX = 1

MASTER_EXTRA_SHELL_COST = 2
DEEP_COACH_SHELL_COST = 3
TITLE_SHELL_COST = 5
COVER_SHELL_COST = 5

FeatureKey = Literal[
    "single_analysis",
    "mastering",
    "deep_coach",
    "title_picker",
    "album_cover",
]

MISSION_DEFS: list[dict[str, Any]] = [
    {
        "key": "attendance",
        "title": "오늘 출석 체크",
        "description": "매일 1회 출석하고 3일(+2)·7일(+4) 연속 보너스 받기",
        "reward_shells": 1,
        "reward_master_bonus": 0,
        "app_supported": True,
        "action_path": None,
        "cta_label": "출석 체크",
    },
    {
        "key": "single_analysis",
        "title": "1곡 기본 분석 1회",
        "description": "스튜디오에서 곡 분석을 완료하면 AI 마스터링 +1회 추가",
        "reward_shells": 1,
        "reward_master_bonus": 1,
        "app_supported": True,
        "action_path": "/studio",
        "cta_label": "스튜디오로 이동",
    },
    {
        "key": "rhyme_checker",
        "title": "라임 체커 1회 실행",
        "description": "가사 라임 분석(무제한)을 1회 이상 실행",
        "reward_shells": 1,
        "reward_master_bonus": 0,
        "app_supported": True,
        "action_path": "/creative?tab=rhyme",
        "cta_label": "라임 체커 열기",
    },
    {
        "key": "community_activity",
        "title": "커뮤니티 글·댓글 1회",
        "description": "게시판 글 또는 피드백 댓글 작성 시 AI 마스터링 +1회 추가",
        "reward_shells": 1,
        "reward_master_bonus": 1,
        "app_supported": False,
        "action_path": "/community",
        "cta_label": "통합웹에서 참여",
    },
    {
        "key": "release_compile",
        "title": "릴리즈 · 발매 검수 1회",
        "description": "발매 자료 분석 또는 유통 시트 컴파일 1회 실행",
        "reward_shells": 1,
        "reward_master_bonus": 0,
        "app_supported": False,
        "action_path": "/release",
        "cta_label": "통합웹에서 참여",
    },
    {
        "key": "daily_quiz",
        "title": "오늘의 3분 퀴즈 통과",
        "description": "커뮤니티 오디오 퀴즈 2문항 이상 정답 달성",
        "reward_shells": 1,
        "reward_master_bonus": 0,
        "app_supported": False,
        "action_path": "/community",
        "cta_label": "통합웹에서 풀기",
    },
]

_MISSION_BY_KEY = {m["key"]: m for m in MISSION_DEFS}


def _get_admin_emails() -> set[str]:
    raw = os.getenv("HUB_ADMIN_EMAILS", _DEFAULT_ADMIN_EMAILS)
    return {item.strip().lower() for item in raw.split(",") if item.strip()}


def is_admin_email(email: str | None) -> bool:
    """Return True if the email belongs to a configured hub administrator."""
    if not email:
        return False
    return email.strip().lower() in _get_admin_emails()


def kst_today_str(now_dt: datetime | None = None) -> str:
    return _to_kst_dt(now_dt).strftime("%Y-%m-%d")


def _to_kst_dt(now_dt: datetime | None) -> datetime:
    if now_dt is None:
        return datetime.now(KST)
    if now_dt.tzinfo is None:
        return now_dt.replace(tzinfo=KST)
    return now_dt.astimezone(KST)


def _parse_iso(raw: str | None, fallback: datetime) -> datetime:
    if not raw:
        return fallback
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        return _to_kst_dt(dt)
    except ValueError:
        return fallback


def _load_supabase_settings() -> tuple[str, str, str]:
    from deep_coach import _load_runtime_config

    cfg = _load_runtime_config()
    sb_url = (cfg.get("supabase_url") or "https://jinythhqgbrklnbabklx.supabase.co").rstrip("/")
    sb_anon = (cfg.get("supabase_anon_key") or "").strip()
    sb_service = (os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    if not sb_service:
        from billing import load_billing_config

        sb_service = str(load_billing_config().get("supabase_service_role_key") or "").strip()
    return sb_url, sb_anon, sb_service


def verify_supabase_user_token(bearer_token: str | None) -> dict[str, Any]:
    """Validate Supabase Auth JWT via /auth/v1/user and return {user_id, email}."""
    clean = (bearer_token or "").strip()
    if not clean or clean.count(".") != 2:
        raise HTTPException(status_code=401, detail="로그인이 필요한 기능입니다.")

    sb_url, sb_anon, sb_service = _load_supabase_settings()
    apikey = sb_service or sb_anon
    if not sb_url or not apikey:
        raise HTTPException(status_code=500, detail="인증 서버 설정이 누락되었습니다.")

    req = urllib.request.Request(
        f"{sb_url}/auth/v1/user",
        headers={
            "apikey": apikey,
            "Authorization": f"Bearer {clean}",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 401, 403):
            raise HTTPException(status_code=401, detail="로그인이 필요하거나 세션이 만료되었습니다.") from exc
        raise HTTPException(status_code=502, detail=f"인증 서버 응답 오류 (HTTP {exc.code})") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail="인증 서버 연결 중 오류가 발생했습니다.") from exc

    uid = str(payload.get("id") or "").strip()
    if not uid:
        raise HTTPException(status_code=401, detail="유효한 로그인 세션을 확인할 수 없습니다.")
    return {
        "user_id": uid,
        "email": str(payload.get("email") or "").strip().lower(),
    }


class EconomyError(Exception):
    """Domain error for quota caps, insufficient shells, or invalid mission keys."""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code

    def to_http(self) -> HTTPException:
        return HTTPException(
            status_code=self.status_code,
            detail=self.message,
        )


class _EconomyRepo(Protocol):
    def preload(self, user_id: str, date_str: str) -> None: ...
    def get_wallet(self, user_id: str) -> dict[str, Any] | None: ...
    def upsert_wallet(self, user_id: str, tokens: int, last_activity_at: str, updated_at: str) -> None: ...
    def get_legacy_wallet_tokens(self, user_id: str) -> int | None: ...
    def get_lots(self, user_id: str) -> list[dict[str, Any]]: ...
    def insert_lot(
        self,
        user_id: str,
        amount: int,
        remaining: int,
        source: str,
        earned_at: str,
        expires_at: str,
    ) -> dict[str, Any]: ...
    def update_lot_remaining(self, lot_id: int, remaining: int) -> None: ...
    def get_daily_pass(self, user_id: str, date_str: str) -> dict[str, Any] | None: ...
    def upsert_daily_pass(
        self,
        user_id: str,
        date_str: str,
        single_used: int,
        master_used: int,
        master_bonus: int,
        deep_coach_used: int,
        title_used: int,
        cover_used: int,
        updated_at: str,
    ) -> None: ...
    def get_streak(self, user_id: str) -> dict[str, Any] | None: ...
    def upsert_streak(
        self,
        user_id: str,
        current_streak: int,
        longest_streak: int,
        last_attend_date: str | None,
        updated_at: str,
    ) -> None: ...
    def get_missions(self, user_id: str, date_str: str) -> list[dict[str, Any]]: ...
    def get_mission(self, user_id: str, date_str: str, mission_key: str) -> dict[str, Any] | None: ...
    def insert_mission(
        self,
        user_id: str,
        date_str: str,
        mission_key: str,
        reward_shells: int,
        reward_master_bonus: int,
        completed_at: str,
    ) -> None: ...
    def close(self) -> None: ...


class _SqliteRepo:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def close(self) -> None:
        self._conn.close()

    def preload(self, user_id: str, date_str: str) -> None:
        return None

    def get_wallet(self, user_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT user_id, tokens, last_activity_at, updated_at FROM hub_mission_wallets WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return dict(row) if row else None

    def upsert_wallet(self, user_id: str, tokens: int, last_activity_at: str, updated_at: str) -> None:
        self._conn.execute(
            """
            INSERT INTO hub_mission_wallets (user_id, tokens, last_activity_at, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
              tokens = excluded.tokens,
              last_activity_at = excluded.last_activity_at,
              updated_at = excluded.updated_at
            """,
            (user_id, int(tokens), last_activity_at, updated_at),
        )
        self._conn.commit()

    def get_legacy_wallet_tokens(self, user_id: str) -> int | None:
        row = self._conn.execute(
            "SELECT tokens FROM legacy_user_wallets WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if not row:
            return None
        return int(row["tokens"] or 0)

    def get_lots(self, user_id: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT id, user_id, amount, remaining, source, earned_at, expires_at
            FROM hub_mission_shell_lots
            WHERE user_id = ?
            ORDER BY expires_at ASC, id ASC
            """,
            (user_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def insert_lot(
        self,
        user_id: str,
        amount: int,
        remaining: int,
        source: str,
        earned_at: str,
        expires_at: str,
    ) -> dict[str, Any]:
        cur = self._conn.execute(
            """
            INSERT INTO hub_mission_shell_lots (user_id, amount, remaining, source, earned_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (user_id, int(amount), int(remaining), source, earned_at, expires_at),
        )
        self._conn.commit()
        return {
            "id": int(cur.lastrowid),
            "user_id": user_id,
            "amount": int(amount),
            "remaining": int(remaining),
            "source": source,
            "earned_at": earned_at,
            "expires_at": expires_at,
        }

    def update_lot_remaining(self, lot_id: int, remaining: int) -> None:
        self._conn.execute(
            "UPDATE hub_mission_shell_lots SET remaining = ? WHERE id = ?",
            (int(remaining), int(lot_id)),
        )
        self._conn.commit()

    def get_daily_pass(self, user_id: str, date_str: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            """
            SELECT user_id, pass_date, single_used, master_used, master_bonus,
                   deep_coach_used, title_used, cover_used, updated_at
            FROM hub_daily_passes WHERE user_id = ? AND pass_date = ?
            """,
            (user_id, date_str),
        ).fetchone()
        return dict(row) if row else None

    def upsert_daily_pass(
        self,
        user_id: str,
        date_str: str,
        single_used: int,
        master_used: int,
        master_bonus: int,
        deep_coach_used: int,
        title_used: int,
        cover_used: int,
        updated_at: str,
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO hub_daily_passes (
              user_id, pass_date, single_used, master_used, master_bonus,
              deep_coach_used, title_used, cover_used, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, pass_date) DO UPDATE SET
              single_used = excluded.single_used,
              master_used = excluded.master_used,
              master_bonus = excluded.master_bonus,
              deep_coach_used = excluded.deep_coach_used,
              title_used = excluded.title_used,
              cover_used = excluded.cover_used,
              updated_at = excluded.updated_at
            """,
            (
                user_id,
                date_str,
                int(single_used),
                int(master_used),
                int(master_bonus),
                int(deep_coach_used),
                int(title_used),
                int(cover_used),
                updated_at,
            ),
        )
        self._conn.commit()

    def get_streak(self, user_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT user_id, current_streak, longest_streak, last_attend_date, updated_at FROM hub_attendance_streaks WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        return dict(row) if row else None

    def upsert_streak(
        self,
        user_id: str,
        current_streak: int,
        longest_streak: int,
        last_attend_date: str | None,
        updated_at: str,
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO hub_attendance_streaks (user_id, current_streak, longest_streak, last_attend_date, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
              current_streak = excluded.current_streak,
              longest_streak = excluded.longest_streak,
              last_attend_date = excluded.last_attend_date,
              updated_at = excluded.updated_at
            """,
            (user_id, int(current_streak), int(longest_streak), last_attend_date, updated_at),
        )
        self._conn.commit()

    def get_missions(self, user_id: str, date_str: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT user_id, mission_date, mission_key, reward_shells, reward_master_bonus, completed_at
            FROM hub_daily_missions WHERE user_id = ? AND mission_date = ?
            """,
            (user_id, date_str),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_mission(self, user_id: str, date_str: str, mission_key: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            """
            SELECT user_id, mission_date, mission_key, reward_shells, reward_master_bonus, completed_at
            FROM hub_daily_missions WHERE user_id = ? AND mission_date = ? AND mission_key = ?
            """,
            (user_id, date_str, mission_key),
        ).fetchone()
        return dict(row) if row else None

    def insert_mission(
        self,
        user_id: str,
        date_str: str,
        mission_key: str,
        reward_shells: int,
        reward_master_bonus: int,
        completed_at: str,
    ) -> None:
        self._conn.execute(
            """
            INSERT INTO hub_daily_missions (
              user_id, mission_date, mission_key, reward_shells, reward_master_bonus, completed_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, mission_date, mission_key) DO NOTHING
            """,
            (
                user_id,
                date_str,
                mission_key,
                int(reward_shells),
                int(reward_master_bonus),
                completed_at,
            ),
        )
        self._conn.commit()


class _SupabaseRepo:
    """Supabase PostgREST repository using stdlib urllib.request + service_role key."""

    def __init__(self, supabase_url: str, service_role_key: str) -> None:
        self._base = f"{supabase_url.rstrip('/')}/rest/v1"
        self._key = service_role_key.strip()
        self._headers = {
            "apikey": self._key,
            "Content-Type": "application/json",
        }
        if not self._key.startswith("sb_secret_"):
            self._headers["Authorization"] = f"Bearer {self._key}"
        self._cache_wallet: dict[str, dict[str, Any] | None] = {}
        self._cache_lots: dict[str, list[dict[str, Any]]] = {}
        self._cache_pass: dict[tuple[str, str], dict[str, Any] | None] = {}
        self._cache_streak: dict[str, dict[str, Any] | None] = {}
        self._cache_missions: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self._cache_legacy: dict[str, int | None] = {}

    def close(self) -> None:
        return None

    def _request(
        self,
        method: str,
        table: str,
        *,
        params: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
        prefer: str | None = None,
    ) -> Any:
        url = f"{self._base}/{table}"
        if params:
            url = f"{url}?{urllib.parse.urlencode(params)}"
        headers = dict(self._headers)
        if prefer:
            headers["Prefer"] = prefer
        data = json.dumps(json_body).encode("utf-8") if json_body is not None else None
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else []
        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="ignore")
            except Exception:
                pass
            logger.error("Supabase HTTP error %s on %s: %s", exc.code, table, err_body[:240])
            raise EconomyError(
                "db_error",
                "일일 패스 및 조개 저장소 연결 중 일시적 오류가 발생했습니다.",
                502,
            ) from exc
        except EconomyError:
            raise
        except Exception as exc:
            logger.error("Supabase connection error on %s: %s", table, exc)
            raise EconomyError(
                "db_error",
                "일일 패스 및 조개 저장소에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.",
                502,
            ) from exc

    def _safe_get_rows(self, table: str, params: dict[str, str]) -> list[dict[str, Any]]:
        data = self._request("GET", table, params=params)
        return data if isinstance(data, list) else []

    def preload(self, user_id: str, date_str: str) -> None:
        self._cache_wallet[user_id] = self.get_wallet(user_id)
        self._cache_lots[user_id] = self.get_lots(user_id)
        self._cache_pass[(user_id, date_str)] = self.get_daily_pass(user_id, date_str)
        self._cache_streak[user_id] = self.get_streak(user_id)
        self._cache_missions[(user_id, date_str)] = self.get_missions(user_id, date_str)

    def get_wallet(self, user_id: str) -> dict[str, Any] | None:
        if user_id in self._cache_wallet:
            return self._cache_wallet[user_id]
        rows = self._safe_get_rows(
            "hub_mission_wallets",
            {"user_id": f"eq.{user_id}", "select": "user_id,tokens,last_activity_at,updated_at", "limit": "1"},
        )
        res = rows[0] if rows else None
        self._cache_wallet[user_id] = res
        return res

    def upsert_wallet(self, user_id: str, tokens: int, last_activity_at: str, updated_at: str) -> None:
        row = {
            "user_id": user_id,
            "tokens": int(tokens),
            "last_activity_at": last_activity_at,
            "updated_at": updated_at,
        }
        self._request(
            "POST",
            "hub_mission_wallets",
            params={"on_conflict": "user_id"},
            json_body=row,
            prefer="resolution=merge-duplicates,return=minimal",
        )
        self._cache_wallet[user_id] = row

    def get_legacy_wallet_tokens(self, user_id: str) -> int | None:
        if user_id in self._cache_legacy:
            return self._cache_legacy[user_id]
        try:
            rows = self._safe_get_rows(
                "user_wallets",
                {"user_id": f"eq.{user_id}", "select": "tokens", "limit": "1"},
            )
            val = int(rows[0].get("tokens") or 0) if rows else None
        except Exception:
            val = None
        self._cache_legacy[user_id] = val
        return val

    def get_lots(self, user_id: str) -> list[dict[str, Any]]:
        if user_id in self._cache_lots:
            return self._cache_lots[user_id]
        rows = self._safe_get_rows(
            "hub_mission_shell_lots",
            {
                "user_id": f"eq.{user_id}",
                "select": "id,user_id,amount,remaining,source,earned_at,expires_at",
                "order": "expires_at.asc,id.asc",
            },
        )
        self._cache_lots[user_id] = rows
        return rows

    def insert_lot(
        self,
        user_id: str,
        amount: int,
        remaining: int,
        source: str,
        earned_at: str,
        expires_at: str,
    ) -> dict[str, Any]:
        rows = self._request(
            "POST",
            "hub_mission_shell_lots",
            json_body={
                "user_id": user_id,
                "amount": int(amount),
                "remaining": int(remaining),
                "source": source,
                "earned_at": earned_at,
                "expires_at": expires_at,
            },
            prefer="return=representation",
        )
        inserted = rows[0] if isinstance(rows, list) and rows else {
            "id": 0,
            "user_id": user_id,
            "amount": int(amount),
            "remaining": int(remaining),
            "source": source,
            "earned_at": earned_at,
            "expires_at": expires_at,
        }
        self._cache_lots.pop(user_id, None)
        return inserted

    def update_lot_remaining(self, lot_id: int, remaining: int) -> None:
        self._request(
            "PATCH",
            "hub_mission_shell_lots",
            params={"id": f"eq.{int(lot_id)}"},
            json_body={"remaining": int(remaining)},
            prefer="return=minimal",
        )
        for lot_list in self._cache_lots.values():
            for lot in lot_list:
                if int(lot.get("id") or 0) == int(lot_id):
                    lot["remaining"] = int(remaining)

    def get_daily_pass(self, user_id: str, date_str: str) -> dict[str, Any] | None:
        key = (user_id, date_str)
        if key in self._cache_pass:
            return self._cache_pass[key]
        rows = self._safe_get_rows(
            "hub_daily_passes",
            {
                "user_id": f"eq.{user_id}",
                "pass_date": f"eq.{date_str}",
                "select": "user_id,pass_date,single_used,master_used,master_bonus,deep_coach_used,title_used,cover_used,updated_at",
                "limit": "1",
            },
        )
        res = rows[0] if rows else None
        self._cache_pass[key] = res
        return res

    def upsert_daily_pass(
        self,
        user_id: str,
        date_str: str,
        single_used: int,
        master_used: int,
        master_bonus: int,
        deep_coach_used: int,
        title_used: int,
        cover_used: int,
        updated_at: str,
    ) -> None:
        row = {
            "user_id": user_id,
            "pass_date": date_str,
            "single_used": int(single_used),
            "master_used": int(master_used),
            "master_bonus": int(master_bonus),
            "deep_coach_used": int(deep_coach_used),
            "title_used": int(title_used),
            "cover_used": int(cover_used),
            "updated_at": updated_at,
        }
        self._request(
            "POST",
            "hub_daily_passes",
            params={"on_conflict": "user_id,pass_date"},
            json_body=row,
            prefer="resolution=merge-duplicates,return=minimal",
        )
        self._cache_pass[(user_id, date_str)] = row

    def get_streak(self, user_id: str) -> dict[str, Any] | None:
        if user_id in self._cache_streak:
            return self._cache_streak[user_id]
        rows = self._safe_get_rows(
            "hub_attendance_streaks",
            {
                "user_id": f"eq.{user_id}",
                "select": "user_id,current_streak,longest_streak,last_attend_date,updated_at",
                "limit": "1",
            },
        )
        res = rows[0] if rows else None
        self._cache_streak[user_id] = res
        return res

    def upsert_streak(
        self,
        user_id: str,
        current_streak: int,
        longest_streak: int,
        last_attend_date: str | None,
        updated_at: str,
    ) -> None:
        row = {
            "user_id": user_id,
            "current_streak": int(current_streak),
            "longest_streak": int(longest_streak),
            "last_attend_date": last_attend_date,
            "updated_at": updated_at,
        }
        self._request(
            "POST",
            "hub_attendance_streaks",
            params={"on_conflict": "user_id"},
            json_body=row,
            prefer="resolution=merge-duplicates,return=minimal",
        )
        self._cache_streak[user_id] = row

    def get_missions(self, user_id: str, date_str: str) -> list[dict[str, Any]]:
        key = (user_id, date_str)
        if key in self._cache_missions:
            return self._cache_missions[key]
        rows = self._safe_get_rows(
            "hub_daily_missions",
            {
                "user_id": f"eq.{user_id}",
                "mission_date": f"eq.{date_str}",
                "select": "user_id,mission_date,mission_key,reward_shells,reward_master_bonus,completed_at",
            },
        )
        self._cache_missions[key] = rows
        return rows

    def get_mission(self, user_id: str, date_str: str, mission_key: str) -> dict[str, Any] | None:
        for row in self.get_missions(user_id, date_str):
            if row.get("mission_key") == mission_key:
                return row
        return None

    def insert_mission(
        self,
        user_id: str,
        date_str: str,
        mission_key: str,
        reward_shells: int,
        reward_master_bonus: int,
        completed_at: str,
    ) -> None:
        row = {
            "user_id": user_id,
            "mission_date": date_str,
            "mission_key": mission_key,
            "reward_shells": int(reward_shells),
            "reward_master_bonus": int(reward_master_bonus),
            "completed_at": completed_at,
        }
        self._request(
            "POST",
            "hub_daily_missions",
            params={"on_conflict": "user_id,mission_date,mission_key"},
            json_body=row,
            prefer="resolution=ignore-duplicates,return=minimal",
        )
        self._cache_missions.pop((user_id, date_str), None)


class HubEconomyService:
    """Server-authoritative daily pass, mission shell wallet (cap 20, FIFO 30d), and streak service."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        if db_path is not None:
            self._db_path = Path(db_path)
            self._force_sqlite = True
        else:
            self._db_path = _HERE_DIR / "data" / "hub_economy.db"
            self._force_sqlite = False
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_sqlite_db()

    def _connect_sqlite(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_sqlite_db(self) -> None:
        conn = self._connect_sqlite()
        try:
            with conn:
                conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS hub_mission_wallets (
                  user_id TEXT PRIMARY KEY,
                  tokens INTEGER NOT NULL DEFAULT 0,
                  last_activity_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS legacy_user_wallets (
                  user_id TEXT PRIMARY KEY,
                  tokens INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS hub_mission_shell_lots (
                  id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id TEXT NOT NULL,
                  amount INTEGER NOT NULL,
                  remaining INTEGER NOT NULL,
                  source TEXT NOT NULL,
                  earned_at TEXT NOT NULL,
                  expires_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS hub_daily_passes (
                  user_id TEXT NOT NULL,
                  pass_date TEXT NOT NULL,
                  single_used INTEGER NOT NULL DEFAULT 0,
                  master_used INTEGER NOT NULL DEFAULT 0,
                  master_bonus INTEGER NOT NULL DEFAULT 0,
                  deep_coach_used INTEGER NOT NULL DEFAULT 0,
                  title_used INTEGER NOT NULL DEFAULT 0,
                  cover_used INTEGER NOT NULL DEFAULT 0,
                  updated_at TEXT NOT NULL,
                  PRIMARY KEY (user_id, pass_date)
                );
                CREATE TABLE IF NOT EXISTS hub_attendance_streaks (
                  user_id TEXT PRIMARY KEY,
                  current_streak INTEGER NOT NULL DEFAULT 0,
                  longest_streak INTEGER NOT NULL DEFAULT 0,
                  last_attend_date TEXT,
                  updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS hub_daily_missions (
                  user_id TEXT NOT NULL,
                  mission_date TEXT NOT NULL,
                  mission_key TEXT NOT NULL,
                  reward_shells INTEGER NOT NULL DEFAULT 0,
                  reward_master_bonus INTEGER NOT NULL DEFAULT 0,
                  completed_at TEXT NOT NULL,
                  PRIMARY KEY (user_id, mission_date, mission_key)
                );
                """
                )
        finally:
            conn.close()

    def _scoped_repo(self) -> _EconomyRepo:
        if not self._force_sqlite:
            sb_url, _, sb_service = _load_supabase_settings()
            if sb_url and sb_service:
                return _SupabaseRepo(sb_url, sb_service)
        return _SqliteRepo(self._connect_sqlite())

    @contextmanager
    def _open_repo(self) -> Iterator[_EconomyRepo]:
        repo = self._scoped_repo()
        try:
            yield repo
        finally:
            repo.close()

    def _ensure_wallet_and_expire(
        self, repo: _EconomyRepo, user_id: str, now_kst: datetime
    ) -> tuple[int, int, int, str | None, int, str]:
        iso_now = now_kst.isoformat()
        wallet = repo.get_wallet(user_id)
        lots = repo.get_lots(user_id)

        # Lazy 1-time migration from legacy user_wallets -> hub_mission_wallets (up to 20 Cap)
        # Runs whenever the user has zero shell lots so even users who visited kkiriplug.com first
        # (creating an empty hub_mission_wallets row with 0 tokens) still receive their legacy tokens.
        if not lots:
            legacy_tokens = repo.get_legacy_wallet_tokens(user_id)
            migrated = min(MAX_MISSION_SHELLS, max(0, int(legacy_tokens or 0)))
            if migrated > 0:
                exp_iso = self._expiry_iso_for_earned(now_kst)
                inserted = repo.insert_lot(
                    user_id,
                    migrated,
                    migrated,
                    "legacy_wallet_migration",
                    iso_now,
                    exp_iso,
                )
                lots = [inserted]
                repo.upsert_wallet(user_id, migrated, iso_now, iso_now)
                wallet = {
                    "user_id": user_id,
                    "tokens": migrated,
                    "last_activity_at": iso_now,
                    "updated_at": iso_now,
                }
            elif wallet is None:
                repo.upsert_wallet(user_id, 0, iso_now, iso_now)
                wallet = {
                    "user_id": user_id,
                    "tokens": 0,
                    "last_activity_at": iso_now,
                    "updated_at": iso_now,
                }
            elif int(wallet["tokens"]) > 0:
                # Bootstrap lot if hub_mission_wallets row exists without lot breakdown
                existing = min(MAX_MISSION_SHELLS, int(wallet["tokens"]))
                base_earned = _parse_iso(wallet.get("last_activity_at"), now_kst)
                exp_iso = self._expiry_iso_for_earned(base_earned)
                inserted = repo.insert_lot(
                    user_id,
                    existing,
                    existing,
                    "legacy_bootstrap",
                    base_earned.isoformat(),
                    exp_iso,
                )
                lots = [inserted]

        expired_now = 0
        active_tokens = 0
        earliest_exp: datetime | None = None
        earliest_amount = 0

        for lot in lots:
            rem = int(lot.get("remaining") or 0)
            if rem <= 0:
                continue
            exp_dt = _parse_iso(lot.get("expires_at"), now_kst + timedelta(days=SHELL_EXPIRE_DAYS))
            if now_kst >= exp_dt:
                repo.update_lot_remaining(int(lot["id"]), 0)
                expired_now += rem
                lot["remaining"] = 0
            else:
                active_tokens += rem
                if earliest_exp is None or exp_dt < earliest_exp:
                    earliest_exp = exp_dt
                    earliest_amount = rem
                elif earliest_exp == exp_dt:
                    earliest_amount += rem

        if active_tokens > MAX_MISSION_SHELLS:
            overflow = active_tokens - MAX_MISSION_SHELLS
            for lot in lots:
                rem = int(lot.get("remaining") or 0)
                if rem <= 0 or overflow <= 0:
                    continue
                trim = min(rem, overflow)
                repo.update_lot_remaining(int(lot["id"]), rem - trim)
                lot["remaining"] = rem - trim
                overflow -= trim
            active_tokens = MAX_MISSION_SHELLS

        last_activity_at = str((wallet or {}).get("last_activity_at") or iso_now)
        if wallet is None or int(wallet["tokens"]) != active_tokens or expired_now > 0:
            repo.upsert_wallet(user_id, active_tokens, last_activity_at, iso_now)

        if earliest_exp is not None:
            days_until_expiry = max(0, (earliest_exp.date() - now_kst.date()).days)
            next_expiry_date = earliest_exp.strftime("%Y-%m-%d")
        else:
            days_until_expiry = SHELL_EXPIRE_DAYS
            next_expiry_date = None

        return (
            active_tokens,
            days_until_expiry,
            expired_now,
            next_expiry_date,
            earliest_amount,
            last_activity_at,
        )

    def _spend_lots_fifo(
        self, repo: _EconomyRepo, user_id: str, amount: int, now_kst: datetime, iso_now: str
    ) -> int:
        lots = repo.get_lots(user_id)
        remaining_to_spend = max(0, int(amount))
        for lot in lots:
            if remaining_to_spend <= 0:
                break
            rem = int(lot.get("remaining") or 0)
            if rem <= 0:
                continue
            exp_dt = _parse_iso(lot.get("expires_at"), now_kst + timedelta(days=SHELL_EXPIRE_DAYS))
            if now_kst >= exp_dt:
                repo.update_lot_remaining(int(lot["id"]), 0)
                lot["remaining"] = 0
                continue
            take = min(rem, remaining_to_spend)
            new_rem = rem - take
            repo.update_lot_remaining(int(lot["id"]), new_rem)
            lot["remaining"] = new_rem
            remaining_to_spend -= take

        new_total = sum(max(0, int(l.get("remaining") or 0)) for l in lots)
        repo.upsert_wallet(user_id, new_total, iso_now, iso_now)
        return new_total

    def _expiry_iso_for_earned(self, earned_kst: datetime) -> str:
        expire_date = earned_kst.date() + timedelta(days=SHELL_EXPIRE_DAYS)
        expire_dt = datetime(expire_date.year, expire_date.month, expire_date.day, 0, 0, 0, tzinfo=KST)
        return expire_dt.isoformat()

    def _grant_shells_lot(
        self,
        repo: _EconomyRepo,
        user_id: str,
        current_tokens: int,
        requested: int,
        source: str,
        now_kst: datetime,
    ) -> int:
        grant = min(MAX_MISSION_SHELLS - int(current_tokens), max(0, int(requested)))
        iso_now = now_kst.isoformat()
        if grant <= 0:
            repo.upsert_wallet(user_id, int(current_tokens), iso_now, iso_now)
            return 0
        exp_iso = self._expiry_iso_for_earned(now_kst)
        repo.insert_lot(user_id, grant, grant, source, iso_now, exp_iso)
        repo.upsert_wallet(user_id, int(current_tokens) + grant, iso_now, iso_now)
        return grant

    def _ensure_daily_pass(
        self, repo: _EconomyRepo, user_id: str, date_str: str, iso_now: str
    ) -> dict[str, Any]:
        row = repo.get_daily_pass(user_id, date_str)
        if row is not None:
            return dict(row)
        repo.upsert_daily_pass(user_id, date_str, 0, 0, 0, 0, 0, 0, iso_now)
        return {
            "user_id": user_id,
            "pass_date": date_str,
            "single_used": 0,
            "master_used": 0,
            "master_bonus": 0,
            "deep_coach_used": 0,
            "title_used": 0,
            "cover_used": 0,
            "updated_at": iso_now,
        }

    def _build_status_payload(
        self,
        repo: _EconomyRepo,
        user_id: str,
        now_kst: datetime,
        *,
        expired_shells_recently: int = 0,
        is_admin: bool = False,
    ) -> dict[str, Any]:
        date_str = now_kst.strftime("%Y-%m-%d")
        iso_now = now_kst.isoformat()
        (
            tokens,
            days_left,
            expired_now,
            next_expiry_date,
            next_expiry_amount,
            _,
        ) = self._ensure_wallet_and_expire(repo, user_id, now_kst)
        pass_row = self._ensure_daily_pass(repo, user_id, date_str, iso_now)

        streak_row = repo.get_streak(user_id)
        if streak_row is None:
            current_streak = 0
            longest_streak = 0
            last_attend_date = None
        else:
            current_streak = int(streak_row.get("current_streak") or 0)
            longest_streak = int(streak_row.get("longest_streak") or 0)
            last_attend_date = streak_row.get("last_attend_date")
            if last_attend_date:
                yesterday_str = (now_kst - timedelta(days=1)).strftime("%Y-%m-%d")
                if last_attend_date not in (date_str, yesterday_str):
                    current_streak = 0

        completed_map = {
            r["mission_key"]: r["completed_at"] for r in repo.get_missions(user_id, date_str)
        }
        missions_list = [
            {
                **m,
                "completed": m["key"] in completed_map,
                "completed_at": completed_map.get(m["key"]),
            }
            for m in MISSION_DEFS
        ]

        single_used = int(pass_row.get("single_used") or 0)
        master_used = int(pass_row.get("master_used") or 0)
        master_bonus = int(pass_row.get("master_bonus") or 0)
        master_free_total = DAILY_MASTER_BASE + master_bonus
        deep_used = int(pass_row.get("deep_coach_used") or 0)
        cover_used = int(pass_row.get("cover_used") or 0)

        return {
            "kst_date": date_str,
            "is_admin": bool(is_admin),
            "mission_shells": tokens,
            "max_shells": MAX_MISSION_SHELLS,
            "days_until_expiry": days_left,
            "inactivity_expire_days": INACTIVITY_EXPIRE_DAYS,
            "expired_recently": bool(expired_shells_recently or expired_now),
            "expired_shells_recently": int(expired_shells_recently or expired_now),
            "next_expiry_date": next_expiry_date,
            "next_expiry_amount": int(next_expiry_amount),
            "daily_pass": {
                "single_used": single_used,
                "single_limit": DAILY_SINGLE_LIMIT,
                "single_remaining": max(0, DAILY_SINGLE_LIMIT - single_used),
                "master_used": master_used,
                "master_free_total": master_free_total,
                "master_free_remaining": max(0, master_free_total - master_used),
                "master_extra_shell_cost": MASTER_EXTRA_SHELL_COST,
                "deep_coach_used": deep_used,
                "deep_coach_free_limit": DAILY_DEEP_COACH_FREE,
                "deep_coach_free_remaining": max(0, DAILY_DEEP_COACH_FREE - deep_used),
                "deep_coach_daily_limit": DAILY_DEEP_COACH_MAX,
                "deep_coach_daily_remaining": max(0, DAILY_DEEP_COACH_MAX - deep_used),
                "deep_coach_shell_cost": DEEP_COACH_SHELL_COST,
                "title_used": int(pass_row.get("title_used") or 0),
                "title_shell_cost": TITLE_SHELL_COST,
                "cover_used": cover_used,
                "cover_daily_limit": DAILY_COVER_MAX,
                "cover_daily_remaining": max(0, DAILY_COVER_MAX - cover_used),
                "cover_shell_cost": COVER_SHELL_COST,
            },
            "streak": {
                "current": current_streak,
                "longest": longest_streak,
                "attended_today": last_attend_date == date_str,
                "next_milestone": 3 if current_streak < 3 else 7,
                "day3_bonus": 2,
                "day7_bonus": 4,
            },
            "missions": missions_list,
            "remaining_missions_count": sum(
                1 for m in missions_list if not m["completed"] and m.get("app_supported", True)
            ),
        }

    def get_status(
        self, user_id: str, now_dt: datetime | None = None, *, is_admin: bool = False
    ) -> dict[str, Any]:
        now_kst = _to_kst_dt(now_dt)
        date_str = now_kst.strftime("%Y-%m-%d")
        with self._lock:
            with self._open_repo() as repo:
                repo.preload(user_id, date_str)
                return self._build_status_payload(repo, user_id, now_kst, is_admin=is_admin)

    def complete_mission(
        self,
        user_id: str,
        mission_key: str,
        now_dt: datetime | None = None,
        *,
        is_admin: bool = False,
    ) -> dict[str, Any]:
        m_def = _MISSION_BY_KEY.get(mission_key)
        if not m_def:
            raise EconomyError("invalid_mission", f"알 수 없는 미션 키입니다: {mission_key}", 400)

        now_kst = _to_kst_dt(now_dt)
        date_str = now_kst.strftime("%Y-%m-%d")
        iso_now = now_kst.isoformat()

        with self._lock:
            with self._open_repo() as repo:
                repo.preload(user_id, date_str)
                tokens, _, expired_shells_now, _, _, _ = self._ensure_wallet_and_expire(
                    repo, user_id, now_kst
                )
                pass_row = self._ensure_daily_pass(repo, user_id, date_str, iso_now)

                if repo.get_mission(user_id, date_str, mission_key) is not None:
                    economy = self._build_status_payload(
                        repo, user_id, now_kst, expired_shells_recently=expired_shells_now, is_admin=is_admin
                    )
                    return {
                        "already_completed": True,
                        "awarded_shells": 0,
                        "streak_bonus_shells": 0,
                        "master_bonus_added": 0,
                        "capped": tokens >= MAX_MISSION_SHELLS,
                        "economy": economy,
                    }

                streak_bonus = 0
                if mission_key == "attendance":
                    streak_row = repo.get_streak(user_id)
                    yesterday_str = (now_kst - timedelta(days=1)).strftime("%Y-%m-%d")
                    if streak_row and streak_row.get("last_attend_date") == date_str:
                        new_streak = int(streak_row.get("current_streak") or 1)
                        longest = int(streak_row.get("longest_streak") or new_streak)
                    elif streak_row and streak_row.get("last_attend_date") == yesterday_str:
                        prev_s = int(streak_row.get("current_streak") or 0)
                        new_streak = (prev_s % 7) + 1 if prev_s >= 7 else prev_s + 1
                        longest = max(int(streak_row.get("longest_streak") or 0), new_streak)
                    else:
                        new_streak = 1
                        longest = max(int((streak_row or {}).get("longest_streak") or 0), 1)
                    if new_streak == 7:
                        streak_bonus = 4
                    elif new_streak == 3:
                        streak_bonus = 2
                    repo.upsert_streak(user_id, new_streak, longest, date_str, iso_now)

                base_reward = int(m_def["reward_shells"])
                master_bonus_add = int(m_def["reward_master_bonus"])
                repo.insert_mission(user_id, date_str, mission_key, base_reward, master_bonus_add, iso_now)

                if master_bonus_add > 0:
                    repo.upsert_daily_pass(
                        user_id,
                        date_str,
                        int(pass_row["single_used"]),
                        int(pass_row["master_used"]),
                        int(pass_row["master_bonus"]) + master_bonus_add,
                        int(pass_row["deep_coach_used"]),
                        int(pass_row["title_used"]),
                        int(pass_row["cover_used"]),
                        iso_now,
                    )

                granted = self._grant_shells_lot(
                    repo, user_id, tokens, base_reward + streak_bonus, f"mission:{mission_key}", now_kst
                )
                economy = self._build_status_payload(
                    repo, user_id, now_kst, expired_shells_recently=expired_shells_now, is_admin=is_admin
                )
                return {
                    "already_completed": False,
                    "awarded_shells": granted,
                    "streak_bonus_shells": streak_bonus,
                    "master_bonus_added": master_bonus_add,
                    "capped": granted < (base_reward + streak_bonus),
                    "economy": economy,
                }

    def _evaluate_consume_plan(
        self,
        pass_row: dict[str, Any],
        tokens: int,
        feature: FeatureKey,
        *,
        is_admin: bool,
    ) -> tuple[str, int, dict[str, int]]:
        single_used = int(pass_row.get("single_used") or 0)
        master_used = int(pass_row.get("master_used") or 0)
        master_bonus = int(pass_row.get("master_bonus") or 0)
        deep_used = int(pass_row.get("deep_coach_used") or 0)
        title_used = int(pass_row.get("title_used") or 0)
        cover_used = int(pass_row.get("cover_used") or 0)

        next_cols = {
            "single_used": single_used,
            "master_used": master_used,
            "master_bonus": master_bonus,
            "deep_coach_used": deep_used,
            "title_used": title_used,
            "cover_used": cover_used,
        }

        if feature not in (
            "single_analysis",
            "mastering",
            "deep_coach",
            "title_picker",
            "album_cover",
        ):
            raise EconomyError("invalid_feature", "지원하지 않는 기능입니다.", 400)

        if is_admin:
            return "admin", 0, next_cols

        if feature == "single_analysis":
            if single_used >= DAILY_SINGLE_LIMIT:
                raise EconomyError(
                    "daily_limit_reached",
                    f"오늘 1곡 기본 분석 한도({DAILY_SINGLE_LIMIT}회)를 모두 사용했습니다. 내일 0시(KST)에 리셋됩니다.",
                    429,
                )
            next_cols["single_used"] = single_used + 1
            return "daily_pass", 0, next_cols

        if feature == "mastering":
            free_total = DAILY_MASTER_BASE + master_bonus
            next_cols["master_used"] = master_used + 1
            if master_used < free_total:
                return "daily_pass", 0, next_cols
            if tokens < MASTER_EXTRA_SHELL_COST:
                raise EconomyError(
                    "insufficient_shells",
                    f"오늘 마스터링 무료 횟수를 모두 사용했습니다. 추가 이용에는 미션 조개 {MASTER_EXTRA_SHELL_COST}개가 필요합니다.",
                    402,
                )
            return "mission_shells", MASTER_EXTRA_SHELL_COST, next_cols

        if feature == "deep_coach":
            if deep_used >= DAILY_DEEP_COACH_MAX:
                raise EconomyError(
                    "daily_limit_reached",
                    f"Deep Coach는 하루 최대 {DAILY_DEEP_COACH_MAX}회까지 이용할 수 있습니다. 내일 0시(KST)에 리셋됩니다.",
                    429,
                )
            next_cols["deep_coach_used"] = deep_used + 1
            if deep_used < DAILY_DEEP_COACH_FREE:
                return "daily_pass", 0, next_cols
            if tokens < DEEP_COACH_SHELL_COST:
                raise EconomyError(
                    "insufficient_shells",
                    f"Deep Coach 추가 이용에는 미션 조개 {DEEP_COACH_SHELL_COST}개가 필요합니다. 오늘의 미션으로 조개를 모아보세요.",
                    402,
                )
            return "mission_shells", DEEP_COACH_SHELL_COST, next_cols

        if feature == "title_picker":
            if tokens < TITLE_SHELL_COST:
                raise EconomyError(
                    "insufficient_shells",
                    f"타이틀 선정에는 미션 조개 {TITLE_SHELL_COST}개가 필요합니다. 오늘의 미션으로 조개를 모아보세요.",
                    402,
                )
            next_cols["title_used"] = title_used + 1
            return "mission_shells", TITLE_SHELL_COST, next_cols

        # album_cover
        if cover_used >= DAILY_COVER_MAX:
            raise EconomyError(
                "daily_limit_reached",
                "AI 앨범 커버는 조개를 보유해도 하루 최대 1회만 생성할 수 있습니다. 내일 0시(KST)에 리셋됩니다.",
                429,
            )
        if tokens < COVER_SHELL_COST:
            raise EconomyError(
                "insufficient_shells",
                f"AI 앨범 커버 생성에는 미션 조개 {COVER_SHELL_COST}개가 필요합니다.",
                402,
            )
        next_cols["cover_used"] = cover_used + 1
        return "mission_shells", COVER_SHELL_COST, next_cols

    def verify_can_use(
        self,
        user_id: str,
        feature: FeatureKey,
        now_dt: datetime | None = None,
        *,
        is_admin: bool = False,
    ) -> dict[str, Any]:
        """Pre-flight quota and balance check without mutating passes or shells."""
        now_kst = _to_kst_dt(now_dt)
        date_str = now_kst.strftime("%Y-%m-%d")
        iso_now = now_kst.isoformat()

        with self._lock:
            with self._open_repo() as repo:
                repo.preload(user_id, date_str)
                tokens, _, _, _, _, _ = self._ensure_wallet_and_expire(repo, user_id, now_kst)
                pass_row = self._ensure_daily_pass(repo, user_id, date_str, iso_now)
                used_source, expected_cost, _ = self._evaluate_consume_plan(
                    pass_row, tokens, feature, is_admin=is_admin
                )
                return {
                    "allowed": True,
                    "user_id": user_id,
                    "feature": feature,
                    "used_source": used_source,
                    "expected_shells": expected_cost,
                    "tokens": tokens,
                    "is_admin": bool(is_admin),
                }

    def consume_feature(
        self,
        user_id: str,
        feature: FeatureKey,
        now_dt: datetime | None = None,
        *,
        is_admin: bool = False,
    ) -> dict[str, Any]:
        now_kst = _to_kst_dt(now_dt)
        date_str = now_kst.strftime("%Y-%m-%d")
        iso_now = now_kst.isoformat()

        with self._lock:
            with self._open_repo() as repo:
                repo.preload(user_id, date_str)
                tokens, _, expired_shells_now, _, _, _ = self._ensure_wallet_and_expire(
                    repo, user_id, now_kst
                )
                pass_row = self._ensure_daily_pass(repo, user_id, date_str, iso_now)
                used_source, shells_spent, next_cols = self._evaluate_consume_plan(
                    pass_row, tokens, feature, is_admin=is_admin
                )

                if is_admin:
                    economy = self._build_status_payload(
                        repo, user_id, now_kst, expired_shells_recently=expired_shells_now, is_admin=True
                    )
                    return {
                        "allowed": True,
                        "feature": feature,
                        "used_source": "admin",
                        "shells_spent": 0,
                        "economy": economy,
                    }

                repo.upsert_daily_pass(
                    user_id,
                    date_str,
                    next_cols["single_used"],
                    next_cols["master_used"],
                    next_cols["master_bonus"],
                    next_cols["deep_coach_used"],
                    next_cols["title_used"],
                    next_cols["cover_used"],
                    iso_now,
                )

                if shells_spent > 0:
                    self._spend_lots_fifo(repo, user_id, shells_spent, now_kst, iso_now)
                else:
                    repo.upsert_wallet(user_id, tokens, iso_now, iso_now)

                economy = self._build_status_payload(
                    repo, user_id, now_kst, expired_shells_recently=expired_shells_now, is_admin=False
                )
                return {
                    "allowed": True,
                    "feature": feature,
                    "used_source": used_source,
                    "shells_spent": shells_spent,
                    "economy": economy,
                }

    def refund_feature(
        self,
        user_id: str,
        feature: FeatureKey,
        shells_spent: int = 0,
        now_dt: datetime | None = None,
        *,
        is_admin: bool = False,
    ) -> dict[str, Any]:
        now_kst = _to_kst_dt(now_dt)
        date_str = now_kst.strftime("%Y-%m-%d")
        iso_now = now_kst.isoformat()
        col_map = {
            "single_analysis": "single_used",
            "mastering": "master_used",
            "deep_coach": "deep_coach_used",
            "title_picker": "title_used",
            "album_cover": "cover_used",
        }
        col = col_map.get(feature)
        if not col:
            raise EconomyError("invalid_feature", "지원하지 않는 기능입니다.", 400)

        safe_refund = max(0, min(MAX_MISSION_SHELLS, int(shells_spent)))
        with self._lock:
            with self._open_repo() as repo:
                repo.preload(user_id, date_str)
                tokens, _, _, _, _, _ = self._ensure_wallet_and_expire(repo, user_id, now_kst)
                pass_row = self._ensure_daily_pass(repo, user_id, date_str, iso_now)

                if is_admin:
                    economy = self._build_status_payload(repo, user_id, now_kst, is_admin=True)
                    return {"refunded": False, "economy": economy}

                cols = {
                    "single_used": int(pass_row.get("single_used") or 0),
                    "master_used": int(pass_row.get("master_used") or 0),
                    "master_bonus": int(pass_row.get("master_bonus") or 0),
                    "deep_coach_used": int(pass_row.get("deep_coach_used") or 0),
                    "title_used": int(pass_row.get("title_used") or 0),
                    "cover_used": int(pass_row.get("cover_used") or 0),
                }
                if cols[col] > 0:
                    cols[col] -= 1
                    repo.upsert_daily_pass(
                        user_id,
                        date_str,
                        cols["single_used"],
                        cols["master_used"],
                        cols["master_bonus"],
                        cols["deep_coach_used"],
                        cols["title_used"],
                        cols["cover_used"],
                        iso_now,
                    )

                if safe_refund > 0:
                    self._grant_shells_lot(repo, user_id, tokens, safe_refund, f"refund:{feature}", now_kst)

                economy = self._build_status_payload(repo, user_id, now_kst, is_admin=False)
                return {"refunded": True, "economy": economy}


HUB_ECONOMY = HubEconomyService()
