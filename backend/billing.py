"""
KKIRI AI — Google Play TWA In-App Billing & Server-Side Receipt Verification

Handles:
- Authoritative shell pack SKU catalog (kkiri_shells_10 / 30 / 100)
- Supabase Auth JWT verification (/auth/v1/user)
- Google Play Developer API (androidpublisher v3) purchase verification & consumption
- Atomic server-only Supabase RPC crediting (credit_purchased_shells via service_role)
- User purchase ledger retrieval (RLS-scoped via user JWT)
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from fastapi import HTTPException

_HERE_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _HERE_DIR.parent

_PLAY_ANDROIDPUBLISHER_SCOPE = "https://www.googleapis.com/auth/androidpublisher"
_PLAY_API_BASE = "https://androidpublisher.googleapis.com/androidpublisher/v3"

SHELL_PRODUCTS: dict[str, dict[str, Any]] = {
    "kkiri_shells_10": {
        "product_id": "kkiri_shells_10",
        "shells": 10,
        "name_ko": "조개 10개",
        "name_en": "10 Shells",
        "badge": "",
        "fallback_price_krw": 3300,
        "fallback_price_usd": "2.49",
        "unit_note_ko": "끼리 커피값",
        "unit_note_en": "KKIRI's Coffee",
    },
    "kkiri_shells_30": {
        "product_id": "kkiri_shells_30",
        "shells": 30,
        "name_ko": "조개 30개",
        "name_en": "30 Shells",
        "badge": "BEST",
        "fallback_price_krw": 8800,
        "fallback_price_usd": "6.99",
        "unit_note_ko": "끼리 간식값",
        "unit_note_en": "KKIRI's Snack",
    },
    "kkiri_shells_100": {
        "product_id": "kkiri_shells_100",
        "shells": 100,
        "name_ko": "조개 100개",
        "name_en": "100 Shells",
        "badge": "",
        "fallback_price_krw": 24900,
        "fallback_price_usd": "18.99",
        "unit_note_ko": "끼리 밥값",
        "unit_note_en": "KKIRI's Meal",
    },
    "kkiri_shells_300": {
        "product_id": "kkiri_shells_300",
        "shells": 300,
        "name_ko": "조개 300개",
        "name_en": "300 Shells",
        "badge": "",
        "fallback_price_krw": 50000,
        "fallback_price_usd": "36.99",
        "unit_note_ko": "끼리 장비값",
        "unit_note_en": "KKIRI's Studio Gear",
    },
}

_TOKEN_CACHE_LOCK = threading.Lock()
_TOKEN_CACHE: dict[str, Any] = {
    "sa_digest": "",
    "access_token": "",
    "expires_at": 0.0,
}


def _parse_env_file(path: Path) -> dict[str, str]:
    parsed: dict[str, str] = {}
    if not path.exists():
        return parsed
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            parsed[k.strip()] = v.strip().strip('"').strip("'")
    return parsed


def load_billing_config() -> dict[str, Any]:
    """Load Supabase and Google Play billing config from environment and local .env fallback."""
    backend_env = _parse_env_file(_HERE_DIR / ".env")
    frontend_env = _parse_env_file(_ROOT_DIR / "frontend" / ".env")

    def _pick(*keys: str) -> str:
        for k in keys:
            val = os.environ.get(k) or backend_env.get(k) or frontend_env.get(k)
            if val:
                return val.strip()
        return ""

    allow_mock_raw = _pick("BILLING_ALLOW_MOCK").lower()
    return {
        "supabase_url": (
            _pick("SUPABASE_URL", "VITE_SUPABASE_URL")
            or "https://jinythhqgbrklnbabklx.supabase.co"
        ).rstrip("/"),
        "supabase_anon_key": (
            _pick("SUPABASE_ANON_KEY", "VITE_SUPABASE_ANON_KEY")
            or "sb_publishable_5HKAt-NGu7RufucCGEEbLw_A-cblrIq"
        ),
        "supabase_service_role_key": _pick("SUPABASE_SERVICE_ROLE_KEY"),
        "google_play_package_name": _pick("GOOGLE_PLAY_PACKAGE_NAME") or "com.kkiriai.app",
        "google_play_sa_json": _pick("GOOGLE_PLAY_SERVICE_ACCOUNT_JSON"),
        "billing_admin_secret": _pick("BILLING_ADMIN_SECRET"),
        "mock_mode": allow_mock_raw == "true",
    }


def get_catalog_payload() -> dict[str, Any]:
    """Return authoritative SKU list and billing readiness metadata."""
    cfg = load_billing_config()
    google_play_configured = bool(cfg["google_play_sa_json"])
    supabase_service_configured = bool(cfg["supabase_service_role_key"])
    mock_mode = bool(cfg["mock_mode"])
    billing_ready = bool(supabase_service_configured and (google_play_configured or mock_mode))
    return {
        "status": "success",
        "package_name": cfg["google_play_package_name"],
        "billing_ready": billing_ready,
        "google_play_configured": google_play_configured,
        "supabase_service_configured": supabase_service_configured,
        "mock_mode": mock_mode,
        "products": [dict(item) for item in SHELL_PRODUCTS.values()],
    }


def _http_json_request(
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: float = 12.0,
) -> tuple[int, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req_headers = dict(headers or {})
    if payload is not None and "Content-Type" not in req_headers:
        req_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="ignore")
        return resp.status, (json.loads(raw) if raw else None)


def verify_supabase_user(bearer_token: str) -> dict[str, Any]:
    """Verify Supabase access token via /auth/v1/user so new users without wallets work cleanly."""
    clean_token = (bearer_token or "").strip()
    if not clean_token or clean_token.count(".") != 2:
        raise HTTPException(status_code=401, detail="로그인이 필요한 기능입니다.")

    cfg = load_billing_config()
    if not cfg["supabase_url"] or not cfg["supabase_anon_key"]:
        raise HTTPException(status_code=500, detail="Supabase server configuration missing")

    url = f"{cfg['supabase_url']}/auth/v1/user"
    headers = {
        "apikey": cfg["supabase_anon_key"],
        "Authorization": f"Bearer {clean_token}",
    }
    try:
        _, user_obj = _http_json_request(url, method="GET", headers=headers, timeout=12.0)
    except urllib.error.HTTPError as e:
        if e.code in (400, 401, 403):
            raise HTTPException(status_code=401, detail="로그인이 필요하거나 세션이 만료되었습니다.") from e
        raise HTTPException(status_code=502, detail=f"Supabase auth error (HTTP {e.code})") from e
    except Exception as e:
        raise HTTPException(status_code=502, detail="인증 서버 연결 중 오류가 발생했습니다.") from e

    if not isinstance(user_obj, dict) or not user_obj.get("id"):
        raise HTTPException(status_code=401, detail="유효한 사용자 세션을 확인할 수 없습니다.")

    return {
        "user_id": str(user_obj["id"]),
        "email": str(user_obj.get("email") or ""),
    }


def _parse_service_account_info(sa_json_str: str) -> dict[str, Any]:
    raw = (sa_json_str or "").strip()
    if not raw:
        raise HTTPException(
            status_code=503,
            detail="Google Play 결제 검증 서버 설정이 아직 완료되지 않았습니다.",
        )

    decoded_text = raw
    if not raw.startswith("{"):
        try:
            decoded_text = base64.b64decode(raw).decode("utf-8")
        except Exception as e:
            raise HTTPException(
                status_code=503,
                detail="Google Play 서비스 계정 키 형식이 올바르지 않습니다.",
            ) from e

    try:
        info = json.loads(decoded_text)
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail="Google Play 서비스 계정 JSON 파싱에 실패했습니다.",
        ) from e

    if not isinstance(info, dict) or not info.get("client_email") or not info.get("private_key"):
        raise HTTPException(
            status_code=503,
            detail="Google Play 서비스 계정 JSON 필수 필드가 누락되었습니다.",
        )
    return info


def _mint_google_play_access_token(sa_json_str: str) -> str:
    """Mint and cache an OAuth2 access token for Google Play Android Publisher API."""
    sa_digest = hashlib.sha256((sa_json_str or "").encode("utf-8")).hexdigest()
    now = time.time()
    with _TOKEN_CACHE_LOCK:
        if (
            _TOKEN_CACHE["sa_digest"] == sa_digest
            and _TOKEN_CACHE["access_token"]
            and now < (_TOKEN_CACHE["expires_at"] - 60.0)
        ):
            return str(_TOKEN_CACHE["access_token"])

    info = _parse_service_account_info(sa_json_str)

    try:
        from google.auth.transport.requests import Request as GoogleAuthRequest
        from google.oauth2 import service_account
    except ImportError as e:
        raise HTTPException(
            status_code=503,
            detail="google-auth 패키지가 설치되어 있지 않아 결제를 검증할 수 없습니다.",
        ) from e

    try:
        creds = service_account.Credentials.from_service_account_info(
            info,
            scopes=[_PLAY_ANDROIDPUBLISHER_SCOPE],
        )
        creds.refresh(GoogleAuthRequest())
    except Exception as e:
        print(f"[billing] Google Play OAuth token error: {e}")
        raise HTTPException(
            status_code=502,
            detail="Google Play 인증 토큰 발급 중 오류가 발생했습니다.",
        ) from e

    token = str(getattr(creds, "token", "") or "")
    if not token:
        raise HTTPException(status_code=502, detail="Google Play OAuth 토큰이 비어 있습니다.")

    expires_at = now + 3000.0
    expiry_dt = getattr(creds, "expiry", None)
    if expiry_dt is not None:
        try:
            expires_at = float(expiry_dt.timestamp())
        except Exception:
            pass

    with _TOKEN_CACHE_LOCK:
        _TOKEN_CACHE["sa_digest"] = sa_digest
        _TOKEN_CACHE["access_token"] = token
        _TOKEN_CACHE["expires_at"] = expires_at

    return token


def verify_google_play_receipt(product_id: str, purchase_token: str) -> dict[str, Any]:
    """Verify an in-app product purchaseToken against Google Play Developer API."""
    clean_pid = (product_id or "").strip()
    clean_token = (purchase_token or "").strip()
    if clean_pid not in SHELL_PRODUCTS:
        raise HTTPException(status_code=400, detail=f"지원하지 않는 조개 상품입니다: {clean_pid}")
    if not clean_token:
        raise HTTPException(status_code=400, detail="결제 토큰(purchase_token)이 비어 있습니다.")

    cfg = load_billing_config()
    if cfg["mock_mode"] and clean_token.startswith("mock_"):
        digest = hashlib.sha1(clean_token.encode("utf-8")).hexdigest()[:12].upper()
        mock_raw = {
            "kind": "androidpublisher#productPurchase",
            "purchaseState": 0,
            "consumptionState": 0,
            "acknowledgementState": 0,
            "orderId": f"MOCK.{clean_pid}.{digest}",
            "mock": True,
        }
        return {
            "order_id": mock_raw["orderId"],
            "purchase_state": 0,
            "consumption_state": 0,
            "acknowledgement_state": 0,
            "raw": mock_raw,
        }

    sa_json = cfg["google_play_sa_json"]
    if not sa_json:
        raise HTTPException(
            status_code=503,
            detail="Google Play 결제 검증 서버 설정이 아직 완료되지 않았습니다.",
        )

    access_token = _mint_google_play_access_token(sa_json)
    pkg = urllib.parse.quote(cfg["google_play_package_name"], safe="")
    sku = urllib.parse.quote(clean_pid, safe="")
    tok = urllib.parse.quote(clean_token, safe="")
    url = f"{_PLAY_API_BASE}/applications/{pkg}/purchases/products/{sku}/tokens/{tok}"

    try:
        _, raw_resp = _http_json_request(
            url,
            method="GET",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=15.0,
        )
    except urllib.error.HTTPError as e:
        if e.code in (400, 404, 410):
            raise HTTPException(status_code=400, detail="유효하지 않거나 만료된 Google Play 결제 영수증입니다.") from e
        if e.code in (401, 403):
            raise HTTPException(status_code=502, detail="Google Play API 권한 검증에 실패했습니다.") from e
        raise HTTPException(status_code=502, detail=f"Google Play 영수증 조회 오류 (HTTP {e.code})") from e
    except HTTPException:
        raise
    except Exception as e:
        print(f"[billing] Google Play receipt connect error: {e}")
        raise HTTPException(status_code=502, detail="Google Play 서버 연결 중 오류가 발생했습니다.") from e

    if not isinstance(raw_resp, dict):
        raise HTTPException(status_code=502, detail="Google Play 영수증 응답 형식이 올바르지 않습니다.")

    purchase_state = int(raw_resp.get("purchaseState", -1))
    if purchase_state == 1:
        raise HTTPException(status_code=400, detail="취소된 Google Play 결제입니다.")
    if purchase_state == 2:
        raise HTTPException(
            status_code=409,
            detail="결제 승인 대기 중입니다. 승인 완료 후 다시 확인해 주세요.",
        )
    if purchase_state != 0:
        raise HTTPException(
            status_code=400,
            detail=f"완료되지 않은 결제 상태입니다 (purchaseState={purchase_state}).",
        )

    return {
        "order_id": str(raw_resp.get("orderId") or ""),
        "purchase_state": purchase_state,
        "consumption_state": int(raw_resp.get("consumptionState", 0)),
        "acknowledgement_state": int(raw_resp.get("acknowledgementState", 0)),
        "raw": raw_resp,
    }


def consume_google_play_receipt(product_id: str, purchase_token: str) -> bool:
    """Best-effort Google Play product consumption so the consumable SKU can be repurchased."""
    clean_pid = (product_id or "").strip()
    clean_token = (purchase_token or "").strip()
    cfg = load_billing_config()
    if cfg["mock_mode"] and clean_token.startswith("mock_"):
        return True

    sa_json = cfg["google_play_sa_json"]
    if not sa_json:
        return False

    try:
        access_token = _mint_google_play_access_token(sa_json)
        pkg = urllib.parse.quote(cfg["google_play_package_name"], safe="")
        sku = urllib.parse.quote(clean_pid, safe="")
        tok = urllib.parse.quote(clean_token, safe="")
        url = f"{_PLAY_API_BASE}/applications/{pkg}/purchases/products/{sku}/tokens/{tok}:consume"
        _http_json_request(
            url,
            method="POST",
            headers={"Authorization": f"Bearer {access_token}"},
            payload={},
            timeout=12.0,
        )
        return True
    except Exception as e:
        print(f"[billing] Google Play consume 경고 (이미 조개 지급 완료 가능): {e}")
        return False


def credit_shells_atomic(
    *,
    user_id: str,
    product_id: str,
    purchase_token: str,
    order_id: str,
    shells: int,
    price_amount_micros: int | None = None,
    currency_code: str | None = None,
    raw_receipt: dict[str, Any] | None = None,
    provider: str = "google_play",
) -> dict[str, Any]:
    """Credit purchased shells atomically via Supabase service_role RPC credit_purchased_shells."""
    cfg = load_billing_config()
    service_key = cfg["supabase_service_role_key"]
    if not service_key:
        raise HTTPException(
            status_code=503,
            detail="Supabase 서비스 롤 키가 설정되지 않아 결제를 적립할 수 없습니다.",
        )

    url = f"{cfg['supabase_url']}/rest/v1/rpc/credit_purchased_shells"
    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
    }
    rpc_payload = {
        "p_user_id": user_id,
        "p_provider": provider,
        "p_product_id": product_id,
        "p_purchase_token": purchase_token,
        "p_order_id": order_id or None,
        "p_shells": int(shells),
        "p_price_amount_micros": price_amount_micros,
        "p_currency_code": currency_code or None,
        "p_raw_receipt": raw_receipt,
    }

    try:
        _, res = _http_json_request(url, method="POST", headers=headers, payload=rpc_payload, timeout=12.0)
    except urllib.error.HTTPError as e:
        err_txt = ""
        try:
            err_txt = e.read().decode("utf-8", errors="ignore")
        except Exception:
            pass
        print(f"[billing] credit_purchased_shells HTTP {e.code}: {err_txt[:200]}")
        raise HTTPException(
            status_code=502,
            detail=f"조개 충전 DB 처리 오류가 발생했습니다. (HTTP {e.code})",
        ) from e
    except Exception as e:
        print(f"[billing] credit_purchased_shells connect error: {e}")
        raise HTTPException(status_code=502, detail="조개 충전 DB 연결 중 오류가 발생했습니다.") from e

    if isinstance(res, dict) and res.get("blocked"):
        raise HTTPException(
            status_code=403,
            detail=str(res.get("message") or "부정 환불 이력으로 결제가 제한된 계정입니다. 1:1 고객센터에 문의해 주세요."),
        )

    if not isinstance(res, dict) or not res.get("ok"):
        raise HTTPException(status_code=502, detail="조개 충전 RPC 응답이 올바르지 않습니다.")

    return {
        "ok": True,
        "already_credited": bool(res.get("already_credited", False)),
        "shells_added": int(res.get("shells_added", 0)),
        "tokens_remaining": int(res.get("tokens", 0)),
    }


def verify_and_credit_google_play_purchase(
    *,
    bearer_token: str,
    product_id: str,
    purchase_token: str,
    price_amount_micros: int | None = None,
    currency_code: str | None = None,
    terms_version: str | None = None,
) -> dict[str, Any]:
    """Full server-side checkout verification and idempotent shell credit pipeline."""
    user = verify_supabase_user(bearer_token)
    clean_pid = (product_id or "").strip()
    clean_token = (purchase_token or "").strip()
    if clean_pid not in SHELL_PRODUCTS:
        raise HTTPException(status_code=400, detail=f"지원하지 않는 조개 상품입니다: {clean_pid}")

    # Server-authoritative shell quantity (never trust client-supplied shell count)
    authoritative_shells = int(SHELL_PRODUCTS[clean_pid]["shells"])

    receipt = verify_google_play_receipt(clean_pid, clean_token)
    raw_receipt = dict(receipt.get("raw") or {})
    clean_terms = (terms_version or "").strip()
    if clean_terms:
        raw_receipt["_client_consent"] = {
            "terms_version": clean_terms[:64],
            "accepted_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }

    credit_res = credit_shells_atomic(
        user_id=user["user_id"],
        product_id=clean_pid,
        purchase_token=clean_token,
        order_id=receipt["order_id"],
        shells=authoritative_shells,
        price_amount_micros=price_amount_micros,
        currency_code=currency_code,
        raw_receipt=raw_receipt,
        provider="google_play",
    )

    # Consume after crediting so duplicate verification never loses tokens on consume failure
    consume_google_play_receipt(clean_pid, clean_token)

    return {
        "status": "success",
        "ok": True,
        "product_id": clean_pid,
        "order_id": receipt["order_id"],
        "shells_added": credit_res["shells_added"],
        "tokens_remaining": credit_res["tokens_remaining"],
        "already_credited": credit_res["already_credited"],
    }


def fetch_purchase_history(bearer_token: str, limit: int = 20) -> list[dict[str, Any]]:
    """Fetch user's own shell purchase history via Supabase REST with RLS."""
    verify_supabase_user(bearer_token)
    cfg = load_billing_config()
    safe_limit = max(1, min(int(limit or 20), 50))
    url = (
        f"{cfg['supabase_url']}/rest/v1/shell_purchases"
        f"?select=id,product_id,order_id,shells_granted,price_amount_micros,currency_code,status,provider,created_at"
        f"&order=created_at.desc&limit={safe_limit}"
    )
    headers = {
        "apikey": cfg["supabase_anon_key"],
        "Authorization": f"Bearer {bearer_token.strip()}",
    }
    try:
        _, rows = _http_json_request(url, method="GET", headers=headers, timeout=10.0)
    except urllib.error.HTTPError as e:
        err_body = ""
        try:
            err_body = e.read().decode("utf-8", errors="ignore")
        except Exception:
            pass
        if e.code == 404 or "shell_purchases" in err_body or "42P01" in err_body or "PGRST205" in err_body:
            return []
        if e.code in (401, 403):
            raise HTTPException(status_code=401, detail="세션이 만료되었습니다. 다시 로그인해 주세요.") from e
        raise HTTPException(status_code=502, detail=f"충전 내역 조회 오류 (HTTP {e.code})") from e
    except Exception as e:
        print(f"[billing] fetch_purchase_history connect error: {e}")
        raise HTTPException(status_code=502, detail="충전 내역 조회 연결 중 오류가 발생했습니다.") from e

    return rows if isinstance(rows, list) else []


def revoke_purchase_in_supabase(purchase_token: str, status: str = "refunded") -> dict[str, Any]:
    """Revoke a refunded/voided purchase in Supabase via service_role RPC revoke_purchased_shells."""
    cfg = load_billing_config()
    service_key = cfg["supabase_service_role_key"]
    if not service_key:
        raise HTTPException(
            status_code=503,
            detail="Supabase 서비스 롤 키가 설정되지 않아 환불 회수를 처리할 수 없습니다.",
        )

    url = f"{cfg['supabase_url']}/rest/v1/rpc/revoke_purchased_shells"
    headers = {
        "apikey": service_key,
        "Authorization": f"Bearer {service_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "p_purchase_token": (purchase_token or "").strip(),
        "p_status": status if status in ("refunded", "revoked") else "refunded",
    }
    try:
        _, res = _http_json_request(url, method="POST", headers=headers, payload=payload, timeout=12.0)
    except urllib.error.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"환불 회수 DB 처리 오류 (HTTP {e.code})") from e
    except Exception as e:
        print(f"[billing] revoke_purchased_shells connect error: {e}")
        raise HTTPException(status_code=502, detail="환불 회수 DB 연결 중 오류가 발생했습니다.") from e

    return res if isinstance(res, dict) else {"ok": False}


def sync_google_play_voided_purchases(max_results: int = 100) -> dict[str, Any]:
    """Poll Google Play Voided Purchases API and revoke/block any refunded orders in Supabase."""
    cfg = load_billing_config()
    if not cfg["google_play_sa_json"] or not cfg["supabase_service_role_key"]:
        raise HTTPException(
            status_code=503,
            detail="Google Play 또는 Supabase 서비스 설정이 완료되지 않았습니다.",
        )

    access_token = _mint_google_play_access_token(cfg["google_play_sa_json"])
    pkg = urllib.parse.quote(cfg["google_play_package_name"], safe="")
    safe_max = max(1, min(int(max_results or 100), 1000))
    url = f"{_PLAY_API_BASE}/applications/{pkg}/purchases/voidedpurchases?maxResults={safe_max}"

    try:
        _, raw_resp = _http_json_request(
            url,
            method="GET",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=15.0,
        )
    except urllib.error.HTTPError as e:
        raise HTTPException(status_code=502, detail=f"Google Play Voided Purchases 조회 오류 (HTTP {e.code})") from e
    except HTTPException:
        raise
    except Exception as e:
        print(f"[billing] voidedpurchases connect error: {e}")
        raise HTTPException(status_code=502, detail="Google Play 연결 중 오류가 발생했습니다.") from e

    voided_list = raw_resp.get("voidedPurchases") if isinstance(raw_resp, dict) else None
    if not isinstance(voided_list, list):
        voided_list = []

    revoked_count = 0
    unrecovered_total = 0
    items: list[dict[str, Any]] = []

    for entry in voided_list:
        if not isinstance(entry, dict):
            continue
        token = str(entry.get("purchaseToken") or "").strip()
        if not token:
            continue
        res = revoke_purchase_in_supabase(token, "refunded")
        if res.get("ok"):
            revoked_count += 1
            unrecovered = int(res.get("unrecovered_shells") or 0)
            unrecovered_total += unrecovered
            items.append(
                {
                    "order_id": entry.get("orderId") or "",
                    "shells_revoked": int(res.get("shells_revoked") or 0),
                    "unrecovered_shells": unrecovered,
                    "billing_blocked": bool(res.get("billing_blocked", False)),
                }
            )

    return {
        "status": "success",
        "checked": len(voided_list),
        "revoked_count": revoked_count,
        "unrecovered_total": unrecovered_total,
        "items": items,
    }
