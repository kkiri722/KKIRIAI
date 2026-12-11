"""Google Play billing and title-picker shell endpoints."""

from __future__ import annotations

import hmac

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel

from hub_economy import (
    EconomyError,
    FeatureKey,
    HUB_ECONOMY,
    MAX_MISSION_SHELLS,
    is_admin_email,
    verify_supabase_user_token,
)
from runtime import (
    TITLE_SHELL_COST,
    check_billing_quota,
    extract_bearer_token,
    get_client_ip,
)

from billing import (
    fetch_purchase_history as _fetch_billing_history,
    load_billing_config as _load_billing_config,
    sync_google_play_voided_purchases as _sync_voided_purchases,
    verify_and_credit_google_play_purchase as _verify_and_credit_google_play,
)

router = APIRouter(tags=["billing"])


class ConsumePassRequest(BaseModel):
    feature: FeatureKey


class RefundPassRequest(BaseModel):
    feature: FeatureKey
    shells_spent: int = 0


class GooglePlayVerifyRequest(BaseModel):
    product_id: str
    purchase_token: str
    price_amount_micros: int | None = None
    currency_code: str | None = None
    terms_version: str | None = None


@router.get("/api/billing/catalog")
async def get_billing_catalog():
    return {
        "billing_enabled": False,
        "service_available": False,
        "in_twa_billing": False,
        "products": [],
    }


@router.get("/api/hub/economy")
async def get_hub_economy(
    request: Request,
    authorization: str | None = Header(default=None),
):
    check_billing_quota(get_client_ip(request))
    bearer = extract_bearer_token(authorization)
    user = verify_supabase_user_token(bearer)
    try:
        return HUB_ECONOMY.get_status(
            user["user_id"],
            is_admin=is_admin_email(user.get("email")),
        )
    except EconomyError as exc:
        raise exc.to_http() from exc


@router.post("/api/hub/missions/{mission_key}/complete")
async def complete_hub_mission(
    mission_key: str,
    request: Request,
    authorization: str | None = Header(default=None),
):
    check_billing_quota(get_client_ip(request))
    bearer = extract_bearer_token(authorization)
    user = verify_supabase_user_token(bearer)
    try:
        return HUB_ECONOMY.complete_mission(
            user["user_id"],
            mission_key,
            is_admin=is_admin_email(user.get("email")),
        )
    except EconomyError as exc:
        raise exc.to_http() from exc


@router.post("/api/hub/passes/consume")
async def consume_hub_pass(
    payload: ConsumePassRequest,
    request: Request,
    authorization: str | None = Header(default=None),
):
    check_billing_quota(get_client_ip(request))
    bearer = extract_bearer_token(authorization)
    user = verify_supabase_user_token(bearer)
    try:
        return HUB_ECONOMY.consume_feature(
            user["user_id"],
            payload.feature,
            is_admin=is_admin_email(user.get("email")),
        )
    except EconomyError as exc:
        raise exc.to_http() from exc


@router.post("/api/hub/passes/refund")
async def refund_hub_pass(
    payload: RefundPassRequest,
    request: Request,
    authorization: str | None = Header(default=None),
):
    check_billing_quota(get_client_ip(request))
    bearer = extract_bearer_token(authorization)
    user = verify_supabase_user_token(bearer)
    safe_spent = max(0, min(MAX_MISSION_SHELLS, int(payload.shells_spent or 0)))
    try:
        return HUB_ECONOMY.refund_feature(
            user["user_id"],
            payload.feature,
            safe_spent,
            is_admin=is_admin_email(user.get("email")),
        )
    except EconomyError as exc:
        raise exc.to_http() from exc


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
    user = verify_supabase_user_token(bearer)
    try:
        res = HUB_ECONOMY.complete_mission(
            user["user_id"],
            "single_analysis",
            is_admin=is_admin_email(user.get("email")),
        )
    except EconomyError as exc:
        raise exc.to_http() from exc
    econ = res["economy"]
    awarded = not bool(res.get("already_completed"))
    return {
        "status": "success",
        "economy": econ,
        "daily_analysis_reward": {
            "awarded": awarded,
            "tokens": econ.get("mission_shells", 0),
            "shells_added": int(res.get("awarded_shells") or 0),
            "master_bonus_added": int(res.get("master_bonus_added") or 0),
            "launch_bonus_awarded": False,
        },
    }


@router.post("/api/verify-title-shells")
async def verify_title_shells(
    request: Request,
    authorization: str | None = Header(default=None),
):
    check_billing_quota(get_client_ip(request))
    bearer = extract_bearer_token(authorization)
    user = verify_supabase_user_token(bearer)
    is_admin = is_admin_email(user.get("email"))
    try:
        status = HUB_ECONOMY.verify_can_use(user["user_id"], "title_picker", is_admin=is_admin)
    except EconomyError as exc:
        raise exc.to_http() from exc
    return {"status": "ok", "tokens": status["tokens"], "is_admin": is_admin}


@router.post("/api/consume-title-shells")
async def consume_title_shells(
    request: Request,
    authorization: str | None = Header(default=None),
):
    check_billing_quota(get_client_ip(request))
    bearer = extract_bearer_token(authorization)
    user = verify_supabase_user_token(bearer)
    is_admin = is_admin_email(user.get("email"))
    try:
        res = HUB_ECONOMY.consume_feature(user["user_id"], "title_picker", is_admin=is_admin)
    except EconomyError as exc:
        raise exc.to_http() from exc
    econ = res["economy"]
    return {
        "status": "success",
        "shells_spent": int(res.get("shells_spent", 0 if is_admin else TITLE_SHELL_COST)),
        "tokens_remaining": econ.get("mission_shells", 0),
        "economy": econ,
    }
