"""Google Play billing and title-picker shell endpoints."""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel

from runtime import (
    DEEP_COACH_GUARD,
    TITLE_SHELL_COST,
    check_billing_quota,
    extract_bearer_token,
    get_client_ip,
    hash_claim_token,
)

from billing import (
    fetch_purchase_history as _fetch_billing_history,
    get_catalog_payload as _get_billing_catalog,
    load_billing_config as _load_billing_config,
    sync_google_play_voided_purchases as _sync_voided_purchases,
    verify_and_credit_google_play_purchase as _verify_and_credit_google_play,
)

router = APIRouter(tags=["billing"])


class GooglePlayVerifyRequest(BaseModel):
    product_id: str
    purchase_token: str
    price_amount_micros: int | None = None
    currency_code: str | None = None
    terms_version: str | None = None


@router.get("/api/billing/catalog")
async def get_billing_catalog():
    return _get_billing_catalog()


@router.post("/api/billing/google-play/verify")
async def verify_google_play_purchase_endpoint(
    payload: GooglePlayVerifyRequest,
    request: Request,
    authorization: str | None = Header(default=None),
):
    check_billing_quota(get_client_ip(request))
    bearer = extract_bearer_token(authorization)
    return _verify_and_credit_google_play(
        bearer_token=bearer,
        product_id=payload.product_id,
        purchase_token=payload.purchase_token,
        price_amount_micros=payload.price_amount_micros,
        currency_code=payload.currency_code,
        terms_version=payload.terms_version,
    )


@router.get("/api/billing/history")
async def get_billing_history(
    request: Request,
    limit: int = 20,
    authorization: str | None = Header(default=None),
):
    check_billing_quota(get_client_ip(request))
    bearer = extract_bearer_token(authorization)
    items = _fetch_billing_history(bearer_token=bearer, limit=limit)
    return {"status": "success", "items": items}


@router.post("/api/billing/google-play/sync-voided")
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


@router.post("/api/analysis-reward")
async def claim_analysis_reward_endpoint(
    request: Request,
    authorization: str | None = Header(default=None),
    x_kkiri_device: str | None = Header(default=None),
):
    check_billing_quota(get_client_ip(request))
    bearer = extract_bearer_token(authorization)
    if not bearer:
        return {"status": "skipped", "daily_analysis_reward": None}
    reward = DEEP_COACH_GUARD.reward_daily_analysis_shell(
        bearer,
        device_hash=hash_claim_token(x_kkiri_device),
        ip_hash=hash_claim_token(get_client_ip(request)),
    )
    return {"status": "success", "daily_analysis_reward": reward}


@router.post("/api/verify-title-shells")
async def verify_title_shells(
    request: Request,
    authorization: str | None = Header(default=None),
):
    check_billing_quota(get_client_ip(request))
    bearer = extract_bearer_token(authorization)
    wallet = DEEP_COACH_GUARD.verify_user_and_balance(bearer, required_shells=TITLE_SHELL_COST)
    return {"status": "ok", "tokens": wallet["tokens"]}


@router.post("/api/consume-title-shells")
async def consume_title_shells(
    request: Request,
    authorization: str | None = Header(default=None),
):
    check_billing_quota(get_client_ip(request))
    bearer = extract_bearer_token(authorization)
    DEEP_COACH_GUARD.verify_user_and_balance(bearer, required_shells=TITLE_SHELL_COST)
    deduct = DEEP_COACH_GUARD.consume_user_shells(
        bearer,
        cost=TITLE_SHELL_COST,
        feature="title_picker",
        meta={"cost": TITLE_SHELL_COST},
    )
    return {
        "status": "success",
        "shells_spent": TITLE_SHELL_COST,
        "tokens_remaining": deduct.get("tokens"),
    }
