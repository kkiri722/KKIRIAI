"""Unit tests for KKIRI AI Google Play TWA In-App Billing (backend/billing.py)."""

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import billing  # noqa: E402
from deep_coach import SupabaseShellGuard  # noqa: E402


class BillingTests(unittest.TestCase):
    def test_catalog_contains_authoritative_skus(self):
        with patch.dict(os.environ, {}, clear=False):
            payload = billing.get_catalog_payload()

        self.assertEqual(payload["status"], "success")
        products = {p["product_id"]: p for p in payload["products"]}
        self.assertEqual(
            set(products.keys()),
            {"kkiri_shells_10", "kkiri_shells_30", "kkiri_shells_100", "kkiri_shells_300"},
        )
        self.assertEqual(products["kkiri_shells_10"]["shells"], 10)
        self.assertEqual(products["kkiri_shells_30"]["shells"], 30)
        self.assertEqual(products["kkiri_shells_100"]["shells"], 100)
        self.assertEqual(products["kkiri_shells_300"]["shells"], 300)
        self.assertEqual(products["kkiri_shells_10"]["badge"], "")
        self.assertEqual(products["kkiri_shells_30"]["badge"], "BEST")
        self.assertEqual(products["kkiri_shells_100"]["badge"], "")
        self.assertEqual(products["kkiri_shells_300"]["badge"], "")

    def test_unknown_sku_rejected_with_400(self):
        with patch.object(billing, "verify_supabase_user", return_value={"user_id": "u-1", "email": "a@b.com"}):
            with self.assertRaises(HTTPException) as ctx:
                billing.verify_and_credit_google_play_purchase(
                    bearer_token="a.b.c",
                    product_id="kkiri_shells_9999",
                    purchase_token="tok_abc",
                )
        self.assertEqual(ctx.exception.status_code, 400)

    def test_mock_token_rejected_when_mock_mode_disabled(self):
        cfg = {
            "supabase_url": "https://example.supabase.co",
            "supabase_anon_key": "anon",
            "supabase_service_role_key": "srv",
            "google_play_package_name": "com.kkiriai.app",
            "google_play_sa_json": "",
            "mock_mode": False,
        }
        with patch.object(billing, "load_billing_config", return_value=cfg):
            with self.assertRaises(HTTPException) as ctx:
                billing.verify_google_play_receipt("kkiri_shells_10", "mock_test_token")
        self.assertEqual(ctx.exception.status_code, 503)

    def test_canceled_and_pending_play_states(self):
        cfg = {
            "supabase_url": "https://example.supabase.co",
            "supabase_anon_key": "anon",
            "supabase_service_role_key": "srv",
            "google_play_package_name": "com.kkiriai.app",
            "google_play_sa_json": '{"client_email":"x@y.iam.gserviceaccount.com","private_key":"k"}',
            "mock_mode": False,
        }
        with (
            patch.object(billing, "load_billing_config", return_value=cfg),
            patch.object(billing, "_mint_google_play_access_token", return_value="ya29.test"),
        ):
            with patch.object(
                billing,
                "_http_json_request",
                return_value=(200, {"purchaseState": 1, "orderId": "GPA.1"}),
            ):
                with self.assertRaises(HTTPException) as ctx_cancel:
                    billing.verify_google_play_receipt("kkiri_shells_10", "tok_cancel")
                self.assertEqual(ctx_cancel.exception.status_code, 400)

            with patch.object(
                billing,
                "_http_json_request",
                return_value=(200, {"purchaseState": 2, "orderId": "GPA.2"}),
            ):
                with self.assertRaises(HTTPException) as ctx_pending:
                    billing.verify_google_play_receipt("kkiri_shells_10", "tok_pending")
                self.assertEqual(ctx_pending.exception.status_code, 409)

    def test_verify_and_credit_uses_server_authoritative_shells_and_consumes(self):
        with (
            patch.object(billing, "verify_supabase_user", return_value={"user_id": "user-uuid-1", "email": "p@kkiri.ai"}),
            patch.object(
                billing,
                "verify_google_play_receipt",
                return_value={
                    "order_id": "GPA.3333-1111-2222-33333",
                    "purchase_state": 0,
                    "consumption_state": 0,
                    "acknowledgement_state": 0,
                    "raw": {"purchaseState": 0, "orderId": "GPA.3333-1111-2222-33333"},
                },
            ),
            patch.object(
                billing,
                "credit_shells_atomic",
                return_value={"ok": True, "already_credited": False, "shells_added": 30, "tokens_remaining": 35},
            ) as mock_credit,
            patch.object(billing, "consume_google_play_receipt", return_value=True) as mock_consume,
        ):
            res = billing.verify_and_credit_google_play_purchase(
                bearer_token="a.b.c",
                product_id="kkiri_shells_30",
                purchase_token="play-tok-30",
                price_amount_micros=8800000000,
                currency_code="KRW",
            )

        self.assertTrue(res["ok"])
        self.assertEqual(res["product_id"], "kkiri_shells_30")
        self.assertEqual(res["shells_added"], 30)
        self.assertEqual(res["tokens_remaining"], 35)
        self.assertFalse(res["already_credited"])
        self.assertEqual(mock_credit.call_args.kwargs["shells"], 30)
        mock_consume.assert_called_once_with("kkiri_shells_30", "play-tok-30")

    def test_duplicate_purchase_token_idempotent(self):
        with (
            patch.object(billing, "verify_supabase_user", return_value={"user_id": "user-uuid-1", "email": "p@kkiri.ai"}),
            patch.object(
                billing,
                "verify_google_play_receipt",
                return_value={
                    "order_id": "GPA.DUP-1",
                    "purchase_state": 0,
                    "consumption_state": 1,
                    "acknowledgement_state": 1,
                    "raw": {"purchaseState": 0},
                },
            ),
            patch.object(
                billing,
                "credit_shells_atomic",
                return_value={"ok": True, "already_credited": True, "shells_added": 0, "tokens_remaining": 35},
            ),
            patch.object(billing, "consume_google_play_receipt", return_value=True),
        ):
            res = billing.verify_and_credit_google_play_purchase(
                bearer_token="a.b.c",
                product_id="kkiri_shells_30",
                purchase_token="play-tok-dup",
            )

        self.assertTrue(res["ok"])
        self.assertTrue(res["already_credited"])
        self.assertEqual(res["shells_added"], 0)
        self.assertEqual(res["tokens_remaining"], 35)

    def test_blocked_account_raises_403(self):
        cfg = {
            "supabase_url": "https://example.supabase.co",
            "supabase_anon_key": "anon",
            "supabase_service_role_key": "srv",
            "google_play_package_name": "com.kkiriai.app",
            "google_play_sa_json": "",
            "billing_admin_secret": "",
            "mock_mode": False,
        }
        with (
            patch.object(billing, "load_billing_config", return_value=cfg),
            patch.object(
                billing,
                "_http_json_request",
                return_value=(200, {"ok": False, "blocked": True, "message": "결제 제한 계정"}),
            ),
        ):
            with self.assertRaises(HTTPException) as ctx:
                billing.credit_shells_atomic(
                    user_id="user-blocked",
                    product_id="kkiri_shells_10",
                    purchase_token="tok-blocked",
                    order_id="GPA.BLK",
                    shells=10,
                )
        self.assertEqual(ctx.exception.status_code, 403)

    def test_sync_voided_purchases_revokes_and_counts(self):
        cfg = {
            "supabase_url": "https://example.supabase.co",
            "supabase_anon_key": "anon",
            "supabase_service_role_key": "srv",
            "google_play_package_name": "com.kkiriai.app",
            "google_play_sa_json": '{"client_email":"x@y.iam.gserviceaccount.com","private_key":"k"}',
            "billing_admin_secret": "sec",
            "mock_mode": False,
        }
        voided_payload = {
            "voidedPurchases": [
                {"purchaseToken": "void-tok-1", "orderId": "GPA.V1"},
                {"purchaseToken": "void-tok-2", "orderId": "GPA.V2"},
            ]
        }
        revoke_side_effects = [
            {"ok": True, "shells_revoked": 10, "unrecovered_shells": 0, "billing_blocked": False},
            {"ok": True, "shells_revoked": 30, "unrecovered_shells": 20, "billing_blocked": True},
        ]
        with (
            patch.object(billing, "load_billing_config", return_value=cfg),
            patch.object(billing, "_mint_google_play_access_token", return_value="ya29.test"),
            patch.object(billing, "_http_json_request", return_value=(200, voided_payload)),
            patch.object(billing, "revoke_purchase_in_supabase", side_effect=revoke_side_effects) as mock_revoke,
        ):
            res = billing.sync_google_play_voided_purchases(max_results=50)

        self.assertEqual(res["status"], "success")
        self.assertEqual(res["checked"], 2)
        self.assertEqual(res["revoked_count"], 2)
        self.assertEqual(res["unrecovered_total"], 20)
        self.assertEqual(mock_revoke.call_count, 2)
        mock_revoke.assert_any_call("void-tok-1", "refunded")
        mock_revoke.assert_any_call("void-tok-2", "refunded")

    def test_daily_analysis_reward_succeeds_and_fails_gracefully(self):
        guard = SupabaseShellGuard()
        with patch.object(
            guard,
            "_supabase_request",
            return_value={"awarded": True, "tokens": 10, "shells_added": 6, "launch_bonus_awarded": True},
        ) as mock_req:
            res = guard.reward_daily_analysis_shell("a.b.c", device_hash="dev123", ip_hash="ip456")
        self.assertEqual(
            res,
            {"awarded": True, "tokens": 10, "shells_added": 6, "launch_bonus_awarded": True},
        )
        self.assertEqual(
            mock_req.call_args.kwargs["payload"],
            {"p_device_hash": "dev123", "p_ip_hash": "ip456"},
        )

        # Fallback to legacy 0-arg RPC when 2-arg signature returns 404
        with patch.object(
            guard,
            "_supabase_request",
            side_effect=[HTTPException(status_code=404, detail="not found"), {"awarded": True, "tokens": 4}],
        ):
            res_legacy = guard.reward_daily_analysis_shell("a.b.c", device_hash="dev123")
        self.assertEqual(
            res_legacy,
            {"awarded": True, "tokens": 4, "shells_added": 1, "launch_bonus_awarded": False},
        )

        with patch.object(guard, "_supabase_request", side_effect=RuntimeError("rpc missing")):
            res_err = guard.reward_daily_analysis_shell("a.b.c")
        self.assertIsNone(res_err)
        self.assertIsNone(guard.reward_daily_analysis_shell(""))

    def test_terms_consent_attached_to_raw_receipt(self):
        with (
            patch.object(billing, "verify_supabase_user", return_value={"user_id": "user-uuid-1", "email": "p@kkiri.ai"}),
            patch.object(
                billing,
                "verify_google_play_receipt",
                return_value={
                    "order_id": "GPA.CONSENT-1",
                    "purchase_state": 0,
                    "consumption_state": 0,
                    "acknowledgement_state": 0,
                    "raw": {"purchaseState": 0},
                },
            ),
            patch.object(
                billing,
                "credit_shells_atomic",
                return_value={"ok": True, "already_credited": False, "shells_added": 10, "tokens_remaining": 13},
            ) as mock_credit,
            patch.object(billing, "consume_google_play_receipt", return_value=True),
        ):
            billing.verify_and_credit_google_play_purchase(
                bearer_token="a.b.c",
                product_id="kkiri_shells_10",
                purchase_token="play-tok-consent",
                terms_version="2026-12-04",
            )

        raw_arg = mock_credit.call_args.kwargs["raw_receipt"]
        self.assertEqual(raw_arg["_client_consent"]["terms_version"], "2026-12-04")
        self.assertTrue(raw_arg["_client_consent"]["accepted_at_utc"].endswith("Z"))

    def test_guard_blocks_refund_abuser_and_logs_feature(self):
        guard = SupabaseShellGuard()
        with patch.object(
            guard,
            "_supabase_request",
            return_value=[{"user_id": "u-bad", "tokens": 20, "billing_blocked": True}],
        ):
            with self.assertRaises(HTTPException) as ctx:
                guard.verify_user_and_balance("a.b.c", required_shells=3)
        self.assertEqual(ctx.exception.status_code, 403)

        with patch.object(
            guard,
            "_supabase_request",
            return_value={"ok": False, "blocked": True, "tokens": 20, "message": "제한 계정"},
        ):
            with self.assertRaises(HTTPException) as ctx_consume:
                guard.consume_user_shells("a.b.c", cost=3, feature="deep_coach", meta={"daw": "ableton"})
        self.assertEqual(ctx_consume.exception.status_code, 403)

    def test_audio_concurrency_slot_limits_and_returns_503_on_saturation(self):
        import asyncio
        import runtime

        async def _scenario():
            with patch.dict(os.environ, {"MAX_CONCURRENT_AUDIO_JOBS": "1", "AUDIO_QUEUE_WAIT_SEC": "0.08"}):
                runtime._AUDIO_SEMS.clear()
                async with runtime.audio_concurrency_slot("fast"):
                    with self.assertRaises(HTTPException) as ctx:
                        async with runtime.audio_concurrency_slot("fast"):
                            pass
                    self.assertEqual(ctx.exception.status_code, 503)

                # Once released, next request succeeds cleanly
                async with runtime.audio_concurrency_slot("fast"):
                    ok = True
                self.assertTrue(ok)

        asyncio.run(_scenario())

    def test_cached_master_preview_route_succeeds_without_name_error(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
        from routers import studio

        app = FastAPI()
        app.include_router(studio.build_studio_router(lambda *args, **kwargs: None))
        client = TestClient(app)

        mock_cached = {
            "preview_id": "test-pid",
            "clip_duration": 30.0,
            "after_audio_url": "data:audio/mp3;base64,AAA",
        }
        with patch.object(studio, "render_master_preview_from_cache", return_value=mock_cached):
            resp = client.post(
                "/api/master-preview",
                data={"preview_id": "test-pid", "style": "balanced", "intensity": "standard"},
            )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "success")
        self.assertEqual(body["preview_id"], "test-pid")


if __name__ == "__main__":
    unittest.main()
