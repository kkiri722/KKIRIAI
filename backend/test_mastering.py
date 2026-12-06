"""Unit tests for KKIRI MASTER genre micro-offsets and 24-bit WAV output."""

import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import soundfile as sf
from fastapi import FastAPI
from fastapi.testclient import TestClient

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

import mastering_engine  # noqa: E402
from routers import studio  # noqa: E402


def _make_test_stereo(seconds: float = 3.0, sr: int = 48000) -> np.ndarray:
    t = np.linspace(0.0, seconds, int(sr * seconds), endpoint=False, dtype=np.float32)
    l_ch = 0.12 * np.sin(2.0 * np.pi * 80.0 * t) + 0.06 * np.sin(2.0 * np.pi * 1200.0 * t)
    r_ch = 0.11 * np.sin(2.0 * np.pi * 80.0 * t) + 0.05 * np.sin(2.0 * np.pi * 2400.0 * t)
    return np.vstack([l_ch, r_ch]).astype(np.float32)


class MasteringTests(unittest.TestCase):
    def test_normalize_master_genre_aliases(self):
        self.assertEqual(mastering_engine.normalize_master_genre(None), "auto")
        self.assertEqual(mastering_engine.normalize_master_genre("unknown_genre"), "auto")
        self.assertEqual(mastering_engine.normalize_master_genre("POP"), "k-pop")
        self.assertEqual(mastering_engine.normalize_master_genre("rap"), "hip-hop")
        self.assertEqual(mastering_engine.normalize_master_genre("RnB"), "r-n-b")
        self.assertEqual(mastering_engine.normalize_master_genre("Electronic"), "edm")
        self.assertEqual(mastering_engine.normalize_master_genre("ballad"), "acoustic")

    def test_process_master_dsp_auto_and_genre_offsets_clip_safe(self):
        y = _make_test_stereo(seconds=3.0)
        y_def, m_def = mastering_engine.process_master_dsp(y, style="balanced", intensity="standard")
        y_auto, m_auto = mastering_engine.process_master_dsp(y, style="balanced", intensity="standard", genre="auto")

        self.assertEqual(m_def["genre"], "auto")
        self.assertEqual(m_auto["genre"], "auto")
        np.testing.assert_allclose(y_def, y_auto, atol=1e-7)

        y_hip, m_hip = mastering_engine.process_master_dsp(y, style="balanced", intensity="standard", genre="hip-hop")
        y_aco, m_aco = mastering_engine.process_master_dsp(y, style="balanced", intensity="standard", genre="acoustic")

        self.assertEqual(m_hip["genre"], "hip-hop")
        self.assertEqual(m_aco["genre"], "acoustic")
        self.assertLess(m_aco["target_lufs"], m_hip["target_lufs"])
        self.assertLessEqual(m_hip["after"]["true_peak_dbtp"], -0.95)
        self.assertLessEqual(m_aco["after"]["true_peak_dbtp"], -0.95)
        self.assertTrue(np.all(np.isfinite(y_hip)))
        self.assertTrue(np.all(np.isfinite(y_aco)))

    def test_encode_audio_bytes_outputs_24bit_48k_wav(self):
        y = _make_test_stereo(seconds=1.0)
        wav_bytes, mime = mastering_engine._encode_audio_bytes(y, fmt="wav")
        self.assertEqual(mime, "audio/wav")
        info = sf.info(io.BytesIO(wav_bytes))
        self.assertEqual(info.samplerate, 48000)
        self.assertEqual(info.channels, 2)
        self.assertEqual(info.subtype, "PCM_24")

    def test_master_preview_route_forwards_normalized_genre(self):
        app = FastAPI()
        app.include_router(studio.build_studio_router(lambda *args, **kwargs: None))
        client = TestClient(app)

        mock_cached = {
            "preview_id": "pid-g",
            "clip_duration": 30.0,
            "after_audio_url": "data:audio/mp3;base64,AAA",
        }
        with patch.object(studio, "render_master_preview_from_cache", return_value=mock_cached) as mock_render:
            resp = client.post(
                "/api/master-preview",
                data={"preview_id": "pid-g", "style": "punch", "intensity": "standard", "genre": "rap"},
            )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["genre"], "hip-hop")
        self.assertEqual(mock_render.call_args.args[4], "hip-hop")


if __name__ == "__main__":
    unittest.main()
