"""Unit tests for backend audio duration limits (server protection <= 6 minutes)."""

import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import runtime  # noqa: E402
from routers import studio  # noqa: E402


def _make_wav_bytes(seconds: float, sr: int = 8000) -> bytes:
    buf = io.BytesIO()
    samples = np.zeros(int(round(seconds * sr)), dtype=np.float32)
    sf.write(buf, samples, sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


class AudioLimitTests(unittest.TestCase):
    def test_default_duration_limit_is_6_minutes(self):
        self.assertEqual(runtime.MAX_AUDIO_DURATION_SEC, 360.0)

    def test_validate_audio_duration_allows_short_and_rejects_over_limit(self):
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as f:
            tmp_path = f.name
        try:
            with sf.SoundFile(tmp_path, "w", samplerate=8000, channels=1, subtype="PCM_16") as wf:
                wf.write(np.zeros(8000 * 3, dtype=np.float32))

            dur = runtime.validate_audio_duration(tmp_path, max_duration_sec=360.0)
            self.assertAlmostEqual(dur, 3.0, places=2)

            with patch.object(runtime, "probe_audio_duration_sec", return_value=362.0):
                with self.assertRaises(HTTPException) as ctx:
                    runtime.validate_audio_duration(tmp_path, max_duration_sec=360.0)
                self.assertEqual(ctx.exception.status_code, 400)
                self.assertIn("6분", ctx.exception.detail)
                self.assertIn("6:02", ctx.exception.detail)
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)

    def test_master_preview_rejects_over_6_minutes_before_heavy_dsp(self):
        app = FastAPI()
        app.include_router(studio.build_studio_router(lambda *args, **kwargs: None))
        client = TestClient(app)

        wav_bytes = _make_wav_bytes(seconds=2.0)
        with patch.object(runtime, "probe_audio_duration_sec", return_value=420.0), patch.object(
            studio, "render_master_preview"
        ) as mock_render:
            resp = client.post(
                "/api/master-preview",
                files={"file": ("long_mix.wav", wav_bytes, "audio/wav")},
                data={"style": "balanced", "intensity": "standard"},
            )

        self.assertEqual(resp.status_code, 400)
        self.assertIn("6분", resp.json()["detail"])
        mock_render.assert_not_called()

    def test_master_full_rejects_over_6_minutes_without_deducting_shells(self):
        app = FastAPI()
        app.include_router(studio.build_studio_router(lambda *args, **kwargs: None))
        client = TestClient(app)

        wav_bytes = _make_wav_bytes(seconds=2.0)
        with patch.object(
            studio,
            "verify_supabase_user_token",
            return_value={"user_id": "u-dur", "email": "user@example.com"},
        ), patch.object(
            studio.HUB_ECONOMY,
            "verify_can_use",
            return_value={"mission_shells": 20},
        ), patch.object(runtime.DEEP_COACH_GUARD, "check_quota"), patch.object(
            runtime.DEEP_COACH_GUARD, "acquire_user_inflight", return_value=True
        ), patch.object(runtime.DEEP_COACH_GUARD, "release_user_inflight") as mock_release, patch.object(
            studio.HUB_ECONOMY, "consume_feature"
        ) as mock_consume, patch.object(
            runtime, "probe_audio_duration_sec", return_value=365.0
        ), patch.object(
            studio, "render_master_full"
        ) as mock_render:
            resp = client.post(
                "/api/master-full",
                headers={"Authorization": "Bearer tok"},
                files={"file": ("long_mix.wav", wav_bytes, "audio/wav")},
                data={"style": "balanced", "intensity": "standard", "output_format": "mp3"},
            )

        self.assertEqual(resp.status_code, 400)
        self.assertIn("6분", resp.json()["detail"])
        mock_render.assert_not_called()
        mock_consume.assert_not_called()
        mock_release.assert_called_once_with("u-dur")


if __name__ == "__main__":
    unittest.main()
