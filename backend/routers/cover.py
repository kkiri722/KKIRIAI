"""AI Big-Data Album Cover Studio router (/api/cover-trends-stats, /api/generate-cover)."""

from __future__ import annotations

import base64 as _b64
import colorsys
import csv
import html as _html
import io
import json
import os
import random
import re as _re
import threading
import time
import urllib.error as _urlerr
import urllib.request as _urlreq
from datetime import datetime

from fastapi import APIRouter, Form, Header, HTTPException, Request

from hub_economy import (
    EconomyError,
    HUB_ECONOMY,
    is_admin_email,
    verify_supabase_user_token,
)
from runtime import (
    DEEP_COACH_GUARD,
    HERE_DIR,
    ensure_monthly_chart_fresh,
    extract_bearer_token,
    get_client_ip,
    register_cover_trends_reloader,
)

router = APIRouter(tags=["cover"])

_COVER_GENRES = {"k-pop", "pop", "hip-hop", "r-n-b", "indie-pop", "edm", "rock", "acoustic", "singer-songwriter"}

_ART_STYLES = {
    "y2k_chrome": (
        "sculptural liquid-metal 3D chrome and frosted translucent glass typography-free object study, "
        "high-fashion studio macro lens lighting, iridescent holographic caustic reflections, "
        "tactile metallic surfaces, vibrant editorial color grading"
    ),
    "analog_film": (
        "authentic Kodak Portra 400 35mm medium-format film photograph, Leica 50mm f/1.4 shallow depth of field, "
        "organic silver-halide film grain, gentle warm halation around highlights, candid lived-in atmosphere, "
        "natural editorial color palette"
    ),
    "emotional_anime": (
        "theatrical hand-painted anime cinema still, Makoto-style luminous twilight sky, painterly brush textures, "
        "delicate rim lighting and atmospheric volumetric dust, rich emotional color depth, fine illustration detail"
    ),
    "minimal_typo": (
        "high-concept Swiss gallery fine-art sleeve photography, single sculpted focal subject isolated against "
        "expansive tactile paper or matte stone negative space, crisp directional museum lighting, bold silhouette"
    ),
    "dark_cyberpunk": (
        "anamorphic widescreen-grade moody neon cinema still, rain-slicked asphalt reflections, volumetric fog, "
        "deep crushed shadows contrasting electric cyan and magenta rim light, authentic filmic grain"
    ),
}

_STYLE_LABELS = {
    "y2k_chrome": "고채도 Y2K 크롬 + 네온 블루 포인트",
    "analog_film": "아날로그 필름 실사 + 웜 그레인",
    "emotional_anime": "감성 일러스트 + 파스텔 하늘",
    "minimal_typo": "미니멀 타이포 + 여백 구도",
    "dark_cyberpunk": "다크 사이버펑크 + 네온 글로우",
}

# 안전 필터: 실존 아티스트명 / 선정적·폭력적 단어 사전 치환
_ARTIST_BLOCKLIST = [
    "bts", "blackpink", "newjeans", "aespa", "ive", "twice", "iu", "taylor swift", "drake", "beyonce",
    "the weeknd", "billie eilish", "dua lipa", "ariana grande", "bruno mars", "ed sheeran", "justin bieber",
    "방탄소년단", "블랙핑크", "뉴진스", "에스파", "아이브", "트와이스", "아이유", "지드래곤", "싸이", "테일러 스위프트",
]
_UNSAFE_WORDS = {
    "nude": "silhouette", "naked": "silhouette", "sex": "romance", "sexy": "elegant", "porn": "art",
    "blood": "red light", "gore": "dark mood", "kill": "fade", "gun": "object", "weapon": "object",
    "suicide": "melancholy", "drug": "haze", "violence": "tension", "corpse": "shadow",
    "누드": "실루엣", "나체": "실루엣", "섹시": "우아한", "야한": "우아한", "살인": "긴장감",
    "마약": "안개", "자살": "우수", "시체": "그림자", "폭력": "긴장감",
}
_KO_EN_HINTS = {
    "비오는": "rainy", "비 오는": "rainy", "새벽": "dawn", "서울": "Seoul", "네온사인": "neon signs", "네온": "neon",
    "밤하늘": "night sky", "몽환": "dreamy", "빈티지": "vintage", "필름": "film", "크롬": "chrome",
    "미니멀": "minimal", "오브제": "object", "바다": "ocean", "도시": "city", "꽃": "flowers", "하늘": "sky",
    "달": "moon", "별": "stars", "거리": "street", "자동차": "car", "여름": "summer", "겨울": "winter",
}


def _sanitize_safety_only(text: str) -> str:
    """실존 아티스트명 및 선정적·폭력적 단어만 안전 치환하며 한국어 문장은 그대로 보존한다."""
    t = (text or "").strip()[:220]
    for name in _ARTIST_BLOCKLIST:
        pat = (r"\b" + _re.escape(name) + r"\b") if name.isascii() else _re.escape(name)
        t = _re.sub(pat, "contemporary music icon", t, flags=_re.IGNORECASE)
    for bad, good in _UNSAFE_WORDS.items():
        if _re.fullmatch(r"[A-Za-z ]+", bad):
            t = _re.sub(r"\b" + _re.escape(bad) + r"\b", good, t, flags=_re.IGNORECASE)
        else:
            t = t.replace(bad, good)
    t = _re.sub(r"[#]", " ", t)
    return _re.sub(r"\s+", " ", t).strip()


def _sanitize_text(text: str) -> str:
    t = _sanitize_safety_only(text)[:200]
    for ko, en in _KO_EN_HINTS.items():
        t = t.replace(ko, en)
    return _re.sub(r"\s+", " ", t).strip()


_COVER_TRENDS = {"global": {}, "kr": {}, "meta": {"total_rows": 0, "kr_rows": 0, "countries": 0}}


def _load_cover_trends() -> None:
    """backend/cover_trends.csv(15,824곡+)를 읽어 TF-IDF(상대 빈도 Lift) 기반 장르 고유 시그니처 컬러 및 국내/글로벌 마켓 통계 생성."""
    path = os.path.join(HERE_DIR, "cover_trends.csv")
    if not os.path.isfile(path):
        return
    try:
        rows = []
        countries = set()
        with open(path, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                rows.append(row)
                if row.get("country"):
                    countries.add(row["country"])

        def _compute_scope(filter_kr: bool):
            acc = {}
            global_bins = {}
            global_color_mass = 0.0
            for row in rows:
                cc = row.get("country", "us")
                is_kr_focused = (cc in ("kr", "jp")) or (row.get("genre") == "k-pop")
                if filter_kr and not is_kr_focused:
                    continue
                w_row = 3.0 if (filter_kr and cc == "kr") else (2.0 if (filter_kr and row.get("genre") == "k-pop") else (1.8 if cc == "kr" else 1.0))
                g = acc.setdefault(row["genre"], {"n": 0, "w": 0.0, "b": 0.0, "s": 0.0, "neutral": 0.0, "bins": {}, "color_mass": 0.0})
                g["n"] += 1
                g["w"] += w_row
                g["b"] += float(row.get("brightness") or 0.5) * w_row
                g["s"] += float(row.get("saturation") or 0.35) * w_row
                for i in (1, 2, 3):
                    hx = row.get(f"color{i}", "")
                    share = float(row.get(f"share{i}") or 0) * w_row
                    if len(hx) == 7 and share > 0:
                        r, gg, b = int(hx[1:3], 16), int(hx[3:5], 16), int(hx[5:7], 16)
                        _h, _s, _v = colorsys.rgb_to_hsv(r / 255, gg / 255, b / 255)
                        if _s < 0.22 or _v < 0.16 or (_v > 0.90 and _s < 0.18):
                            g["neutral"] += share
                            continue
                        # 12색상환 × 2명도(Vivid / Deep) 버킷으로 정교하게 양자화
                        hue_bin = int(_h * 12) % 12
                        val_bin = 1 if _v >= 0.55 else 0
                        key = (hue_bin, val_bin)
                        bin_ = g["bins"].setdefault(key, [0.0, 0.0, 0.0, 0.0])
                        bin_[0] += share
                        bin_[1] += r * share
                        bin_[2] += gg * share
                        bin_[3] += b * share
                        g["color_mass"] += share
                        global_bins[key] = global_bins.get(key, 0.0) + share
                        global_color_mass += share

            out = {}
            for genre, g in acc.items():
                if g["w"] <= 0:
                    continue
                scored = []
                g_mass = max(g["color_mass"], 1e-6)
                tot_mass = max(global_color_mass, 1e-6)
                for key, t in g["bins"].items():
                    if t[0] <= 0:
                        continue
                    p_g = t[0] / g_mass
                    p_all = global_bins.get(key, t[0]) / tot_mass
                    # TF-IDF Lift: 해당 장르에서 유독 두드러지는 시그니처 컬러 우선 선발
                    lift = (p_g / max(p_all, 1e-6)) ** 0.65 * (p_g ** 0.35)
                    hx_avg = "#%02x%02x%02x" % (int(t[1] / t[0]), int(t[2] / t[0]), int(t[3] / t[0]))
                    scored.append((lift, hx_avg, round(p_g, 3)))
                scored.sort(key=lambda x: -x[0])
                colors = [(hx, sh) for _, hx, sh in scored[:3]]
                out[genre] = {
                    "n": g["n"],
                    "brightness": round(g["b"] / g["w"], 3),
                    "saturation": round(g["s"] / g["w"], 3),
                    "neutral": round(g["neutral"] / (3 * g["w"]), 3),
                    "colors": colors,
                }
            return out

        _COVER_TRENDS["global"] = _compute_scope(filter_kr=False)
        _COVER_TRENDS["kr"] = _compute_scope(filter_kr=True)
        # 하위 호환: _COVER_TRENDS[genre] 직접 접근 시 global 통계 반환
        for k, v in _COVER_TRENDS["global"].items():
            _COVER_TRENDS[k] = v
        _COVER_TRENDS["meta"] = {
            "total_rows": len(rows),
            "kr_rows": sum(1 for r in rows if r.get("country") in ("kr", "jp") or r.get("genre") == "k-pop"),
            "countries": len(countries) or 21,
        }
    except Exception as e:
        print(f"[cover-trends] CSV 로드 실패: {e}")


def _color_name(hexcode: str) -> str:
    r, g, b = int(hexcode[1:3], 16) / 255, int(hexcode[3:5], 16) / 255, int(hexcode[5:7], 16) / 255
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if v < 0.2:
        return "deep black"
    if s < 0.14:
        return "pure white" if v > 0.8 else "cool gray"
    d = h * 360
    names = [
        (15, "crimson red"), (42, "amber orange"), (68, "golden yellow"),
        (155, "emerald green"), (198, "cyber cyan"), (252, "electric blue"),
        (292, "neon purple"), (338, "magenta pink"), (361, "crimson red"),
    ]
    name = next(n for lim, n in names if d < lim)
    prefix = "pastel " if (v > 0.82 and s < 0.55) else ("deep " if v < 0.5 else "vivid ")
    return prefix + name


_load_cover_trends()
register_cover_trends_reloader(_load_cover_trends)


def _get_genre_trend(genre: str, market: str = "kr") -> dict:
    scope = _COVER_TRENDS.get("kr" if market == "kr" else "global", {})
    return scope.get(genre) or _COVER_TRENDS.get("global", {}).get(genre) or {}


def _chart_mood_keywords(genre: str, market: str = "kr") -> list:
    """사전 수집한 15,824곡 차트 커버 CSV 기반 시각 무드 키워드 (TF-IDF 시그니처 컬러 반영)."""
    t = _get_genre_trend(genre, market)
    if not t:
        return []
    kws = []
    if t.get("colors"):
        kws.append("signature chart cover palette: " + ", ".join(_color_name(c) for c, _ in t["colors"]))
    if t.get("neutral", 0) >= 0.35:
        kws.append("high-contrast neutral base with striking signature accent colors")
    kws.append("bright, airy lighting" if t["brightness"] >= 0.56 else ("dark, moody dramatic lighting" if t["brightness"] < 0.46 else "balanced cinematic lighting"))
    kws.append("highly saturated vivid colors" if t["saturation"] >= 0.36 else ("muted vintage desaturated colors" if t["saturation"] < 0.26 else "moderately saturated modern colors"))
    if market == "kr":
        kws.append("Korean streaming chart (Melon/Genie) trendy visual sensibility, clean focal point")
    else:
        kws.append("Global Billboard/Apple Music chart-topping cover aesthetic")
    return kws


_GENRE_BASE_MOOD = {
    "k-pop": "glossy pastel-to-neon palette, centered hero object, trendy idol-era album look",
    "pop": "vivid color blocking, clean centered composition, modern pop cover",
    "hip-hop": "high contrast, gritty street texture, bold off-center composition",
    "r-n-b": "moody warm light, soft shadows, intimate close framing",
    "indie-pop": "dreamy soft focus, muted pastels, handmade texture",
    "edm": "electric neon beams, kinetic light trails, dark background with glowing center",
    "rock": "raw grain, dramatic lighting, strong diagonal composition",
    "acoustic": "warm natural light, wood and fabric textures, calm still life",
    "singer-songwriter": "quiet intimate scene, soft window light, film-like melancholy",
}


def _palette_from_dna(genre: str, valence: float, energy: float, acousticness: float, art_style: str) -> dict:
    """오디오 DNA → 색채 팔레트/질감/구도."""
    if valence >= 0.65:
        hue_words, colors = "warm sunny", ["#ffd166", "#ff7aa8", "#7cf2ff"]
    elif valence >= 0.4:
        hue_words, colors = "balanced twilight", ["#a78bfa", "#38bdf8", "#f9a8d4"]
    else:
        hue_words, colors = "cool melancholic", ["#1e3a8a", "#6d28d9", "#0ea5e9"]
    if energy >= 0.7:
        sat, comp = "highly saturated, high contrast", "dynamic diagonal composition, motion"
    elif energy >= 0.45:
        sat, comp = "moderately saturated", "balanced centered composition"
    else:
        sat, comp = "desaturated, soft", "calm minimal composition with generous negative space"
    if acousticness >= 0.55:
        texture = "organic paper and film grain texture"
    elif acousticness >= 0.25:
        texture = "mixed soft grain and subtle gloss"
    else:
        texture = "clean digital gloss, sharp reflections"
    if art_style == "y2k_chrome":
        colors = ["#c7d2fe", "#38bdf8", "#e879f9"]
    elif art_style == "dark_cyberpunk":
        colors = ["#06b6d4", "#d946ef", "#0f172a"]
    elif art_style == "analog_film":
        colors = ["#f59e0b", "#b45309", "#78716c"]
    elif art_style == "minimal_typo":
        colors = ["#f4f4f5", "#18181b", colors[0]]
    return {"hue": hue_words, "sat": sat, "comp": comp, "texture": texture, "colors": colors}


_ART_GUARD_TAIL = (
    "Full-bleed edge-to-edge 1:1 square commercial album cover, no borders, no frames, "
    "no split panels, no collage, no plastic CGI look, no amateur clipart, no muddy gradients. "
    "STRICT: Absolutely no text, no letters, no words, no numbers, no logos, no watermark."
)


def _describe_audio_visual_mood(valence: float, energy: float, acousticness: float, tempo: float) -> str:
    """오디오 DNA 수치를 이미지 모델이 이해할 수 있는 시각적 분위기·조명·움직임 묘사로 변환한다."""
    mood = "radiant uplifting golden warmth" if valence >= 0.65 else (
        "twilight bittersweet urban poise" if valence >= 0.4 else "deep introspective nocturnal melancholy"
    )
    motion = "kinetic blurred light motion and bold diagonal dynamism" if (energy >= 0.7 or tempo >= 126) else (
        "poised editorial stillness with subtle atmospheric drift" if energy < 0.45 else "balanced studio depth and crisp focus"
    )
    material = "tactile organic materials, raw fabric, weathered wood and warm daylight" if acousticness >= 0.55 else (
        "sleek glass, brushed metal, specular studio reflections" if acousticness < 0.25 else "layered analog grain with refined studio highlights"
    )
    return f"{mood}; {motion}; {material}"


def _build_prompts(genre, valence, energy, acousticness, tempo, user_prompt, art_style, title, artist, typography, market="kr"):
    pal = _palette_from_dna(genre, valence, energy, acousticness, art_style)
    trend = _get_genre_trend(genre, market)
    sig_colors = [c for c, _ in trend.get("colors", [])]
    if sig_colors:
        pal["signature_colors"] = sig_colors
        pal["colors"] = [sig_colors[0], pal["colors"][1], sig_colors[1] if len(sig_colors) > 1 else pal["colors"][2]]
    base_mood = _GENRE_BASE_MOOD.get(genre, _GENRE_BASE_MOOD["pop"])
    chart_kws = _chart_mood_keywords(genre, market)
    safe_user = _sanitize_text(user_prompt)
    style_desc = _ART_STYLES.get(art_style, _ART_STYLES["y2k_chrome"])
    visual_mood = _describe_audio_visual_mood(valence, energy, acousticness, tempo)
    subject_clause = f"featuring {safe_user} as the unmistakable visual focal point" if safe_user else "featuring a singular iconic symbolic centerpiece"
    typo_space = (
        "Compose with clean, uncluttered visual breathing room along the lower or upper edge for clean overlay typography."
        if typography
        else ""
    )
    tail = f"{typo_space} {_ART_GUARD_TAIL}".strip()

    a = (
        f"Commercial flagship {genre} album artwork {subject_clause}, crafted in {style_desc}. "
        f"{base_mood}, {', '.join(chart_kws)}, {pal['hue']} palette, {pal['sat']}, high thumbnail readability. {tail}"
    )
    b = (
        f"Atmospheric editorial {genre} album cover {subject_clause}, styled as {style_desc}. "
        f"{visual_mood}, {pal['hue']} color harmony, {pal['texture']}, {pal['comp']}, evocative storytelling depth. {tail}"
    )
    c = (
        f"Bold gallery sculptural centerpiece {genre} cover {subject_clause}, rendered in {style_desc}. "
        f"{pal['hue']} palette grounded with {pal['texture']}, crisp directional rim lighting and striking silhouette. {tail}"
    )
    return pal, [
        {"id": "A", "label": "시안 A · 차트 트렌드형", "prompt": a},
        {"id": "B", "label": "시안 B · 감성·아트워크형", "prompt": b},
        {"id": "C", "label": "시안 C · 유저 커스텀 집중형", "prompt": c},
    ]


def _direct_cover_prompts_with_gemini(
    api_key: str,
    *,
    genre: str,
    valence: float,
    energy: float,
    acousticness: float,
    tempo: float,
    user_prompt: str,
    art_style: str,
    title: str,
    artist: str,
    typography: bool,
    market: str,
    pal: dict,
) -> dict[str, str] | None:
    """Gemini Flash 텍스트 아트 디렉터를 1회 호출해 한글 장면·장르·무드·스타일을 3가지 영문 프롬프트로 고도화한다."""
    if not api_key:
        return None

    env_model = (os.environ.get("GEMINI_ART_DIRECTOR_MODEL") or "").strip()
    candidates_raw = [env_model, "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash"]
    models: list[str] = []
    for m in candidates_raw:
        if m and m not in models:
            models.append(m)

    safe_user_raw = _sanitize_safety_only(user_prompt)
    safe_title_raw = _sanitize_safety_only(title)[:40]
    safe_artist_raw = _sanitize_safety_only(artist)[:30]
    style_desc = _ART_STYLES.get(art_style, _ART_STYLES["y2k_chrome"])
    visual_mood = _describe_audio_visual_mood(valence, energy, acousticness, tempo)
    sig_names = ", ".join(_color_name(c) for c in pal.get("signature_colors", [])) or pal.get("hue", "balanced studio palette")
    market_desc = "Korean streaming charts (Melon/Genie/FLO) high-impact CTR aesthetic" if market == "kr" else "Global Billboard/Spotify/Apple Music editorial sleeve aesthetic"
    breathing_rule = (
        "Reserve clean, uncluttered dark or soft negative space near the bottom or top edge so external typography overlays legibly."
        if typography
        else "Balance composition across the full square frame with no margin gaps."
    )

    director_instruction = (
        "You are an elite commercial music album cover art director. Return ONLY a strict JSON object with keys \"A\", \"B\", \"C\".\n"
        "Each value must be a single vivid, concrete English image generation prompt (65 to 110 words) specifying: "
        "exact physical subject/scene, camera lens/medium, lighting setup, color palette, surface texture, and spatial composition.\n"
        "Requirements:\n"
        "1) Translate and visually elevate any Korean scene/keywords faithfully into rich visual imagery.\n"
        "2) Use the song title/artist ONLY for subtle poetic thematic atmosphere—NEVER instruct the image generator to draw, spell, or render ANY text, letters, numbers, or logos.\n"
        "3) All three concepts MUST honor the chosen Art Style AND User Scene Motif, while diverging cleanly:\n"
        "   - A: Commercial flagship hero shot with unmistakable focal readability even at tiny streaming thumbnail size.\n"
        "   - B: Atmospheric cinematic/editorial storytelling scene with evocative lighting and lens depth.\n"
        "   - C: Iconic sculptural object or bold gallery graphic centerpiece directly spotlighting the user motif.\n"
        "4) Avoid generic music buzzwords like BPM numbers, abstract adjectives, split collages, borders, or plastic CGI clichés.\n"
        f"5) {breathing_rule}\n\n"
        f"Brief:\n"
        f"- Market: {market_desc}\n"
        f"- Genre: {genre}\n"
        f"- Art Style ({art_style}): {style_desc}\n"
        f"- Sonic Visual Mood: {visual_mood}\n"
        f"- Signature Color Palette: {sig_names}\n"
        f"- User Scene Motif: {safe_user_raw or '(none provided — invent an iconic subject matching the genre and mood)'}\n"
        f"- Song Title (mood inspiration only, NO text in image): {safe_title_raw or '(untitled)'}\n"
        f"- Artist (mood inspiration only, NO text in image): {safe_artist_raw or '(independent)'}"
    )

    base_payload = {
        "contents": [{"parts": [{"text": director_instruction}]}],
        "generationConfig": {
            "temperature": 0.75,
            "maxOutputTokens": 1200,
            "responseMimeType": "application/json",
            "thinkingConfig": {"thinkingBudget": 0},
        },
    }

    last_err: Exception | None = None
    for model_name in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        payload = json.loads(json.dumps(base_payload))
        try:
            resp = _http_json(url, payload, {"x-goog-api-key": api_key}, timeout=12)
        except _urlerr.HTTPError as he:
            err_body = ""
            try:
                err_body = he.read().decode("utf-8", errors="ignore")
            except Exception:
                pass
            if he.code == 400 and "thinking" in err_body.lower():
                payload["generationConfig"].pop("thinkingConfig", None)
                try:
                    resp = _http_json(url, payload, {"x-goog-api-key": api_key}, timeout=12)
                except Exception as retry_err:
                    last_err = retry_err
                    continue
            else:
                last_err = RuntimeError(f"{model_name} HTTP {he.code}: {err_body[:160]}")
                continue
        except Exception as e:
            last_err = e
            continue

        try:
            parts = resp.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            raw_text = "".join(p.get("text", "") for p in parts if isinstance(p, dict) and not p.get("thought")).strip()
            if raw_text.startswith("```"):
                raw_text = raw_text.strip("`").lstrip("json").strip()
            parsed = json.loads(raw_text)
            if not isinstance(parsed, dict):
                raise ValueError("Art Director JSON root is not a dict")
            out: dict[str, str] = {}
            for vid in ("A", "B", "C"):
                val = parsed.get(vid)
                if not isinstance(val, str) or len(val.strip()) < 30:
                    raise ValueError(f"Invalid prompt for variant {vid}")
                cleaned = _sanitize_safety_only(val)
                out[vid] = f"{cleaned} {typo_space_hint(typography)}{_ART_GUARD_TAIL}".strip()
            return out
        except Exception as parse_err:
            last_err = parse_err
            continue

    if last_err is not None:
        print(f"[cover-art-director] fallback: {last_err}")
    return None


def typo_space_hint(typography: bool) -> str:
    return "Clean uncluttered framing edge for overlay typography. " if typography else ""


def _mock_cover_svg(variant_id: str, colors: list, genre: str, valence: float, energy: float,
                    art_style: str, title: str, artist: str, typography: bool, seed: int) -> str:
    """API 키가 없을 때 사용하는 고퀄리티 샘플 앨범 아트(SVG data URI). 1:1, 1024x1024."""
    rnd = random.Random(seed + ord(variant_id))
    c1, c2, c3 = colors[0], colors[1], colors[2]
    if variant_id == "B":
        c1, c2, c3 = c2, c3, c1
    elif variant_id == "C":
        c1, c2, c3 = c3, c1, c2
    dark = art_style == "dark_cyberpunk" or valence < 0.4
    bg_a, bg_b = ("#05050a", c3) if dark else (c1, c2)
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1024" height="1024" viewBox="0 0 1024 1024">',
        '<defs>',
        f'<linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{bg_a}"/><stop offset="1" stop-color="{bg_b}"/></linearGradient>',
        f'<radialGradient id="orb" cx="0.35" cy="0.3" r="0.8"><stop offset="0" stop-color="#ffffff"/><stop offset="0.35" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></radialGradient>',
        f'<linearGradient id="chrome" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="0.45" stop-color="{c1}"/><stop offset="0.5" stop-color="#1e1b4b"/><stop offset="1" stop-color="{c2}"/></linearGradient>',
        '<filter id="blur"><feGaussianBlur stdDeviation="60"/></filter>',
        '<filter id="grain"><feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2"/><feColorMatrix values="0 0 0 0 1  0 0 0 0 1  0 0 0 0 1  0 0 0 0.09 0"/></filter>',
        '</defs>',
        '<rect width="1024" height="1024" fill="url(#bg)"/>',
    ]
    for _ in range(5):
        parts.append(f'<circle cx="{rnd.randint(100, 924)}" cy="{rnd.randint(100, 924)}" r="{rnd.randint(140, 300)}" fill="{rnd.choice([c1, c2, c3])}" opacity="0.45" filter="url(#blur)"/>')
    cx, cy = 512, 470
    if art_style == "y2k_chrome" or variant_id == "A":
        parts.append(f'<ellipse cx="{cx}" cy="{cy}" rx="300" ry="300" fill="url(#chrome)" opacity="0.95"/>')
        parts.append(f'<ellipse cx="{cx - 80}" cy="{cy - 120}" rx="120" ry="60" fill="#fff" opacity="0.55" transform="rotate(-25 {cx - 80} {cy - 120})"/>')
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="360" fill="none" stroke="{c1}" stroke-width="6" opacity="0.8"/>')
    elif art_style == "dark_cyberpunk":
        for i in range(9):
            x = 90 + i * 100
            h = rnd.randint(260, 700)
            parts.append(f'<rect x="{x}" y="{1024 - h}" width="76" height="{h}" fill="#0b0b16" stroke="{rnd.choice([c1, c2])}" stroke-width="3"/>')
        parts.append(f'<circle cx="{cx}" cy="300" r="150" fill="url(#orb)" opacity="0.9"/>')
    elif art_style == "minimal_typo":
        parts.append(f'<circle cx="{cx}" cy="{cy}" r="170" fill="{c3}"/>')
        parts.append(f'<rect x="170" y="760" width="684" height="6" fill="{c3}"/>')
    elif art_style == "analog_film":
        parts.append(f'<circle cx="{cx}" cy="400" r="210" fill="url(#orb)" opacity="0.92"/>')
        parts.append(f'<rect x="0" y="720" width="1024" height="304" fill="#000" opacity="0.25"/>')
    else:
        parts.append(f'<path d="M0 700 Q 256 {520 + int(energy * -150)} 512 700 T 1024 700 L1024 1024 L0 1024Z" fill="{c2}" opacity="0.85"/>')
        parts.append(f'<circle cx="{cx}" cy="360" r="190" fill="url(#orb)"/>')
        for _ in range(26):
            parts.append(f'<circle cx="{rnd.randint(20, 1004)}" cy="{rnd.randint(20, 500)}" r="{rnd.randint(2, 5)}" fill="#fff" opacity="0.8"/>')
    for _ in range(int(3 + energy * 6)):
        y = rnd.randint(40, 980)
        parts.append(f'<line x1="0" y1="{y}" x2="1024" y2="{y}" stroke="#fff" stroke-width="1" opacity="0.08"/>')
    parts.append('<rect width="1024" height="1024" filter="url(#grain)"/>')
    if typography:
        t = _html.escape((title or "UNTITLED")[:22].upper())
        ar = _html.escape((artist or "")[:28].upper())
        fill = "#ffffff" if (dark or art_style != "minimal_typo") else "#18181b"
        parts.append(f'<text x="80" y="880" font-family="Arial Black, Helvetica, sans-serif" font-size="96" font-weight="900" fill="{fill}" letter-spacing="4">{t}</text>')
        if ar:
            parts.append(f'<text x="84" y="940" font-family="Helvetica, Arial, sans-serif" font-size="38" fill="{fill}" opacity="0.8" letter-spacing="10">{ar}</text>')
    parts.append('</svg>')
    svg = "".join(parts)
    return "data:image/svg+xml;base64," + _b64.b64encode(svg.encode("utf-8")).decode("ascii")


def _http_json(url: str, payload: dict, headers: dict, timeout: int = 45):
    req = _urlreq.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with _urlreq.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _build_ai_xmp_bytes(tool_name: str = "KKIRI AI Album Cover Studio") -> bytes:
    """IPTC DigitalSourceType(trainedAlgorithmicMedia) XMP 패킷 생성 (AI 기본법·메타데이터 보존)."""
    xmp_str = (
        '<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>'
        '<x:xmpmeta xmlns:x="adobe:ns:meta/">'
        '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
        '<rdf:Description rdf:about="" '
        'xmlns:Iptc4xmpExt="http://iptc.org/std/Iptc4xmpExt/2008-02-29/" '
        'xmlns:xmp="http://ns.adobe.com/xap/1.0/" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/">'
        '<Iptc4xmpExt:DigitalSourceType>http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia</Iptc4xmpExt:DigitalSourceType>'
        f'<xmp:CreatorTool>{_html.escape(tool_name)}</xmp:CreatorTool>'
        '<dc:description><rdf:Alt><rdf:li xml:lang="x-default">Generated with Generative AI (KKIRI AI)</rdf:li></rdf:Alt></dc:description>'
        '</rdf:Description>'
        '</rdf:RDF>'
        '</x:xmpmeta>'
        '<?xpacket end="w"?>'
    )
    return xmp_str.encode("utf-8")


def _encode_compact_image_uri(raw: bytes, fallback_mime: str = "image/png") -> str:
    """대용량 PNG(장당 ~2.4MB) 경량화를 위해 고화질 JPEG로 변환하면서 AI 생성 XMP 메타데이터를 보존."""
    try:
        from PIL import Image

        xmp_bytes = _build_ai_xmp_bytes()
        with Image.open(io.BytesIO(raw)) as img:
            if img.mode != "RGB":
                img = img.convert("RGB")
            buf = io.BytesIO()
            try:
                img.save(buf, format="JPEG", quality=94, subsampling=0, optimize=True, xmp=xmp_bytes)
            except TypeError:
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=94, subsampling=0, optimize=True)
            return "data:image/jpeg;base64," + _b64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return f"data:{fallback_mime};base64," + _b64.b64encode(raw).decode("ascii")


def _download_as_data_uri(url: str, mime: str = "image/png") -> str:
    with _urlreq.urlopen(url, timeout=60) as resp:
        raw = resp.read()
        mime = resp.headers.get_content_type() or mime
    return _encode_compact_image_uri(raw, mime)


def _resolve_image_provider():
    """(provider, api_key) 반환. 키가 없으면 (None, None) → Mock 모드."""
    provider = (os.environ.get("IMAGE_API_PROVIDER") or "").strip().lower()
    generic = os.environ.get("IMAGE_API_KEY", "").strip()
    env_keys = {
        "replicate": os.environ.get("REPLICATE_API_TOKEN", "").strip(),
        "google": (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip(),
        "openai": os.environ.get("OPENAI_API_KEY", "").strip(),
    }
    if not provider:
        for p in ("replicate", "google", "openai"):
            if env_keys[p]:
                provider = p
                break
    if provider not in env_keys:
        return None, None
    key = generic or env_keys[provider]
    return (provider, key) if key else (None, None)


def _generate_real_image(provider: str, key: str, prompt: str) -> str:
    if provider == "replicate":
        model = os.environ.get("REPLICATE_MODEL", "black-forest-labs/flux-schnell")
        data = _http_json(
            f"https://api.replicate.com/v1/models/{model}/predictions",
            {"input": {"prompt": prompt, "aspect_ratio": "1:1", "output_format": "png", "num_outputs": 1}},
            {"Authorization": f"Bearer {key}", "Prefer": "wait"},
        )
        out = data.get("output")
        if not out and data.get("urls", {}).get("get"):
            for _ in range(40):
                time.sleep(2)
                req = _urlreq.Request(data["urls"]["get"], headers={"Authorization": f"Bearer {key}"})
                with _urlreq.urlopen(req, timeout=30) as r:
                    data = json.loads(r.read().decode("utf-8"))
                if data.get("status") in ("succeeded", "failed", "canceled"):
                    out = data.get("output")
                    break
        if isinstance(out, list):
            out = out[0] if out else None
        if not out:
            raise RuntimeError("replicate: empty output")
        return _download_as_data_uri(out)
    if provider == "google":
        model = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": "1:1"}},
        }
        try:
            data = _http_json(url, payload, {"x-goog-api-key": key})
        except _urlerr.HTTPError as he:
            if he.code == 400:
                fallback_payload = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseModalities": ["IMAGE"]},
                }
                data = _http_json(url, fallback_payload, {"x-goog-api-key": key})
            else:
                raise
        for cand in data.get("candidates", []):
            for part in cand.get("content", {}).get("parts", []):
                inline = part.get("inlineData") or part.get("inline_data")
                if inline and inline.get("data"):
                    mime = inline.get("mimeType") or inline.get("mime_type") or "image/png"
                    return _encode_compact_image_uri(_b64.b64decode(inline["data"]), mime)
        raise RuntimeError("google: no image in response")
    if provider == "openai":
        data = _http_json(
            "https://api.openai.com/v1/images/generations",
            {"model": os.environ.get("OPENAI_IMAGE_MODEL", "gpt-image-1"), "prompt": prompt, "size": "1024x1024", "n": 1},
            {"Authorization": f"Bearer {key}"},
        )
        item = (data.get("data") or [{}])[0]
        if item.get("b64_json"):
            return _encode_compact_image_uri(_b64.b64decode(item["b64_json"]), "image/png")
        if item.get("url"):
            return _download_as_data_uri(item["url"])
        raise RuntimeError("openai: empty result")
    raise RuntimeError("unknown provider")


_COVER_LIMIT_LOCK = threading.Lock()
_COVER_IP_LOG: dict = {}
_COVER_DAY_COUNT = {"day": "", "n": 0}


def _check_cover_quota(ip: str) -> None:
    """실제 이미지 API 호출(유료) 남용 방지: IP당 시간당 한도 + 서버 전체 일일 한도.
    환경변수: COVER_LIMIT_PER_IP_HOUR(기본 5), COVER_LIMIT_PER_DAY(기본 100). 0이면 해당 제한 해제."""
    per_ip = int(os.environ.get("COVER_LIMIT_PER_IP_HOUR", "5"))
    per_day = int(os.environ.get("COVER_LIMIT_PER_DAY", "100"))
    now = time.time()
    today = datetime.now().strftime("%Y-%m-%d")
    with _COVER_LIMIT_LOCK:
        if _COVER_DAY_COUNT["day"] != today:
            _COVER_DAY_COUNT.update(day=today, n=0)
        if per_day and _COVER_DAY_COUNT["n"] >= per_day:
            raise HTTPException(status_code=429, detail="오늘 앨범 커버 생성 한도에 도달했습니다. 내일 다시 이용해 주세요.")
        recent = [t for t in _COVER_IP_LOG.get(ip, []) if now - t < 3600]
        if per_ip and len(recent) >= per_ip:
            raise HTTPException(status_code=429, detail=f"시간당 생성 한도({per_ip}회)를 초과했습니다. 잠시 후 다시 시도해 주세요.")
        recent.append(now)
        _COVER_IP_LOG[ip] = recent
        _COVER_DAY_COUNT["n"] += 1
        if len(_COVER_IP_LOG) > 5000:
            for k in [k for k, v in _COVER_IP_LOG.items() if not v or now - v[-1] > 3600]:
                _COVER_IP_LOG.pop(k, None)


@router.get("/api/cover-trends-stats")
def get_cover_trends_stats():
    ensure_monthly_chart_fresh()
    return {
        "status": "success",
        "meta": _COVER_TRENDS.get("meta", {"total_rows": 15824, "kr_rows": 890, "countries": 21}),
        "kr": _COVER_TRENDS.get("kr", {}),
        "global": _COVER_TRENDS.get("global", {}),
    }


@router.post("/api/generate-cover")
def generate_cover(
    request: Request = None,
    genre: str = Form("pop"),
    valence: float = Form(0.5),
    energy: float = Form(0.5),
    acousticness: float = Form(0.3),
    tempo: float = Form(110.0),
    album_title: str = Form(""),
    artist_name: str = Form(""),
    include_typography: bool = Form(False),
    user_prompt: str = Form(""),
    art_style: str = Form("y2k_chrome"),
    market: str = Form("kr"),
    authorization: str | None = Header(default=None),
):
    bearer = extract_bearer_token(authorization)
    user_info = verify_supabase_user_token(bearer)
    user_id = user_info["user_id"]
    user_is_admin = is_admin_email(user_info.get("email"))
    try:
        wallet = HUB_ECONOMY.verify_can_use(user_id, "album_cover", is_admin=user_is_admin)
    except EconomyError as exc:
        raise exc.to_http() from exc
    cover_lock_key = f"cover:{user_id}"
    if not DEEP_COACH_GUARD.acquire_user_inflight(cover_lock_key):
        raise HTTPException(status_code=429, detail="이전 앨범 커버 생성 요청을 처리 중입니다. 잠시만 기다려 주세요.")

    try:
        ensure_monthly_chart_fresh()
        genre = (genre or "pop").lower()
        if genre not in _COVER_GENRES:
            genre = {"indie": "indie-pop", "jazz": "acoustic"}.get(genre, "pop")
        if art_style not in _ART_STYLES:
            art_style = "y2k_chrome"
        market = "global" if (market or "").lower() == "global" else "kr"
        valence, energy, acousticness = [min(1.0, max(0.0, float(v))) for v in (valence, energy, acousticness)]
        tempo = min(240.0, max(40.0, float(tempo)))

        pal, variants = _build_prompts(
            genre,
            valence,
            energy,
            acousticness,
            tempo,
            user_prompt,
            art_style,
            album_title,
            artist_name,
            include_typography,
            market=market,
        )
        provider, key = _resolve_image_provider()
        director_key = key if provider == "google" else (os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or "").strip()
        art_directed = False
        if provider and director_key:
            directed = _direct_cover_prompts_with_gemini(
                director_key,
                genre=genre,
                valence=valence,
                energy=energy,
                acousticness=acousticness,
                tempo=tempo,
                user_prompt=user_prompt,
                art_style=art_style,
                title=album_title,
                artist=artist_name,
                typography=include_typography,
                market=market,
                pal=pal,
            )
            if directed:
                art_directed = True
                for v in variants:
                    if directed.get(v["id"]):
                        v["prompt"] = directed[v["id"]]

        if provider:
            _check_cover_quota(get_client_ip(request))
        seed = int(valence * 1000) * 7 + int(energy * 1000) * 13 + int(tempo)

        if provider:
            # 비용 최적화: 실제 이미지 생성 API는 대표 컨셉(시안 A) 1장만 호출하고,
            # B/C 변형 에디션은 클라이언트 Canvas(블러 액자 · 차트 듀오톤 클로즈업)에서 생성한다.
            primary = variants[0]
            try:
                image = _generate_real_image(provider, key, primary["prompt"])
            except Exception as e:
                print(f"[generate-cover] {provider} 실패: {e}")
                raise HTTPException(
                    status_code=503,
                    detail="AI 앨범 커버 생성 서버 연결이 일시적으로 지연되고 있습니다. 잠시 후 다시 시도해 주세요. (조개는 차감되지 않았습니다.)",
                )
            covers = [
                {
                    "id": primary["id"],
                    "label": primary["label"],
                    "image": image,
                    "source": provider,
                    "prompt": primary["prompt"],
                }
            ]
            all_mock = False
        else:
            covers = [
                {
                    "id": v["id"],
                    "label": v["label"],
                    "image": _mock_cover_svg(
                        v["id"],
                        pal["colors"],
                        genre,
                        valence,
                        energy,
                        art_style,
                        album_title,
                        artist_name,
                        False,
                        seed,
                    ),
                    "source": "mock",
                    "prompt": v["prompt"],
                }
                for v in variants
            ]
            all_mock = True

        if all_mock:
            shells_spent = 0
            tokens_remaining = wallet.get("tokens")
            economy_payload = None
        else:
            try:
                deduct = HUB_ECONOMY.consume_feature(user_id, "album_cover", is_admin=user_is_admin)
            except EconomyError as exc:
                raise exc.to_http() from exc
            economy_payload = deduct["economy"]
            shells_spent = int(deduct.get("shells_spent") or 0)
            tokens_remaining = economy_payload.get("mission_shells", 0)

        trend_info = _get_genre_trend(genre, market)
        resp_payload = {
            "status": "success",
            "mode": "mock" if all_mock else (provider or "mock"),
            "edition_mode": "mock_3" if all_mock else "single_master_client_editions",
            "ai_metadata_embedded": not all_mock,
            "art_directed": art_directed,
            "typography_mode": "canvas",
            "genre": genre,
            "market": market,
            "art_style": art_style,
            "style_label": _STYLE_LABELS[art_style],
            "palette": pal["colors"],
            "signature_colors": [c for c, _ in trend_info.get("colors", [])],
            "trend_sample_count": trend_info.get("n", 0),
            "total_db_count": _COVER_TRENDS.get("meta", {}).get("total_rows", 15824),
            "covers": covers,
            "shells_spent": shells_spent,
            "tokens_remaining": tokens_remaining,
        }
        if economy_payload is not None:
            resp_payload["economy"] = economy_payload
        return resp_payload
    finally:
        DEEP_COACH_GUARD.release_user_inflight(cover_lock_key)
