"""Unit tests for login brute-force lockout, sanitized errors, and billing rate limits."""

import sys
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import runtime  # noqa: E402
from routers import auth as auth_router  # noqa: E402
from routers import billing as billing_router  # noqa: E402
from routers.studio import build_studio_router  # noqa: E402


class SecurityTests(unittest.TestCase):
    def setUp(self):
        auth_router._MEM_LOCKOUTS.clear()
        auth_router._IP_LOGIN_LOG.clear()
        runtime._BILLING_IP_LOG.clear()
        self.app = FastAPI()
        self.app.include_router(auth_router.router)
        self.app.include_router(billing_router.router)
        self.app.include_router(build_studio_router(lambda _: ({}, [], {}, 0.0, None)))
        self.client = TestClient(self.app)

    def test_login_lockout_after_5_consecutive_failures_for_10_minutes(self):
        with (
            patch.object(auth_router, "_supabase_service_rpc", return_value=None),
            patch.object(
                auth_router,
                "_supabase_password_sign_in",
                return_value=(400, {"error": "invalid_grant", "error_description": "Invalid login credentials"}),
            ) as mock_signin,
        ):
            for attempt in range(1, 5):
                resp = self.client.post(
                    "/api/auth/login",
                    json={"email": "Producer@Example.com", "password": "wrong", "lang": "ko"},
                )
                self.assertEqual(resp.status_code, 401)
                body = resp.json()
                self.assertFalse(body["locked"])
                self.assertEqual(body["failed_count"], attempt)
                self.assertEqual(body["remaining_attempts"], 5 - attempt)

            # 5th failure triggers 10-minute lock
            resp5 = self.client.post(
                "/api/auth/login",
                json={"email": "producer@example.com", "password": "wrong", "lang": "ko"},
            )
            self.assertEqual(resp5.status_code, 429)
            body5 = resp5.json()
            self.assertTrue(body5["locked"])
            self.assertEqual(body5["code"], "LOGIN_LOCKED")
            self.assertEqual(body5["retry_after_sec"], 600)
            self.assertEqual(mock_signin.call_count, 5)

        # 6th attempt even with correct password must be blocked BEFORE calling Supabase Auth
        with (
            patch.object(auth_router, "_supabase_service_rpc", return_value=None),
            patch.object(
                auth_router,
                "_supabase_password_sign_in",
                return_value=(200, {"access_token": "tok", "refresh_token": "ref", "user": {"id": "u1"}}),
            ) as mock_good,
        ):
            resp6 = self.client.post(
                "/api/auth/login",
                json={"email": "producer@example.com", "password": "correct-password", "lang": "ko"},
            )
            self.assertEqual(resp6.status_code, 429)
            self.assertTrue(resp6.json()["locked"])
            mock_good.assert_not_called()

        # Simulate lock expiration -> valid login succeeds and clears record
        for v in auth_router._MEM_LOCKOUTS.values():
            v["locked_until"] = time.time() - 5.0

        with (
            patch.object(auth_router, "_supabase_service_rpc", return_value=None),
            patch.object(
                auth_router,
                "_supabase_password_sign_in",
                return_value=(200, {"access_token": "tok_ok", "refresh_token": "ref_ok", "user": {"id": "u1"}}),
            ),
        ):
            resp_ok = self.client.post(
                "/api/auth/login",
                json={"email": "producer@example.com", "password": "correct-password", "lang": "ko"},
            )
            self.assertEqual(resp_ok.status_code, 200)
            self.assertEqual(resp_ok.json()["access_token"], "tok_ok")
            self.assertEqual(len(auth_router._MEM_LOCKOUTS), 0)

    def test_unconfirmed_email_does_not_increment_failure_count(self):
        with (
            patch.object(auth_router, "_supabase_service_rpc", return_value=None),
            patch.object(
                auth_router,
                "_supabase_password_sign_in",
                return_value=(400, {"error_code": "email_not_confirmed", "msg": "Email not confirmed"}),
            ),
        ):
            resp = self.client.post(
                "/api/auth/login",
                json={"email": "newuser@example.com", "password": "secret", "lang": "ko"},
            )
            self.assertEqual(resp.status_code, 403)
            self.assertEqual(resp.json()["code"], "EMAIL_NOT_CONFIRMED")
            self.assertEqual(len(auth_router._MEM_LOCKOUTS), 0)

    def test_login_success_resets_previous_failures(self):
        with (
            patch.object(auth_router, "_supabase_service_rpc", return_value=None),
            patch.object(
                auth_router,
                "_supabase_password_sign_in",
                side_effect=[
                    (400, {"error": "invalid_grant"}),
                    (400, {"error": "invalid_grant"}),
                    (200, {"access_token": "a", "refresh_token": "b", "user": {"id": "u2"}}),
                ],
            ),
        ):
            r1 = self.client.post("/api/auth/login", json={"email": "u2@example.com", "password": "bad"})
            r2 = self.client.post("/api/auth/login", json={"email": "u2@example.com", "password": "bad"})
            r3 = self.client.post("/api/auth/login", json={"email": "u2@example.com", "password": "good"})
            self.assertEqual(r1.status_code, 401)
            self.assertEqual(r2.status_code, 401)
            self.assertEqual(r3.status_code, 200)
            self.assertEqual(len(auth_router._MEM_LOCKOUTS), 0)

    def test_analyze_rhyme_sanitizes_internal_exception(self):
        with patch("rhyme_engine.analyze_rhyme_payload", side_effect=RuntimeError("SECRET_INTERNAL_STACK_123")):
            resp = self.client.post("/api/analyze-rhyme", json={"lyrics": "hello world\nkeep going"})
        self.assertEqual(resp.status_code, 500)
        self.assertNotIn("SECRET_INTERNAL_STACK_123", resp.text)

    def test_billing_quota_blocks_flood_and_admin_secret_enforced(self):
        with patch.dict("os.environ", {"BILLING_LIMIT_PER_IP_MIN": "3"}, clear=False):
            runtime.check_billing_quota("1.2.3.4")
            runtime.check_billing_quota("1.2.3.4")
            runtime.check_billing_quota("1.2.3.4")
            with self.assertRaises(HTTPException) as ctx:
                runtime.check_billing_quota("1.2.3.4")
            self.assertEqual(ctx.exception.status_code, 429)

        with patch("routers.billing._load_billing_config", return_value={"billing_admin_secret": "topsecret"}):
            bad_resp = self.client.post(
                "/api/billing/google-play/sync-voided",
                headers={"X-KKIRI-Admin-Secret": "wrong"},
            )
            self.assertEqual(bad_resp.status_code, 403)

    def test_delete_account_requires_valid_bearer_token(self):
        resp = self.client.post("/api/auth/delete-account", json={"lang": "ko"})
        self.assertEqual(resp.status_code, 401)

    def test_delete_account_cleans_personal_tables_and_deletes_auth_user(self):
        uid = "11111111-2222-3333-4444-555555555555"
        deleted_paths: list[str] = []

        def fake_delete(sb_url: str, service_key: str, path: str, *, allow_not_found: bool = False) -> int:
            deleted_paths.append(path)
            return 204

        with (
            patch.object(
                auth_router,
                "verify_supabase_user",
                return_value={"user_id": uid, "email": "delete.me@example.com"},
            ),
            patch.object(
                auth_router,
                "load_billing_config",
                return_value={
                    "supabase_url": "https://example.supabase.co",
                    "supabase_service_role_key": "service-role-secret",
                },
            ),
            patch.object(auth_router, "_supabase_service_delete", side_effect=fake_delete),
        ):
            resp = self.client.post(
                "/api/auth/delete-account",
                headers={"Authorization": "Bearer dummy.jwt.token"},
                json={"lang": "ko"},
            )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"ok": True, "status": "deleted"})
        self.assertIn(f"/rest/v1/analysis_history?user_id=eq.{uid}", deleted_paths)
        self.assertIn(f"/rest/v1/attendance_logs?user_id=eq.{uid}", deleted_paths)
        self.assertIn(f"/rest/v1/user_wallets?user_id=eq.{uid}", deleted_paths)
        self.assertTrue(any(p.startswith("/rest/v1/auth_login_lockouts?email_hash=eq.") for p in deleted_paths))
        self.assertEqual(deleted_paths[-1], f"/auth/v1/admin/users/{uid}")
        self.assertFalse(any("shell_purchases" in p or "launch_bonus_claims" in p for p in deleted_paths))

    def test_delete_account_sanitizes_upstream_error(self):
        uid = "11111111-2222-3333-4444-555555555555"

        def fake_delete(sb_url: str, service_key: str, path: str, *, allow_not_found: bool = False) -> int:
            if path.startswith("/auth/v1/admin/users/"):
                raise RuntimeError("INTERNAL_SECRET_KEY_999")
            return 204

        with (
            patch.object(
                auth_router,
                "verify_supabase_user",
                return_value={"user_id": uid, "email": "fail@example.com"},
            ),
            patch.object(
                auth_router,
                "load_billing_config",
                return_value={
                    "supabase_url": "https://example.supabase.co",
                    "supabase_service_role_key": "service-role-secret",
                },
            ),
            patch.object(auth_router, "_supabase_service_delete", side_effect=fake_delete),
        ):
            resp = self.client.post(
                "/api/auth/delete-account",
                headers={"Authorization": "Bearer dummy.jwt.token"},
                json={"lang": "ko"},
            )

        self.assertEqual(resp.status_code, 502)
        self.assertNotIn("INTERNAL_SECRET_KEY_999", resp.text)


if __name__ == "__main__":
    unittest.main()
