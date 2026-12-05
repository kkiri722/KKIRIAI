"""Unit tests for KKIRI AI Album Cover Studio router (backend/routers/cover.py)."""

import base64
import io
import json
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

from PIL import Image

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from routers import cover  # noqa: E402


class CoverTests(unittest.TestCase):
    def test_build_prompts_respects_style_and_user_across_all_variants(self):
        pal, variants = cover._build_prompts(
            genre="k-pop",
            valence=0.72,
            energy=0.81,
            acousticness=0.15,
            tempo=128.0,
            user_prompt="비오는 새벽 네온사인",
            art_style="analog_film",
            title="Midnight Chrome",
            artist="KKIRI",
            typography=True,
            market="kr",
        )
        self.assertIn("colors", pal)
        self.assertEqual([v["id"] for v in variants], ["A", "B", "C"])
        for v in variants:
            p = v["prompt"]
            self.assertIn("Kodak Portra 400", p)
            self.assertIn("rainy", p)
            self.assertIn("neon signs", p)
            self.assertNotIn("BPM", p)
            self.assertIn("Absolutely no text", p)
            self.assertIn("Clean, uncluttered".lower(), p.lower())

    def test_direct_cover_prompts_with_gemini_parses_sanitizes_and_guards(self):
        fake_response = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps(
                                    {
                                        "A": "Commercial hero still life of chrome headphones beside BTS poster and blood light reflections on dark obsidian glass.",
                                        "B": "Rain-soaked Seoul subway window at dawn, warm bokeh streetlamps and cinematic Kodak film grain atmosphere with dramatic shadows.",
                                        "C": "Sculptural translucent liquid-metal cassette suspended in soft cyan studio rim lighting against deep charcoal void.",
                                    }
                                )
                            }
                        ]
                    }
                }
            ]
        }

        captured_urls = []

        def fake_http_json(url, payload, headers, timeout=45):
            captured_urls.append((url, payload))
            return fake_response

        with patch.object(cover, "_http_json", side_effect=fake_http_json):
            res = cover._direct_cover_prompts_with_gemini(
                "fake-gemini-key",
                genre="r-n-b",
                valence=0.35,
                energy=0.55,
                acousticness=0.30,
                tempo=92.0,
                user_prompt="비 오는 새벽 지하철 창밖",
                art_style="analog_film",
                title="새벽 감성",
                artist="뉴진스",
                typography=True,
                market="kr",
                pal={"hue": "cool melancholic", "signature_colors": ["#1e3a8a"]},
            )

        self.assertIsNotNone(res)
        self.assertEqual(set(res.keys()), {"A", "B", "C"})
        self.assertTrue(captured_urls[0][0].endswith("gemini-2.5-flash:generateContent"))
        self.assertNotIn("BTS", res["A"])
        self.assertIn("contemporary music icon", res["A"])
        self.assertNotIn("blood", res["A"].lower())
        self.assertIn("red light", res["A"])
        for val in res.values():
            self.assertIn("Absolutely no text", val)

    def test_direct_cover_prompts_with_gemini_falls_back_on_failure(self):
        with patch.object(cover, "_http_json", side_effect=RuntimeError("network timeout")):
            res = cover._direct_cover_prompts_with_gemini(
                "fake-gemini-key",
                genre="pop",
                valence=0.6,
                energy=0.6,
                acousticness=0.2,
                tempo=115.0,
                user_prompt="밤하늘",
                art_style="y2k_chrome",
                title="Night",
                artist="KKIRI",
                typography=False,
                market="global",
                pal={"hue": "balanced twilight"},
            )
        self.assertIsNone(res)

    def test_generate_real_image_google_sends_aspect_ratio_and_retries_on_400(self):
        img = Image.new("RGB", (64, 64), color=(20, 200, 120))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        b64_png = base64.b64encode(buf.getvalue()).decode("ascii")

        calls = []

        def fake_http_json(url, payload, headers, timeout=45):
            calls.append(payload)
            if len(calls) == 1:
                raise urllib.error.HTTPError(
                    url, 400, "Bad Request", None, io.BytesIO(b"imageConfig not supported")
                )
            return {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {"inlineData": {"mimeType": "image/png", "data": b64_png}}
                            ]
                        }
                    }
                ]
            }

        with patch.object(cover, "_http_json", side_effect=fake_http_json):
            uri = cover._generate_real_image("google", "fake-key", "A sculptural chrome sphere")

        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]["generationConfig"]["imageConfig"]["aspectRatio"], "1:1")
        self.assertNotIn("imageConfig", calls[1]["generationConfig"])
        self.assertTrue(uri.startswith("data:image/jpeg;base64,"))

    def test_encode_compact_image_uri_returns_jpeg_data_uri(self):
        img = Image.new("RGBA", (32, 32), color=(255, 80, 140, 200))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        uri = cover._encode_compact_image_uri(buf.getvalue(), "image/png")
        self.assertTrue(uri.startswith("data:image/jpeg;base64,"))
        decoded = base64.b64decode(uri.split(",", 1)[1])
        with Image.open(io.BytesIO(decoded)) as out_img:
            self.assertEqual(out_img.format, "JPEG")
            self.assertEqual(out_img.size, (32, 32))


if __name__ == "__main__":
    unittest.main()
