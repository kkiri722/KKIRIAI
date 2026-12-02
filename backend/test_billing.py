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


class BillingTests(unittest.TestCase):
    def test_catalog_contains_authoritative_skus(self):
        with patch.dict(os.environ, {}, clear=False):
            payload = billing.get_catalog_payload()

        self.assertEqual(payload["status"], "success")
        products = {p["product_id"]: p for p in payload["products"]}
        self.assertEqual(set(products.keys()), {"kkiri_shells_10", "kkiri_shells_30", "kkiri_shells_100"})
        self.assertEqual(products["kkiri_shells_10"]["shells"], 10)
        self.assertEqual(products["kkiri_shells_30"]["shells"], 30)
        self.assertEqual(products["kkiri_shells_100"]["shells"], 100)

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


if __name__ == "__main__":
    unittest.main()
