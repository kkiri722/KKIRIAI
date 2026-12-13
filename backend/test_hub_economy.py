"""Unit and FastAPI integration tests for HubEconomyService & /api/hub/* endpoints."""

from __future__ import annotations

import os
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import hub_economy as he
import runtime
from routers import billing as billing_router
from routers import cover as cover_router
from routers import studio as studio_router

KST = timezone(timedelta(hours=9))


class HubEconomyServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "hub_economy_test.db"
        self.svc = he.HubEconomyService(db_path=self.db_path)
        self.base_dt = datetime(2026, 12, 11, 10, 0, 0, tzinfo=KST)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_daily_pass_limits_and_master_bonus(self) -> None:
        uid = "u-daily"
        status = self.svc.get_status(uid, self.base_dt)
        self.assertEqual(status["mission_shells"], 0)
        self.assertEqual(status["daily_pass"]["single_remaining"], 10)
        self.assertEqual(status["daily_pass"]["master_free_total"], 1)
        self.assertEqual(status["daily_pass"]["deep_coach_free_remaining"], 1)
        self.assertEqual(status["daily_pass"]["deep_coach_daily_remaining"], 3)
        self.assertEqual(status["daily_pass"]["cover_daily_remaining"], 1)

        # Single analysis daily limit: 10/day
        for i in range(10):
            res = self.svc.consume_feature(uid, "single_analysis", self.base_dt)
            self.assertEqual(res["shells_spent"], 0)
            self.assertEqual(res["used_source"], "daily_pass")
        with self.assertRaises(he.EconomyError) as ctx:
            self.svc.verify_can_use(uid, "single_analysis", self.base_dt)
        self.assertEqual(ctx.exception.code, "daily_limit_reached")
        self.assertEqual(ctx.exception.status_code, 429)

        # Completing single_analysis mission adds +1 shell and +1 free mastering pass
        m_res = self.svc.complete_mission(uid, "single_analysis", self.base_dt)
        self.assertFalse(m_res["already_completed"])
        self.assertEqual(m_res["awarded_shells"], 1)
        self.assertEqual(m_res["master_bonus_added"], 1)
        self.assertEqual(m_res["economy"]["daily_pass"]["master_free_total"], 2)

        # Consume 2 free mastering runs -> then 3rd requires 2 shells
        m1 = self.svc.consume_feature(uid, "mastering", self.base_dt)
        m2 = self.svc.consume_feature(uid, "mastering", self.base_dt)
        self.assertEqual(m1["used_source"], "daily_pass")
        self.assertEqual(m2["used_source"], "daily_pass")
        with self.assertRaises(he.EconomyError) as m_err:
            self.svc.verify_can_use(uid, "mastering", self.base_dt)
        self.assertEqual(m_err.exception.code, "insufficient_shells")
        self.assertEqual(m_err.exception.status_code, 402)

        # Earn +1 more shell (rhyme_checker) -> now 2 shells -> extra mastering costs 2 shells
        self.svc.complete_mission(uid, "rhyme_checker", self.base_dt)
        m3 = self.svc.consume_feature(uid, "mastering", self.base_dt)
        self.assertEqual(m3["used_source"], "mission_shells")
        self.assertEqual(m3["shells_spent"], 2)
        self.assertEqual(m3["economy"]["mission_shells"], 0)

    def test_deep_coach_one_free_then_shells_up_to_three_per_day(self) -> None:
        uid = "u-coach"
        # Give user 10 shells via missions across days
        for day_offset in range(7):
            self.svc.complete_mission(uid, "attendance", self.base_dt + timedelta(days=day_offset))
        day7 = self.base_dt + timedelta(days=6)
        # Day 1..7 attendance: 1+1+(1+2)+1+1+(1+2)+(1+4) = 15 shells (Wait: Day 6 isn't mod 3! 7-day wrap!)
        # Actually Day 1:1, Day 2:1, Day 3:1+2=3, Day 4:1, Day 5:1, Day 6:1, Day 7:1+4=5 -> total = 13 shells!
        self.svc.complete_mission(uid, "rhyme_checker", day7)  # total = 14 shells
        self.svc.complete_mission(uid, "rhyme_checker", day7 - timedelta(days=1))  # total = 15 shells

        c1 = self.svc.consume_feature(uid, "deep_coach", day7)
        self.assertEqual(c1["used_source"], "daily_pass")
        self.assertEqual(c1["shells_spent"], 0)

        c2 = self.svc.consume_feature(uid, "deep_coach", day7)
        self.assertEqual(c2["used_source"], "mission_shells")
        self.assertEqual(c2["shells_spent"], 3)

        c3 = self.svc.consume_feature(uid, "deep_coach", day7)
        self.assertEqual(c3["used_source"], "mission_shells")
        self.assertEqual(c3["shells_spent"], 3)
        self.assertEqual(c3["economy"]["mission_shells"], 9)

        with self.assertRaises(he.EconomyError) as ctx:
            self.svc.verify_can_use(uid, "deep_coach", day7)
        self.assertEqual(ctx.exception.code, "daily_limit_reached")
        self.assertEqual(ctx.exception.status_code, 429)

    def test_album_cover_max_one_per_day_and_five_shells(self) -> None:
        uid = "u-cover"
        for day_offset in range(4):
            self.svc.complete_mission(uid, "attendance", self.base_dt + timedelta(days=day_offset))
        day4 = self.base_dt + timedelta(days=3)
        # Day 1..4 attendance = 1 + 1 + 3 + 1 = 6 shells
        res = self.svc.consume_feature(uid, "album_cover", day4)
        self.assertEqual(res["shells_spent"], 5)
        self.assertEqual(res["economy"]["mission_shells"], 1)

        with self.assertRaises(he.EconomyError) as ctx:
            self.svc.verify_can_use(uid, "album_cover", day4)
        self.assertEqual(ctx.exception.code, "daily_limit_reached")
        self.assertEqual(ctx.exception.status_code, 429)

    def test_20_cap_and_30_day_fifo_expiry_and_attendance_streak(self) -> None:
        uid = "u-cap-expiry"
        # Seed 10 attendance days without spending to verify 7-day wrap + longest + 20 Cap
        for d in range(10):
            self.svc.complete_mission(uid, "attendance", self.base_dt + timedelta(days=d))
            self.svc.complete_mission(uid, "rhyme_checker", self.base_dt + timedelta(days=d))
        day10 = self.base_dt + timedelta(days=9)
        status = self.svc.get_status(uid, day10)
        self.assertEqual(status["mission_shells"], 20)
        # 10 consecutive days wraps after day 7 -> 1..7, then 1, 2, 3
        self.assertEqual(status["streak"]["current"], 3)
        self.assertEqual(status["streak"]["longest"], 7)

        # Jump 31 days after day10 -> old lots should expire via 30-day expiry at midnight KST
        after_31d = day10 + timedelta(days=31)
        expired_status = self.svc.get_status(uid, after_31d)
        self.assertEqual(expired_status["mission_shells"], 0)
        self.assertGreater(expired_status["expired_shells_recently"], 0)

    def test_lazy_legacy_user_wallets_migration_even_when_empty_hub_wallet_exists(self) -> None:
        uid = "u-legacy-hub-first"
        with closing(self.svc._connect_sqlite()) as conn:
            conn.execute(
                "INSERT INTO legacy_user_wallets (user_id, tokens) VALUES (?, ?)",
                (uid, 14),
            )
            conn.execute(
                "INSERT INTO hub_mission_wallets (user_id, tokens, last_activity_at, updated_at) VALUES (?, 0, ?, ?)",
                (uid, self.base_dt.isoformat(), self.base_dt.isoformat()),
            )
            conn.commit()

        status = self.svc.get_status(uid, self.base_dt)
        self.assertEqual(status["mission_shells"], 14)

    def test_lazy_legacy_user_wallets_migration_respects_20_cap(self) -> None:
        uid = "u-legacy"
        with closing(self.svc._connect_sqlite()) as conn:
            conn.execute(
                "INSERT INTO legacy_user_wallets (user_id, tokens) VALUES (?, ?)",
                (uid, 42),
            )
            conn.commit()

        status = self.svc.get_status(uid, self.base_dt)
        self.assertEqual(status["mission_shells"], 20)

        # Subsequent mission cannot exceed 20
        m_res = self.svc.complete_mission(uid, "attendance", self.base_dt)
        self.assertEqual(m_res["awarded_shells"], 0)
        self.assertTrue(m_res["capped"])
        self.assertEqual(m_res["economy"]["mission_shells"], 20)

    def test_admin_email_bypass_and_infinite_daily_pass(self) -> None:
        self.assertTrue(he.is_admin_email("436dus@gmail.com"))
        self.assertTrue(he.is_admin_email("436DUS@GMAIL.COM"))
        self.assertFalse(he.is_admin_email("normal@example.com"))

        uid = "u-admin"
        for _ in range(12):
            r = self.svc.consume_feature(uid, "single_analysis", self.base_dt, is_admin=True)
            self.assertEqual(r["used_source"], "admin")
            self.assertEqual(r["shells_spent"], 0)
        c1 = self.svc.consume_feature(uid, "album_cover", self.base_dt, is_admin=True)
        c2 = self.svc.consume_feature(uid, "album_cover", self.base_dt, is_admin=True)
        self.assertEqual(c1["used_source"], "admin")
        self.assertEqual(c2["used_source"], "admin")


class HubRouterIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "hub_router_test.db"
        self.svc = he.HubEconomyService(db_path=self.db_path)

        app = FastAPI()
        app.include_router(billing_router.router)
        app.include_router(cover_router.router)
        app.include_router(studio_router.build_studio_router(lambda *args, **kwargs: None))
        self.client = TestClient(app)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_hub_endpoints_and_catalog_disabled(self) -> None:
        cat = self.client.get("/api/billing/catalog")
        self.assertEqual(cat.status_code, 200)
        self.assertFalse(cat.json()["billing_enabled"])

        with (
            patch.object(billing_router, "HUB_ECONOMY", self.svc),
            patch.object(
                billing_router,
                "verify_supabase_user_token",
                return_value={"user_id": "u-api", "email": "artist@example.com"},
            ),
        ):
            eco = self.client.get("/api/hub/economy", headers={"Authorization": "Bearer tok"})
            self.assertEqual(eco.status_code, 200)
            body = eco.json()
            self.assertEqual(body["mission_shells"], 0)
            self.assertEqual(len(body["missions"]), 6)

            att = self.client.post(
                "/api/hub/missions/attendance/complete",
                headers={"Authorization": "Bearer tok"},
            )
            self.assertEqual(att.status_code, 200)
            self.assertEqual(att.json()["awarded_shells"], 1)
            self.assertEqual(att.json()["economy"]["mission_shells"], 1)

            rhyme = self.client.post(
                "/api/hub/missions/rhyme_checker/complete",
                headers={"Authorization": "Bearer tok"},
            )
            self.assertEqual(rhyme.status_code, 200)
            self.assertEqual(rhyme.json()["economy"]["mission_shells"], 2)

            # Consume title_picker without enough shells -> 402
            low = self.client.post(
                "/api/hub/passes/consume",
                headers={"Authorization": "Bearer tok"},
                json={"feature": "title_picker"},
            )
            self.assertEqual(low.status_code, 402)

            # Reward endpoint completes single_analysis mission + consumes single pass (3 shells)
            reward = self.client.post(
                "/api/analysis-reward",
                headers={"Authorization": "Bearer tok"},
            )
            self.assertEqual(reward.status_code, 200)
            self.assertEqual(reward.json()["economy"]["mission_shells"], 3)
            self.assertTrue(reward.json()["daily_analysis_reward"]["awarded"])

            # Earn 2 more shells (release_compile + daily_quiz) to reach 5 shells
            for mk in ("release_compile", "daily_quiz"):
                r_more = self.client.post(
                    f"/api/hub/missions/{mk}/complete",
                    headers={"Authorization": "Bearer tok"},
                )
                self.assertEqual(r_more.status_code, 200)

            # Now title_picker succeeds for 5 shells -> back to 0, then refund restores 5
            ok_title = self.client.post(
                "/api/consume-title-shells",
                headers={"Authorization": "Bearer tok"},
            )
            self.assertEqual(ok_title.status_code, 200)
            self.assertEqual(ok_title.json()["tokens_remaining"], 0)

            ref = self.client.post(
                "/api/hub/passes/refund",
                headers={"Authorization": "Bearer tok"},
                json={"feature": "title_picker", "shells_spent": 5},
            )
            self.assertEqual(ref.status_code, 200)
            self.assertEqual(ref.json()["economy"]["mission_shells"], 5)

    def test_delegated_hub_request_does_not_double_deduct_and_blocks_spoofed_origin(self) -> None:
        uid = "u-delegated"
        wav_bytes = (
            b"RIFF$\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00"
            + (44100).to_bytes(4, "little")
            + (88200).to_bytes(4, "little")
            + b"\x02\x00\x10\x00data\x00\x00\x00\x00"
        )

        with (
            patch.object(studio_router, "HUB_ECONOMY", self.svc),
            patch.object(
                studio_router,
                "verify_supabase_user_token",
                return_value={"user_id": uid, "email": "artist@example.com"},
            ),
            patch.object(runtime.DEEP_COACH_GUARD, "check_quota"),
            patch.object(studio_router, "save_checked_audio_upload", return_value="dummy.wav"),
            patch.object(studio_router.os.path, "exists", return_value=False),
            patch.object(
                studio_router,
                "render_master_full",
                return_value=(b"MP3BYTES", "audio/mpeg", "mp3", {"lufs": -9.5}),
            ),
        ):
            # Spoofed kkiriplug.com origin BEFORE consumeFeature on hub backend -> 402 blocked
            spoof = self.client.post(
                "/api/master-full",
                headers={"Authorization": "Bearer tok", "Origin": "https://www.kkiriplug.com"},
                files={"file": ("demo.wav", wav_bytes, "audio/wav")},
            )
            self.assertEqual(spoof.status_code, 402)

            # Real flow: kkiriplug.com backend consumes free pass FIRST, then calls hitsong backend
            self.svc.consume_feature(uid, "mastering")
            real = self.client.post(
                "/api/master-full",
                headers={"Authorization": "Bearer tok", "Origin": "https://www.kkiriplug.com"},
                files={"file": ("demo.wav", wav_bytes, "audio/wav")},
            )
            self.assertEqual(real.status_code, 200)
            self.assertEqual(real.headers.get("X-KKIRI-Shells-Spent"), "0")
            self.assertEqual(real.headers.get("X-KKIRI-Used-Source"), "hub_delegated")
            # Confirm master_used stayed at 1 (no double consumption)
            after = self.svc.get_status(uid)
            self.assertEqual(after["daily_pass"]["master_used"], 1)

    def test_cors_and_delegated_origins_configured_for_kkiriplug(self) -> None:
        main_src = (Path(__file__).resolve().parent / "main.py").read_text(encoding="utf-8")
        self.assertIn("https://www.kkiriplug.com", main_src)
        self.assertIn("https://kkiriplug.com", main_src)
        self.assertIn("https://kkiri-plug.pages.dev", main_src)
        self.assertIn("kkiri-?plug\\.pages\\.dev", main_src)

        class _FakeReq:
            def __init__(self, headers):
                self.headers = headers

        self.assertTrue(runtime.is_delegated_hub_request(_FakeReq({"origin": "https://kkiri-plug.pages.dev"})))
        self.assertTrue(runtime.is_delegated_hub_request(_FakeReq({"origin": "https://preview-123.kkiri-plug.pages.dev"})))
        self.assertTrue(runtime.is_delegated_hub_request(_FakeReq({"origin": "https://www.kkiriplug.com"})))
        self.assertFalse(runtime.is_delegated_hub_request(_FakeReq({"origin": "https://kkiri-ai.netlify.app"})))


if __name__ == "__main__":
    unittest.main()
