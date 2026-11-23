"""
KKIRI AI — 프로덕션 한·영 라임 & 플로우 추론 엔진 (backend/rhyme_engine.py)
- 한국어 음운 변동 G2P + 영어 CMU ARPAbet (미설치 시 규칙 기반 폴백)
- Stem-First Rhyme Rule (불용어·조사·~했어/~됐어 어미 반복 하드 패널티)
- 32차원 자가 학습 음운 임베딩 + CatBoost 타이트함 모델 + 익명 운율 추천 사전
"""
from __future__ import annotations

import json
import math
import os
import re
import threading
from collections import Counter
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from catboost import CatBoostRegressor

try:
    import cmudict as _cmudict_pkg
except ImportError:
    _cmudict_pkg = None

_HERE = os.path.dirname(os.path.abspath(__file__))
_MODELS_DIR = os.path.join(_HERE, "rhyme_models")

# ---------------------------------------------------------------------------
# 1. 한글 자모 & 한국어 음운 변동 상수
# ---------------------------------------------------------------------------
CHO = list("ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ")
JUNG = list("ㅏㅐㅑㅒㅓㅔㅕㅖㅗㅘㅙㅚㅛㅜㅝㅞㅟㅠㅡㅢㅣ")
JONG = [""] + list("ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ")

CHO_IDX = {c: i for i, c in enumerate(CHO)}
JUNG_IDX = {c: i for i, c in enumerate(JUNG)}
JONG_IDX = {c: i for i, c in enumerate(JONG)}

DOUBLE_JONG_SPLIT: dict[str, tuple[str, str]] = {
    "ㄳ": ("ㄱ", "ㅆ"), "ㄵ": ("ㄴ", "ㅈ"), "ㄶ": ("ㄴ", "ㅎ"),
    "ㄺ": ("ㄹ", "ㄱ"), "ㄻ": ("ㄹ", "ㅁ"), "ㄼ": ("ㄹ", "ㅂ"),
    "ㄽ": ("ㄹ", "ㅆ"), "ㄾ": ("ㄹ", "ㅌ"), "ㄿ": ("ㄹ", "ㅍ"),
    "ㅀ": ("ㄹ", "ㅎ"), "ㅄ": ("ㅂ", "ㅆ"),
}

CODA_NEUTRALIZE: dict[str, str] = {
    "": "",
    "ㄱ": "ㄱ", "ㄲ": "ㄱ", "ㅋ": "ㄱ", "ㄳ": "ㄱ", "ㄺ": "ㄱ",
    "ㄴ": "ㄴ", "ㄵ": "ㄴ", "ㄶ": "ㄴ",
    "ㄷ": "ㄷ", "ㅌ": "ㄷ", "ㅅ": "ㄷ", "ㅆ": "ㄷ", "ㅈ": "ㄷ", "ㅊ": "ㄷ", "ㅎ": "ㄷ",
    "ㄹ": "ㄹ", "ㄼ": "ㄹ", "ㄽ": "ㄹ", "ㄾ": "ㄹ", "ㅀ": "ㄹ",
    "ㅁ": "ㅁ", "ㄻ": "ㅁ",
    "ㅂ": "ㅂ", "ㅍ": "ㅂ", "ㅄ": "ㅂ", "ㄿ": "ㅂ",
    "ㅇ": "ㅇ",
}

TENSIFY_MAP: dict[str, str] = {"ㄱ": "ㄲ", "ㄷ": "ㄸ", "ㅂ": "ㅃ", "ㅅ": "ㅆ", "ㅈ": "ㅉ"}
ASPIRATE_MAP: dict[str, str] = {"ㄱ": "ㅋ", "ㄷ": "ㅌ", "ㅂ": "ㅍ", "ㅈ": "ㅊ"}
PALATAL_JUNG = {"ㅣ", "ㅑ", "ㅕ", "ㅛ", "ㅠ", "ㅖ", "ㅒ"}

KR_VOWEL_CLASS: dict[str, str] = {
    "ㅏ": "A", "ㅑ": "A", "ㅘ": "A",
    "ㅐ": "AE", "ㅔ": "AE", "ㅒ": "AE", "ㅖ": "AE", "ㅙ": "AE", "ㅞ": "AE", "ㅚ": "AE",
    "ㅓ": "EO", "ㅕ": "EO", "ㅝ": "EO",
    "ㅗ": "O", "ㅛ": "O",
    "ㅜ": "U", "ㅠ": "U",
    "ㅡ": "EU",
    "ㅣ": "I", "ㅢ": "I", "ㅟ": "I",
}

VOWEL_DISPLAY_KR: dict[str, str] = {
    "A": "ㅏ", "AE": "ㅐ/ㅔ", "EO": "ㅓ", "O": "ㅗ", "U": "ㅜ", "EU": "ㅡ", "I": "ㅣ",
    "AY": "아이", "EY": "에이", "AW": "아우", "OW": "오우", "OY": "오이",
}

KR_CODA_CLASS: dict[str, str] = {
    "": "OPEN",
    "ㄱ": "K", "ㄲ": "K", "ㅋ": "K",
    "ㄴ": "N",
    "ㄷ": "T", "ㅌ": "T", "ㅅ": "T", "ㅆ": "T", "ㅈ": "T", "ㅊ": "T",
    "ㄹ": "L",
    "ㅁ": "M",
    "ㅂ": "P", "ㅍ": "P",
    "ㅇ": "NG",
}

EN_VOWEL_MAP: dict[str, tuple[str, ...]] = {
    "AA": ("A",), "AE": ("AE",), "AH": ("EO",), "AO": ("O",),
    "AW": ("AW",), "AY": ("AY",), "EH": ("AE",), "ER": ("EO",),
    "EY": ("EY",), "IH": ("I",), "IY": ("I",), "OW": ("OW",),
    "OY": ("OY",), "UH": ("U",), "UW": ("U",),
}

EN_DIPHTHONG_SPLIT: dict[str, tuple[str, str]] = {
    "AW": ("A", "U"),
    "AY": ("A", "I"),
    "EY": ("AE", "I"),
    "OW": ("O", "U"),
    "OY": ("O", "I"),
}

EN_CONS_CODA: dict[str, str] = {
    "P": "P", "B": "P", "F": "P", "V": "P",
    "T": "T", "D": "T", "TH": "T", "DH": "T", "S": "T", "Z": "T",
    "SH": "T", "ZH": "T", "CH": "T", "JH": "T",
    "K": "K", "G": "K",
    "M": "M", "N": "N", "NG": "NG", "L": "L", "R": "L",
    "HH": "OPEN", "W": "OPEN", "Y": "OPEN",
}

LOANWORD_EPENTHETIC_MAP: dict[str, str] = {
    "ㅂ": "P", "ㅍ": "P",
    "ㅌ": "T", "ㄷ": "T", "ㅅ": "T", "ㅆ": "T", "ㅈ": "T", "ㅊ": "T",
    "ㅋ": "K", "ㄱ": "K", "ㄲ": "K",
    "ㄹ": "L",
}

VOWEL_SIM: dict[tuple[str, str], float] = {
    ("A", "EO"): 0.45,
    ("O", "U"): 0.60,
    ("O", "EO"): 0.45,
    ("I", "AE"): 0.50,
    ("EU", "U"): 0.50,
    ("EU", "EO"): 0.40,
    ("EY", "AE"): 0.62,
    ("OW", "O"): 0.65,
    ("OW", "U"): 0.50,
    ("AW", "A"): 0.55,
    ("AY", "A"): 0.50,
    ("OY", "O"): 0.55,
}

# ---------------------------------------------------------------------------
# 2. 불용어 · 조사 · 어미 하드 패널티 사전 (Stem-First Rhyme Rule)
# ---------------------------------------------------------------------------
KR_CLICHE_ENDINGS: tuple[str, ...] = tuple(
    sorted(
        {
            "해졌었어", "해버렸어", "해버렸어요", "해졌어요", "해졌어", "해줬어요", "해줬어",
            "해봤어요", "해봤어", "하겠어요", "하겠어", "되겠어요", "되겠어",
            "하겠습니다", "되었습니다", "되겠습니다", "해졌습니다",
            "했습니다", "됐습니다", "었습니다", "았습니다", "였습니다", "있습니다", "없습니다", "하십니다",
            "했었어", "됐었어", "었었어", "았었어", "였었어", "웠었어", "겼었어", "렸었어", "셨었어", "졌었어", "쳤었어", "혔었어", "있었어", "없었어", "해왔어", "갔었어", "봤었어", "왔었어",
            "했어요", "됐어요", "었어요", "았어요", "였어요", "졌어요", "렸어요", "줬어요", "봤어요", "갔어요", "왔어요",
            "했잖아", "됐잖아", "했잖아요", "됐잖아요", "했거든", "됐거든", "었거든", "았거든", "였거든",
            "했거든요", "됐거든요", "었거든요", "았거든요", "였거든요", "하거든요", "되거든요",
            "있거든요", "없거든요", "더거든요", "다거든요", "맞거든요", "아니거든", "맞거든",
            "더라고요", "더라구요", "던데요", "던가요",
            "했다고", "됐다고", "했는지", "됐는지", "했지만", "됐지만",
            "할거야", "될거야", "한거야", "된거야", "을거야", "ㄹ거야", "할거예요", "될거예요", "한거예요", "된거예요", "을거예요",
            "할게요", "될게요", "할래요", "될래요", "할까요", "될까요",
            "하잖아", "되잖아", "하잖아요", "되잖아요", "하는데", "되는데", "하는데요", "되는데요",
            "했는데", "됐는데", "었는데", "았는데", "였는데", "했는데요", "됐는데요", "었는데요", "았는데요",
            "은데요", "인데요", "겠어요", "겠네요", "겠어요", "겠는데",
            "하니까", "되니까", "하니까요", "되니까요", "했으니까", "됐으니까", "었으니까", "았으니까",
            "하면서", "되면서", "하려고", "되려고",
            "했어", "됐어", "졌어", "렸어", "줬어", "봤어", "갔어", "왔어", "겼어", "웠어", "셨어", "쳤어", "켰어", "폈어", "혔어", "녔어", "뎠어",
            "었어", "았어", "였어", "했다", "됐다", "었다", "았다", "였다", "한다", "된다", "였지", "했지", "됐지", "있지", "없지",
            "했다면", "됐다면", "겠다", "겠어", "겠지", "겠죠",
            "해라", "돼라", "해요", "돼요", "하네", "되네", "하지", "되지", "하게", "되게",
            "해서", "돼서", "여서", "거야", "거예요", "건데", "걸까", "잖아", "잖아요", "는데", "는데요",
            "은데", "인데", "니까", "니까요", "으니", "으니까요", "다고", "라고", "지만", "구나", "군요",
            "네요", "어요", "아요", "여요", "예요", "이에요", "세요", "시오",
            "습니다", "입니다", "합니다", "됩니다", "봅니다", "갑니다", "옵니다", "줍니다", "랍니다", "겁니다",
            "ㅂ니다", "는다", "ㄴ다",
            "거든", "거든요", "더거든", "다거든", "하거든", "되거든",
            "라서", "이라", "기엔", "기에", "길래", "도록", "면서", "으면", "어도", "아도",
            "해도", "돼도", "지요",
        },
        key=len,
        reverse=True,
    )
)

KR_STANDALONE_LIGHT_TAIL: set[str] = {
    "했어", "됐어", "했지", "됐지", "했네", "됐네", "한다", "된다", "했음", "됐음",
    "해", "돼", "거야", "거예요", "건데", "잖아", "잖아요", "있어", "없어", "같아", "같애",
    "있어요", "없어요", "같아요", "했어요", "됐어요", "합니다", "됩니다", "입니다", "습니다", "했습니다", "됐습니다",
    "거든", "거든요", "더거든", "다거든", "그렇거든", "그렇잖아", "그랬어", "그랬지",
    "할거야", "될거야", "한거야", "된거야", "할거예요", "될거예요", "할게", "될게", "할게요", "될게요",
    "할래", "될래", "할래요", "될래요", "할까요", "될까요",
    "하잖아", "되잖아", "했잖아", "됐잖아", "하는데", "되는데", "하니까", "되니까",
    "하면서", "되면서", "하려고", "되려고", "했었어", "됐었어", "있었어", "없었어",
    "해졌어", "해봤어", "해줬어", "봤어", "갔어", "왔어", "줬어",
}

KR_PARTICLES: tuple[str, ...] = tuple(
    sorted(
        {
            "으로부터", "로부터", "에서는", "에게는", "한테는", "에서도", "에게도",
            "으로는", "으로만", "으로도", "에서", "에게", "한테", "처럼", "만큼",
            "마다", "까지", "부터", "조차", "마저", "이랑", "이나", "으로",
            "은", "는", "이", "가", "을", "를", "에", "의", "도", "만",
            "로", "와", "과", "랑", "나", "쯤", "께",
        },
        key=len,
        reverse=True,
    )
)

KR_SHORT_ENDINGS: set[str] = {
    "어", "아", "여", "해", "돼", "서", "고", "지", "네", "요", "다", "면", "며", "죠",
}

KR_NOUN_EXCEPTIONS_2SYL: set[str] = {
    "백지", "편지", "반지", "먼지", "단지", "휴지", "의지", "복지", "바다", "사자", "노래", "모래", "고개", "가게",
}

EN_STOPWORDS: set[str] = {
    "the", "a", "an", "to", "in", "on", "at", "of", "for", "with", "from", "by",
    "me", "you", "i", "my", "your", "it", "its", "is", "am", "are", "was", "were",
    "be", "been", "this", "that", "and", "or", "but", "so", "if", "yeah", "uh",
    "ayy", "oh", "yo", "hey", "na", "la",
    "it's", "that's", "there's", "he's", "she's", "what's", "who's", "i'm", "you're",
    "we're", "they're", "i've", "you've", "we've", "i'll", "you'll", "don't", "can't", "won't", "didn't",
}

FEATURE_COLS = [
    "mean_syllables",
    "syllable_count_cv",
    "end_stem_rhyme_density",
    "rhyme_line_coverage",
    "multi_syllable_stem_rate",
    "internal_rhyme_density",
    "cliche_ending_echo_rate",
    "self_rhyme_echo_rate",
    "stopword_ending_rate",
    "cross_lingual_rhyme_rate",
    "vowel_entropy",
    "coda_lock_rate",
    "emb_end_cosine_mean",
    "emb_end_cosine_max",
    "emb_slant_pair_rate",
    "emb_internal_cosine_mean",
]

# 다크-네온 에메랄드 / 코랄 핑크 스튜디오 팔레트
RHYME_PALETTE = [
    "#1ed760",  # emerald green
    "#f472b6",  # coral pink
    "#38bdf8",  # sky cyan
    "#c084fc",  # studio violet
    "#fbbf24",  # warm amber
]

TOKEN_RE = re.compile(r"[가-힣]+|[A-Za-z][A-Za-z']*")

# ---------------------------------------------------------------------------
# 3. Lazy 리소스 로더 (CMUdict + 4종 경량 모델)
# ---------------------------------------------------------------------------
_CMU_CACHE: dict[str, list[list[str]]] | None = None
_BUNDLE_LOCK = threading.Lock()
_BUNDLE_CACHE: dict[str, Any] | None = None


def _get_cmudict() -> dict[str, list[list[str]]]:
    global _CMU_CACHE
    if _CMU_CACHE is None:
        _CMU_CACHE = _cmudict_pkg.dict() if _cmudict_pkg is not None else {}
    return _CMU_CACHE


def _load_model_bundle() -> dict[str, Any]:
    global _BUNDLE_CACHE
    if _BUNDLE_CACHE is not None:
        return _BUNDLE_CACHE
    with _BUNDLE_LOCK:
        if _BUNDLE_CACHE is not None:
            return _BUNDLE_CACHE
        emb_path = os.path.join(_MODELS_DIR, "phoneme_embeddings_32d.json")
        cbm_path = os.path.join(_MODELS_DIR, "rhyme_tightness_catboost.cbm")
        prof_path = os.path.join(_MODELS_DIR, "rapper_style_profiles.json")
        lex_path = os.path.join(_MODELS_DIR, "rhyme_lexicon_anonymized.json")

        with open(emb_path, "r", encoding="utf-8") as f:
            emb_meta = json.load(f)
        emb_map = {k: np.array(v, dtype=np.float32) for k, v in emb_meta["embeddings"].items()}

        model = CatBoostRegressor()
        model.load_model(cbm_path)

        with open(prof_path, "r", encoding="utf-8") as f:
            profiles_data = json.load(f)

        with open(lex_path, "r", encoding="utf-8") as f:
            lexicon_data = json.load(f)

        _BUNDLE_CACHE = {
            "emb_map": emb_map,
            "emb_vocab": emb_meta.get("vocab", list(emb_map.keys())),
            "model": model,
            "profiles": profiles_data,
            "lexicon": lexicon_data,
        }
    return _BUNDLE_CACHE


# ---------------------------------------------------------------------------
# 4. 한·영 음운 G2P & Stem-First 정렬
# ---------------------------------------------------------------------------
@dataclass
class SyllableUnit:
    surface: str
    pron: str
    vowel_cls: str
    coda_cls: str
    lang: str
    is_tail_grammar: bool
    word_idx: int
    norm_word: str
    raw_cho: str = ""
    raw_jung: str = ""
    raw_orig_jong: str = ""
    carried_stem_coda: str = ""
    line_idx: int = 0
    char_start: int = 0
    char_end: int = 0
    is_epenthetic_loan: bool = False
    is_unstressed: bool = False


def is_hangul_syllable(ch: str) -> bool:
    return 0xAC00 <= ord(ch) <= 0xD7A3


def decompose_hangul(ch: str) -> tuple[str, str, str]:
    idx = ord(ch) - 0xAC00
    return CHO[idx // 588], JUNG[(idx // 28) % 21], JONG[idx % 28]


def compose_hangul(cho: str, jung: str, jong: str = "") -> str:
    return chr(0xAC00 + CHO_IDX[cho] * 588 + JUNG_IDX[jung] * 28 + JONG_IDX[jong])


def tag_kr_word_tails(word: str) -> tuple[list[bool], str]:
    n = len(word)
    tail_flags = [False] * n
    if n == 0:
        return tail_flags, ""
    if word in KR_STANDALONE_LIGHT_TAIL:
        return [True] * n, ""

    matched_end_len = 0
    for suf in KR_CLICHE_ENDINGS:
        k = len(suf)
        if n > k and word.endswith(suf):
            matched_end_len = k
            break

    if matched_end_len == 0:
        for part in KR_PARTICLES:
            k = len(part)
            if n > k and word.endswith(part):
                matched_end_len = k
                break

    if matched_end_len == 0 and n >= 2 and word[-1] in KR_SHORT_ENDINGS and word not in KR_NOUN_EXCEPTIONS_2SYL:
        matched_end_len = 1

    for i in range(n - matched_end_len, n):
        tail_flags[i] = True

    stem = word[: n - matched_end_len] if matched_end_len < n else ""
    return tail_flags, stem


def korean_word_to_syllables(
    word: str,
    word_idx: int,
    line_idx: int = 0,
    char_offset: int = 0,
) -> list[SyllableUnit]:
    hangul_chars = [c for c in word if is_hangul_syllable(c)]
    if not hangul_chars:
        return []
    clean_word = "".join(hangul_chars)
    tail_flags, stem = tag_kr_word_tails(clean_word)
    norm_word = stem if stem else clean_word

    jamos: list[list[str]] = [list(decompose_hangul(c)) for c in hangul_chars]
    orig_jongs = [j[2] for j in jamos]
    carried_from_stem: list[str] = [""] * len(jamos)

    for i in range(len(jamos) - 1):
        _, _, jong_i = jamos[i]
        cho_n, jung_n, _ = jamos[i + 1]
        if cho_n == "ㅇ" and jung_n in PALATAL_JUNG and jong_i in {"ㄷ", "ㅌ"}:
            jamos[i + 1][0] = "ㅈ" if jong_i == "ㄷ" else "ㅊ"
            jamos[i][2] = ""
            if not tail_flags[i]:
                carried_from_stem[i + 1] = KR_CODA_CLASS.get(jong_i, "")

    for i in range(len(jamos) - 1):
        _, _, jong_i = jamos[i]
        cho_n, _, _ = jamos[i + 1]
        if jong_i == "ㅎ" and cho_n == "ㅇ":
            jamos[i][2] = ""
        elif jong_i in {"ㄶ", "ㅀ"} and cho_n == "ㅇ":
            jamos[i][2] = DOUBLE_JONG_SPLIT[jong_i][0]
        elif jong_i in ASPIRATE_MAP and cho_n == "ㅎ":
            jamos[i + 1][0] = ASPIRATE_MAP[jong_i]
            jamos[i][2] = ""
            if not tail_flags[i]:
                carried_from_stem[i + 1] = KR_CODA_CLASS.get(jong_i, "")
        elif jong_i in {"ㅎ", "ㄶ", "ㅀ"} and cho_n in ASPIRATE_MAP:
            jamos[i + 1][0] = ASPIRATE_MAP[cho_n]
            jamos[i][2] = "" if jong_i == "ㅎ" else ("ㄴ" if jong_i == "ㄶ" else "ㄹ")

    for i in range(len(jamos) - 1):
        _, _, jong_i = jamos[i]
        cho_n, _, _ = jamos[i + 1]
        if jong_i and cho_n == "ㅇ":
            if jong_i in DOUBLE_JONG_SPLIT:
                keep_j, move_j = DOUBLE_JONG_SPLIT[jong_i]
                jamos[i][2] = keep_j
                jamos[i + 1][0] = move_j if move_j != "ㅎ" else "ㅇ"
                if not tail_flags[i]:
                    carried_from_stem[i + 1] = KR_CODA_CLASS.get(move_j, "")
            elif jong_i != "ㅇ":
                jamos[i + 1][0] = jong_i
                jamos[i][2] = ""
                if not tail_flags[i]:
                    carried_from_stem[i + 1] = KR_CODA_CLASS.get(jong_i, "")

    for i in range(len(jamos)):
        jamos[i][2] = CODA_NEUTRALIZE.get(jamos[i][2], "")

    for i in range(len(jamos) - 1):
        _, _, jong_i = jamos[i]
        cho_n, _, _ = jamos[i + 1]
        if (jong_i == "ㄴ" and cho_n == "ㄹ") or (jong_i == "ㄹ" and cho_n == "ㄴ"):
            jamos[i][2] = "ㄹ"
            jamos[i + 1][0] = "ㄹ"
        elif jong_i in {"ㄱ", "ㄷ", "ㅂ"} and cho_n in {"ㄴ", "ㅁ"}:
            jamos[i][2] = {"ㄱ": "ㅇ", "ㄷ": "ㄴ", "ㅂ": "ㅁ"}[jong_i]
        elif jong_i in {"ㅁ", "ㅇ"} and cho_n == "ㄹ":
            jamos[i + 1][0] = "ㄴ"
        elif jong_i in {"ㄱ", "ㅂ"} and cho_n == "ㄹ":
            jamos[i][2] = {"ㄱ": "ㅇ", "ㅂ": "ㅁ"}[jong_i]
            jamos[i + 1][0] = "ㄴ"
        elif jong_i in {"ㄱ", "ㄷ", "ㅂ"} and cho_n in TENSIFY_MAP:
            jamos[i + 1][0] = TENSIFY_MAP[cho_n]

    units: list[SyllableUnit] = []
    for i, (cho, jung, jong) in enumerate(jamos):
        v_cls = KR_VOWEL_CLASS.get(jung, "EO")
        c_cls = KR_CODA_CLASS.get(jong, "OPEN")
        pron_ch = compose_hangul(cho, jung, jong)
        is_epen = i > 0 and jung == "ㅡ" and jong == "" and cho in LOANWORD_EPENTHETIC_MAP
        units.append(
            SyllableUnit(
                surface=clean_word[i],
                pron=pron_ch,
                vowel_cls=v_cls,
                coda_cls=c_cls,
                lang="KR",
                is_tail_grammar=tail_flags[i],
                word_idx=word_idx,
                norm_word=norm_word,
                raw_cho=cho,
                raw_jung=jung,
                raw_orig_jong=orig_jongs[i],
                carried_stem_coda=carried_from_stem[i],
                line_idx=line_idx,
                char_start=char_offset + i,
                char_end=char_offset + i + 1,
                is_epenthetic_loan=is_epen,
            )
        )
    return units


def _rule_based_en_arpabet(word: str) -> list[str]:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return ["AH0"]
    phones: list[str] = []
    i = 0
    while i < len(w):
        dig = w[i : i + 2]
        if dig in {"ee", "ea", "ie"}:
            phones.append("IY1"); i += 2; continue
        if dig == "oo":
            phones.append("UW1"); i += 2; continue
        if dig in {"ai", "ay", "ey"}:
            phones.append("EY1"); i += 2; continue
        if dig in {"au", "aw"}:
            phones.append("AO1"); i += 2; continue
        if dig in {"ou", "ow"}:
            phones.append("OW1"); i += 2; continue
        if dig in {"oi", "oy"}:
            phones.append("OY1"); i += 2; continue
        if dig == "ch":
            phones.append("CH"); i += 2; continue
        if dig == "sh":
            phones.append("SH"); i += 2; continue
        if dig == "th":
            phones.append("TH"); i += 2; continue
        if dig == "ng":
            phones.append("NG"); i += 2; continue
        ch = w[i]
        if ch == "a":
            phones.append("AY1" if (i + 2 < len(w) and w[-1] == "e") else "AE1")
        elif ch == "e":
            if not (i == len(w) - 1 and len(phones) >= 2):
                phones.append("EH1")
        elif ch == "i":
            phones.append("AY1" if (i + 2 < len(w) and w[-1] == "e") else "IH1")
        elif ch == "o":
            phones.append("OW1" if (i + 2 < len(w) and w[-1] == "e") else "AA1")
        elif ch == "u":
            phones.append("AH1")
        elif ch == "y" and i > 0:
            phones.append("IY1")
        else:
            c_map = {
                "b": "B", "c": "K", "d": "D", "f": "F", "g": "G", "h": "HH",
                "j": "JH", "k": "K", "l": "L", "m": "M", "n": "N", "p": "P",
                "q": "K", "r": "R", "s": "S", "t": "T", "v": "V", "w": "W",
                "x": "K", "y": "Y", "z": "Z",
            }
            if ch in c_map:
                phones.append(c_map[ch])
        i += 1
    if not any(p[-1].isdigit() for p in phones):
        phones.append("AH0")
    return phones


def english_word_to_syllables(
    word: str,
    word_idx: int,
    line_idx: int = 0,
    char_start: int = 0,
    char_end: int = 0,
) -> list[SyllableUnit]:
    clean = re.sub(r"[^a-zA-Z']", "", word).lower()
    if not clean:
        return []
    is_stop = clean in EN_STOPWORDS
    cmu = _get_cmudict()
    variants = None
    if len(clean) >= 5 and clean.endswith("in'"):
        ng_variants = cmu.get(clean[:-1] + "g")
        if ng_variants:
            base_phones = list(ng_variants[0])
            if base_phones and base_phones[-1] == "NG":
                base_phones[-1] = "N"
            variants = [base_phones]
    if not variants:
        variants = cmu.get(clean.replace("'", ""))
    if not variants and len(clean) >= 6 and clean.endswith("in"):
        ng_variants = cmu.get(clean + "g")
        if ng_variants:
            base_phones = list(ng_variants[0])
            if base_phones and base_phones[-1] == "NG":
                base_phones[-1] = "N"
            variants = [base_phones]
    phones = variants[0] if variants else _rule_based_en_arpabet(clean)

    raw_syllables: list[tuple[str, str, bool]] = []
    curr_v: str | None = None
    curr_coda: list[str] = []

    def _flush(v_code: str, coda_list: list[str]) -> None:
        base = re.sub(r"\d", "", v_code)
        unstressed = v_code.endswith("0")
        seq = EN_VOWEL_MAP.get(base, ("EO",))
        coda_cls = EN_CONS_CODA.get(coda_list[-1], "OPEN") if coda_list else "OPEN"
        raw_syllables.append((seq[0], coda_cls, unstressed))

    for p in phones:
        base = re.sub(r"\d", "", p)
        if base in EN_VOWEL_MAP:
            if curr_v is not None:
                _flush(curr_v, curr_coda[:-1] if len(curr_coda) >= 2 else [])
                curr_coda = []
            curr_v = p
        else:
            if curr_v is not None:
                curr_coda.append(base)
    if curr_v is not None:
        _flush(curr_v, curr_coda)
    if not raw_syllables:
        raw_syllables = [("EO", "OPEN", False)]

    return [
        SyllableUnit(
            surface=word,
            pron=f"{v_cls}:{c_cls}",
            vowel_cls=v_cls,
            coda_cls=c_cls,
            lang="EN",
            is_tail_grammar=is_stop,
            word_idx=word_idx,
            norm_word=clean,
            line_idx=line_idx,
            char_start=char_start,
            char_end=char_end,
            is_unstressed=unstressed,
        )
        for v_cls, c_cls, unstressed in raw_syllables
    ]


def text_to_syllables(text: str, line_idx: int = 0) -> list[SyllableUnit]:
    units: list[SyllableUnit] = []
    word_idx = 0
    for m in TOKEN_RE.finditer(text):
        tok = m.group(0)
        start, end = m.span()
        if any(is_hangul_syllable(ch) for ch in tok):
            syls = korean_word_to_syllables(tok, word_idx, line_idx=line_idx, char_offset=start)
        else:
            syls = english_word_to_syllables(tok, word_idx, line_idx=line_idx, char_start=start, char_end=end)
        if syls:
            units.extend(syls)
            word_idx += 1
    return units


def vowel_similarity(v1: str, v2: str) -> float:
    if v1 == v2:
        return 1.0
    return VOWEL_SIM.get((v1, v2), VOWEL_SIM.get((v2, v1), 0.0))


def _effective_syllable_seq(syls: list[SyllableUnit], cross_lingual: bool) -> list[SyllableUnit]:
    if not cross_lingual:
        return syls
    out: list[SyllableUnit] = []
    for s in syls:
        if s.lang == "KR" and s.is_epenthetic_loan and out and out[-1].lang == "KR":
            prev = out[-1]
            coda_mapped = LOANWORD_EPENTHETIC_MAP.get(s.raw_cho, prev.coda_cls)
            out[-1] = SyllableUnit(
                surface=prev.surface + s.surface,
                pron=prev.pron + s.pron,
                vowel_cls=prev.vowel_cls,
                coda_cls=coda_mapped if prev.coda_cls == "OPEN" else prev.coda_cls,
                lang=prev.lang,
                is_tail_grammar=prev.is_tail_grammar,
                word_idx=prev.word_idx,
                norm_word=prev.norm_word,
                raw_cho=prev.raw_cho,
                raw_jung=prev.raw_jung,
                raw_orig_jong=prev.raw_orig_jong,
                carried_stem_coda=prev.carried_stem_coda,
                line_idx=prev.line_idx,
                char_start=prev.char_start,
                char_end=s.char_end,
                is_unstressed=prev.is_unstressed,
            )
        elif s.lang == "EN" and s.vowel_cls in EN_DIPHTHONG_SPLIT:
            v1, v2 = EN_DIPHTHONG_SPLIT[s.vowel_cls]
            out.append(
                SyllableUnit(
                    surface=s.surface,
                    pron=f"{v1}:OPEN",
                    vowel_cls=v1,
                    coda_cls="OPEN",
                    lang="EN",
                    is_tail_grammar=s.is_tail_grammar,
                    word_idx=s.word_idx,
                    norm_word=s.norm_word,
                    line_idx=s.line_idx,
                    char_start=s.char_start,
                    char_end=s.char_end,
                    is_unstressed=s.is_unstressed,
                )
            )
            out.append(
                SyllableUnit(
                    surface=s.surface,
                    pron=f"{v2}:{s.coda_cls}",
                    vowel_cls=v2,
                    coda_cls=s.coda_cls,
                    lang="EN",
                    is_tail_grammar=s.is_tail_grammar,
                    word_idx=s.word_idx,
                    norm_word=s.norm_word,
                    line_idx=s.line_idx,
                    char_start=s.char_start,
                    char_end=s.char_end,
                    is_unstressed=s.is_unstressed,
                )
            )
        else:
            out.append(s)
    return out


def score_rhyme_pair(line_a: str, line_b: str) -> dict[str, Any]:
    syl_a = text_to_syllables(line_a)
    syl_b = text_to_syllables(line_b)
    if not syl_a or not syl_b:
        return {
            "rhyme_score": 0.0, "matched_stem_syllables": 0, "matched_tail_syllables": 0,
            "is_cliche_tail_echo": False, "is_self_rhyme": False, "is_cross_lingual": False, "reason": "empty",
        }

    tail_word_a = next((s.norm_word for s in reversed(syl_a) if not s.is_tail_grammar and s.norm_word), "")
    tail_word_b = next((s.norm_word for s in reversed(syl_b) if not s.is_tail_grammar and s.norm_word), "")
    last_word_a = syl_a[-1].norm_word
    last_word_b = syl_b[-1].norm_word
    neg_repeat = bool(
        tail_word_a and tail_word_b and (
            tail_word_b in {"못" + tail_word_a, "안" + tail_word_a}
            or tail_word_a in {"못" + tail_word_b, "안" + tail_word_b}
        )
    )
    if (tail_word_a and tail_word_a == tail_word_b) or neg_repeat or (last_word_a and last_word_a == last_word_b and not syl_a[-1].is_tail_grammar):
        return {
            "rhyme_score": 0.0, "matched_stem_syllables": 0, "matched_tail_syllables": 0,
            "is_cliche_tail_echo": False, "is_self_rhyme": True, "is_cross_lingual": False, "reason": "self_rhyme",
        }

    langs_a = {s.lang for s in syl_a[-5:]}
    langs_b = {s.lang for s in syl_b[-5:]}
    is_cross = (langs_a != langs_b) or (len(langs_a | langs_b) > 1 and syl_a[-1].lang != syl_b[-1].lang)

    eff_a = _effective_syllable_seq(syl_a, cross_lingual=is_cross)
    eff_b = _effective_syllable_seq(syl_b, cross_lingual=is_cross)
    win_a, win_b = eff_a[-6:], eff_b[-6:]

    def _eval_right_anchored(seq_a: list[SyllableUnit], seq_b: list[SyllableUnit], allow_bridge: bool) -> dict[str, Any]:
        k_max = min(len(seq_a), len(seq_b))
        matched_stem = 0
        matched_one_tail = 0
        matched_both_tail = 0
        stem_weight = 0.0
        one_tail_weight = 0.0
        both_tail_weight = 0.0
        coda_matches = 0
        carried_hits = 0
        gap_budget = 1 if allow_bridge else 0
        consec_miss = 0
        gap_before_stem = False
        used_gap = False
        post_gap_matches = 0
        post_gap_pure_stem_coda = False
        weak_schwa_only = True

        for offset in range(1, k_max + 1):
            sa, sb = seq_a[-offset], seq_b[-offset]
            v_sim = vowel_similarity(sa.vowel_cls, sb.vowel_cls)
            reduced_a = sa.lang == "EN" and (sa.is_unstressed or sa.is_tail_grammar)
            reduced_b = sb.lang == "EN" and (sb.is_unstressed or sb.is_tail_grammar)
            if v_sim < 0.70 and reduced_a and reduced_b and sa.coda_cls == sb.coda_cls:
                if sa.vowel_cls in {"EO", "I", "EU"} and sb.vowel_cls in {"EO", "I", "EU"}:
                    v_sim = 0.85
            carried_same = bool(sa.carried_stem_coda and sa.carried_stem_coda == sb.carried_stem_coda)

            if v_sim < 0.70:
                if offset == 1:
                    break
                if matched_stem == 0 and (
                    matched_both_tail >= 2
                    or (matched_both_tail >= 1 and (sa.is_tail_grammar or sb.is_tail_grammar))
                ):
                    break
                if gap_budget > 0 and consec_miss == 0:
                    if matched_stem == 0:
                        gap_before_stem = True
                    used_gap = True
                    gap_budget -= 1
                    consec_miss += 1
                    continue
                break

            consec_miss = 0
            both_tail = sa.is_tail_grammar and sb.is_tail_grammar
            one_tail = sa.is_tail_grammar != sb.is_tail_grammar
            coda_same = sa.coda_cls != "OPEN" and sa.coda_cls == sb.coda_cls
            pos_decay = 1.0 if offset <= 4 else 0.75
            bonus = (0.20 if coda_same else 0.0) + (0.18 if carried_same else 0.0)
            if v_sim >= 0.90:
                weak_schwa_only = False

            if used_gap:
                if (matched_stem + matched_one_tail) == 1 and post_gap_matches == 0 and one_tail:
                    break
                post_gap_matches += 1
                if not both_tail and not one_tail and coda_same:
                    post_gap_pure_stem_coda = True

            if both_tail:
                matched_both_tail += 1
                both_tail_weight += (0.35 + (0.25 if carried_same else 0.0)) * pos_decay
                if carried_same:
                    carried_hits += 1
            elif one_tail:
                matched_one_tail += 1
                one_tail_weight += (0.85 * v_sim + (0.18 if coda_same else 0.0) + (0.18 if carried_same else 0.0)) * pos_decay
                if coda_same:
                    coda_matches += 1
                if carried_same:
                    carried_hits += 1
            else:
                matched_stem += 1
                stem_weight += (v_sim + bonus) * pos_decay
                if coda_same:
                    coda_matches += 1

        if gap_before_stem and (matched_stem + carried_hits) < 2 and (matched_stem + matched_one_tail) < 2:
            matched_stem = 0
        elif used_gap and not gap_before_stem and post_gap_matches == 1 and not post_gap_pure_stem_coda and matched_stem == 2 and matched_one_tail == 0:
            if len(seq_a) >= 3 and len(seq_b) >= 3:
                matched_stem = 1

        eff_stem = matched_stem + (matched_one_tail if matched_stem >= 1 else 0)
        if eff_stem == 1 and weak_schwa_only and coda_matches == 0:
            eff_stem = 0
            matched_stem = 0
        if eff_stem == 1 and seq_a and seq_b and seq_a[-1].lang == "EN" and seq_b[-1].lang == "EN":
            if seq_a[-1].is_unstressed or seq_b[-1].is_unstressed:
                eff_stem = 0
                matched_stem = 0

        eff_stem_weight = stem_weight + (one_tail_weight if matched_stem >= 1 else 0.0)
        total_tail = matched_both_tail + (matched_one_tail if matched_stem == 0 else 0)

        if eff_stem == 0:
            both_two_tail = (
                len(seq_a) >= 2 and len(seq_b) >= 2
                and seq_a[-1].is_tail_grammar and seq_a[-2].is_tail_grammar
                and seq_b[-1].is_tail_grammar and seq_b[-2].is_tail_grammar
            )
            is_cliche = total_tail >= 2 or (total_tail >= 1 and both_two_tail)
            cand_score = 0.0
        else:
            is_cliche = False
            if eff_stem >= 2:
                base = eff_stem_weight + min(0.55, both_tail_weight)
                cand_score = min(1.0, 0.56 + 0.16 * base)
            elif carried_hits >= 1:
                cand_score = min(0.84, 0.74 + 0.08 * eff_stem_weight)
            elif matched_both_tail >= 1:
                cand_score = min(0.58, 0.44 + 0.10 * eff_stem_weight)
            elif coda_matches >= 1:
                cand_score = min(0.56, 0.46 + 0.08 * eff_stem_weight)
            else:
                cand_score = min(0.46, 0.38 + 0.07 * eff_stem_weight)

        return {
            "rhyme_score": round(cand_score, 4),
            "matched_stem_syllables": eff_stem,
            "matched_tail_syllables": matched_both_tail,
            "is_cliche_tail_echo": is_cliche,
            "is_self_rhyme": False,
            "is_cross_lingual": is_cross,
            "reason": "cliche_tail_only" if is_cliche else ("stem_rhyme" if eff_stem > 0 else "no_rhyme"),
        }

    best = _eval_right_anchored(win_a, win_b, allow_bridge=True)
    stem_win_a = [s for s in win_a if not s.is_tail_grammar]
    stem_win_b = [s for s in win_b if not s.is_tail_grammar]
    if stem_win_a and stem_win_b and (len(stem_win_a) != len(win_a) or len(stem_win_b) != len(win_b)):
        stem_res = _eval_right_anchored(stem_win_a, stem_win_b, allow_bridge=False)
        if stem_res["matched_stem_syllables"] >= 2 or (
            stem_res["matched_stem_syllables"] == 1 and stem_res["rhyme_score"] >= 0.52
        ):
            if stem_res["rhyme_score"] > best["rhyme_score"] and not (
                best["matched_tail_syllables"] >= 2 and stem_res["matched_stem_syllables"] < 2
            ):
                best = stem_res
    return best


def _compute_features_and_highlights(
    raw_lines: list[str],
    eval_lines: list[str],
    wildcard_flags: list[bool],
    emb_map: dict[str, np.ndarray],
) -> dict[str, Any]:
    n_lines = len(eval_lines)
    line_syllables = [text_to_syllables(ln, line_idx=idx) for idx, ln in enumerate(eval_lines)]
    syl_counts = [0 if wildcard_flags[idx] and raw_lines[idx].strip() == "?" else max(1, len(line_syllables[idx])) for idx in range(n_lines)]
    valid_counts = [c for c in syl_counts if c > 0] or [1]
    mean_syl = sum(valid_counts) / len(valid_counts)
    std_syl = math.sqrt(sum((c - mean_syl) ** 2 for c in valid_counts) / len(valid_counts))
    syllable_count_cv = round(std_syl / max(1.0, mean_syl), 4)

    cliche_pairs = 0
    self_pairs = 0
    cross_pairs = 0
    stem_rhyme_hits = 0
    multi_stem_hits = 0
    total_pairs = 0
    best_partner_score = [0.0] * n_lines
    best_partner_stem = [0] * n_lines
    best_partner_idx = [-1] * n_lines
    bar_cliche_hits = [False] * n_lines
    bar_self_hits = [False] * n_lines
    rhyme_adj: dict[int, list[int]] = {i: [] for i in range(n_lines)}

    # 32차원 임베딩 말미 벡터 준비
    line_vecs: list[np.ndarray | None] = []
    line_stem_vecs: list[list[np.ndarray]] = []
    for syls in line_syllables:
        stems = [s for s in syls if not s.is_tail_grammar]
        vecs = [emb_map[f"{s.vowel_cls}:{s.coda_cls}"] for s in stems if f"{s.vowel_cls}:{s.coda_cls}" in emb_map]
        line_stem_vecs.append(vecs)
        if vecs:
            v = np.mean(vecs[-2:], axis=0)
            line_vecs.append(v / (np.linalg.norm(v) + 1e-12))
        else:
            line_vecs.append(None)

    pair_sims: list[float] = []
    slant_hits = 0

    for i in range(n_lines):
        for j in range(i + 1, min(n_lines, i + 4)):
            if wildcard_flags[i] or wildcard_flags[j]:
                continue
            res = score_rhyme_pair(eval_lines[i], eval_lines[j])
            total_pairs += 1
            if res["is_cliche_tail_echo"]:
                cliche_pairs += 1
                bar_cliche_hits[i] = True
                bar_cliche_hits[j] = True
            if res["is_self_rhyme"]:
                self_pairs += 1
                bar_self_hits[i] = True
                bar_self_hits[j] = True

            sc = float(res["rhyme_score"])
            ms = int(res["matched_stem_syllables"])
            if sc >= 0.45:
                stem_rhyme_hits += 1
                if sc > best_partner_score[i]:
                    best_partner_score[i] = sc
                    best_partner_idx[i] = j
                if sc > best_partner_score[j]:
                    best_partner_score[j] = sc
                    best_partner_idx[j] = i
                best_partner_stem[i] = max(best_partner_stem[i], ms)
                best_partner_stem[j] = max(best_partner_stem[j], ms)
                rhyme_adj[i].append(j)
                rhyme_adj[j].append(i)
                if ms >= 2:
                    multi_stem_hits += 1
                if res["is_cross_lingual"]:
                    cross_pairs += 1

            if res["is_cliche_tail_echo"] or res["is_self_rhyme"] or ms == 0:
                pair_sims.append(0.0)
            else:
                va, vb = line_vecs[i], line_vecs[j]
                if va is not None and vb is not None:
                    cos = max(0.0, float(np.dot(va, vb)))
                    pair_sims.append(cos)
                    if 0.55 <= cos < 0.88:
                        slant_hits += 1
                else:
                    pair_sims.append(0.0)

    internal_sims: list[float] = []
    for vecs in line_stem_vecs:
        if len(vecs) >= 4:
            mat = np.stack(vecs)
            sim = mat @ mat.T
            np.fill_diagonal(sim, -1.0)
            internal_sims.append(float(np.mean(np.maximum(0.0, np.max(sim, axis=1)))))

    all_stem_vowels: list[str] = []
    all_stem_bigrams: list[tuple[str, str]] = []
    all_codas: list[str] = []
    tail_end_lines = 0
    for idx, syls in enumerate(line_syllables):
        if wildcard_flags[idx]:
            continue
        if not syls or syls[-1].is_tail_grammar:
            tail_end_lines += 1
        stems = [s for s in syls if not s.is_tail_grammar]
        for k, s in enumerate(stems):
            all_stem_vowels.append(s.vowel_cls)
            if s.coda_cls != "OPEN":
                all_codas.append(s.coda_cls)
            if k + 1 < len(stems) and stems[k + 1].word_idx == s.word_idx:
                all_stem_bigrams.append((s.vowel_cls, stems[k + 1].vowel_cls))

    bigram_counts = Counter(all_stem_bigrams)
    repeated_bigrams = sum(c - 1 for c in bigram_counts.values() if c > 1)
    internal_rhyme_density = round(repeated_bigrams / max(1, len(all_stem_bigrams)), 4)

    v_counts = Counter(all_stem_vowels)
    total_v = max(1, sum(v_counts.values()))
    vowel_entropy = round(
        -sum((c / total_v) * math.log2(c / total_v) for c in v_counts.values()),
        4,
    ) if v_counts else 0.0
    top_coda_ratio = round(
        (Counter(all_codas).most_common(1)[0][1] / len(all_codas)) if all_codas else 0.0,
        4,
    )

    non_wc_n = max(1, sum(1 for w in wildcard_flags if not w))
    line_group_ids = [-1] * n_lines
    gid = 0
    for i in range(n_lines):
        if line_group_ids[i] == -1 and rhyme_adj[i]:
            stack = [i]
            line_group_ids[i] = gid
            while stack:
                cur = stack.pop()
                for nxt in rhyme_adj[cur]:
                    if line_group_ids[nxt] == -1:
                        line_group_ids[nxt] = gid
                        stack.append(nxt)
            gid += 1

    # 각 마디 하이라이트 스팬 (char_start..char_end on raw_lines[idx])
    line_highlights: list[dict[str, Any]] = []
    for idx in range(n_lines):
        raw_ln = raw_lines[idx]
        g = line_group_ids[idx]
        color = RHYME_PALETTE[g % len(RHYME_PALETTE)] if g >= 0 else None
        syls = line_syllables[idx]
        stem_syls = [s for s in syls if not s.is_tail_grammar]
        spans: list[dict[str, Any]] = []
        if not wildcard_flags[idx] and g >= 0 and stem_syls:
            take_n = min(len(stem_syls), max(2, best_partner_stem[idx]))
            target_syls = stem_syls[-take_n:]
            # 스팬이 단어 2개 이상 너무 길게 벌어지는 경우 마지막 어간 단어로 정규화
            if target_syls[-1].char_end - target_syls[0].char_start > 10:
                last_widx = target_syls[-1].word_idx
                target_syls = [s for s in target_syls if s.word_idx >= last_widx - 1]
            st = max(0, target_syls[0].char_start)
            ed = min(len(raw_ln), target_syls[-1].char_end)
            if ed > st:
                spans.append(
                    {
                        "start": st,
                        "end": ed,
                        "group_id": g,
                        "color": color,
                        "matched_stem_syllables": best_partner_stem[idx],
                    }
                )

        if bar_self_hits[idx] and best_partner_score[idx] < 0.45:
            warn = "self_rhyme"
        elif bar_cliche_hits[idx] and best_partner_score[idx] < 0.45:
            warn = "cliche"
        elif best_partner_score[idx] < 0.45 and not wildcard_flags[idx]:
            warn = "weak"
        else:
            warn = None

        line_highlights.append(
            {
                "line_index": idx,
                "text": raw_ln,
                "syllable_count": syl_counts[idx],
                "group_id": g,
                "group_color": color,
                "end_rhyme_score": round(best_partner_score[idx], 3),
                "best_partner_idx": best_partner_idx[idx],
                "has_wildcard": wildcard_flags[idx],
                "bar_warning": warn,
                "spans": spans,
            }
        )

    denom_pairs = max(1, total_pairs)
    active_scores = [best_partner_score[i] for i in range(n_lines) if not wildcard_flags[i]] or [0.0]
    features = {
        "mean_syllables": round(mean_syl, 2),
        "syllable_count_cv": syllable_count_cv,
        "end_stem_rhyme_density": round(sum(active_scores) / len(active_scores), 4),
        "rhyme_line_coverage": round(sum(1 for x in active_scores if x >= 0.45) / len(active_scores), 4),
        "multi_syllable_stem_rate": round(multi_stem_hits / denom_pairs, 4),
        "internal_rhyme_density": internal_rhyme_density,
        "cliche_ending_echo_rate": round(cliche_pairs / denom_pairs, 4),
        "self_rhyme_echo_rate": round(self_pairs / denom_pairs, 4),
        "stopword_ending_rate": round(tail_end_lines / non_wc_n, 4),
        "cross_lingual_rhyme_rate": round(cross_pairs / max(1, stem_rhyme_hits), 4) if stem_rhyme_hits else 0.0,
        "vowel_entropy": vowel_entropy,
        "coda_lock_rate": top_coda_ratio,
        "emb_end_cosine_mean": round(float(np.mean(pair_sims)) if pair_sims else 0.0, 4),
        "emb_end_cosine_max": round(float(np.max(pair_sims)) if pair_sims else 0.0, 4),
        "emb_slant_pair_rate": round(slant_hits / max(1, len(pair_sims)), 4),
        "emb_internal_cosine_mean": round(float(np.mean(internal_sims)) if internal_sims else 0.0, 4),
    }

    return {
        "features": features,
        "line_syllables": line_syllables,
        "bars": line_highlights,
    }


def _suggest_words_for_bar(
    bar_idx: int,
    eval_lines: list[str],
    wildcard_flags: list[bool],
    line_syllables: list[list[SyllableUnit]],
    bars_meta: list[dict[str, Any]],
    bundle: dict[str, Any],
    lang: str = "ko",
) -> dict[str, Any]:
    """선택/약점/? 마디에 대해 앞뒤 앵커 마디의 어간 운율을 따르는 3~5개 단어를 추천한다."""
    n = len(eval_lines)
    lexicon = bundle["lexicon"]
    tail1 = lexicon.get("tail1", {})
    tail2 = lexicon.get("tail2", {})
    emb_map: dict[str, np.ndarray] = bundle["emb_map"]

    # 1) 앵커 마디 고르기 (인접 마디 -> 파트너 마디 -> 타 유효 마디 순)
    candidates_idx: list[int] = []
    partner = bars_meta[bar_idx].get("best_partner_idx", -1)
    if partner >= 0 and partner != bar_idx and not wildcard_flags[partner]:
        candidates_idx.append(partner)
    if bar_idx % 2 == 1 and bar_idx - 1 >= 0:
        candidates_idx.append(bar_idx - 1)
    elif bar_idx + 1 < n:
        candidates_idx.append(bar_idx + 1)
    for delta in (-1, 1, -2, 2):
        k = bar_idx + delta
        if 0 <= k < n and k not in candidates_idx:
            candidates_idx.append(k)
    for k in range(n):
        if k != bar_idx and k not in candidates_idx:
            candidates_idx.append(k)

    anchor_idx = next((k for k in candidates_idx if not wildcard_flags[k] and any(not s.is_tail_grammar for s in line_syllables[k])), bar_idx)
    anchor_stems = [s for s in line_syllables[anchor_idx] if not s.is_tail_grammar]

    # 만약 앵커도 비어있거나 자기자신만 있으면 현재 마디 어간 활용
    if not anchor_stems:
        anchor_stems = [s for s in line_syllables[bar_idx] if not s.is_tail_grammar]
    if not anchor_stems:
        if lang == "en":
            return {
                "suggestions": ["flow", "time", "night", "fire", "vibe"],
                "anchor_label": "Core rhyme vocabulary",
                "anchor_bar_index": anchor_idx,
            }
        return {
            "suggestions": ["비트", "리듬", "스피드", "흐름", "에너지"],
            "anchor_label": "기본 추천 어휘",
            "anchor_bar_index": anchor_idx,
        }

    last_s = anchor_stems[-1]
    lang_code = last_s.lang
    v_last, c_last = last_s.vowel_cls, last_s.coda_cls
    k1 = f"{lang_code}:{v_last}:{c_last}"
    k2 = f"{lang_code}:{anchor_stems[-2].vowel_cls}-{v_last}:{c_last}" if len(anchor_stems) >= 2 else ""

    # 현재 벌스 내 모든 마디 끝 단어 제외 (동일어 반복 방지)
    used_words: set[str] = set()
    for syls in line_syllables:
        st = [s for s in syls if not s.is_tail_grammar]
        if st:
            used_words.add(st[-1].norm_word.lower())
        if syls:
            used_words.add(syls[-1].norm_word.lower())

    picks: list[str] = []
    seen_picks: set[str] = set()

    def _add_from_bucket(bucket_key: str, table: dict[str, list[list[Any]]], cap: int = 5) -> None:
        for item in table.get(bucket_key, []):
            w = str(item[0])
            wl = w.lower()
            if wl in seen_picks or wl in used_words:
                continue
            if any(wl in uw or uw in wl for uw in used_words if len(uw) >= 2):
                continue
            seen_picks.add(wl)
            picks.append(w)
            if len(picks) >= cap:
                return

    if k2:
        _add_from_bucket(k2, tail2, cap=5)
    if len(picks) < 5:
        _add_from_bucket(k1, tail1, cap=5)

    # 부족하면 32차원 임베딩 최인접 음소 버킷에서 슬랜트 라임 단어 보충
    if len(picks) < 5:
        tok = f"{v_last}:{c_last}"
        v_emb = emb_map.get(tok)
        if v_emb is not None:
            scored_toks = sorted(
                ((float(np.dot(v_emb, vec)), t) for t, vec in emb_map.items() if t != tok),
                reverse=True,
            )
            for _, near_tok in scored_toks[:6]:
                _add_from_bucket(f"{lang_code}:{near_tok}", tail1, cap=5)
                if len(picks) >= 5:
                    break

    if lang_code == "KR":
        v_disp = (
            f"[{VOWEL_DISPLAY_KR.get(anchor_stems[-2].vowel_cls, '')}-{VOWEL_DISPLAY_KR.get(v_last, '')}]"
            if len(anchor_stems) >= 2
            else f"[{VOWEL_DISPLAY_KR.get(v_last, '')}]"
        )
        anchor_lbl = (
            f"{anchor_stems[-1].norm_word} {v_disp} cadence"
            if lang == "en"
            else f"{anchor_stems[-1].norm_word} {v_disp} 운율"
        )
    else:
        anchor_lbl = (
            f"{anchor_stems[-1].norm_word} [{v_last}:{c_last}] rhyme"
            if lang == "en"
            else f"{anchor_stems[-1].norm_word} [{v_last}:{c_last}] 운율"
        )

    return {"suggestions": picks[:5], "anchor_label": anchor_lbl, "anchor_bar_index": anchor_idx}


def _diagnose_flow(
    mean_syllables: float,
    syllable_cv: float,
    bpm: float | None,
    genre: str | None,
    lang: str,
) -> dict[str, Any]:
    is_en = lang == "en"
    has_audio_bpm = bpm is not None and 40.0 <= float(bpm) <= 240.0
    ref_bpm = float(bpm) if has_audio_bpm else 96.0
    halftime_applied = ref_bpm >= 136.0
    effective_bpm = round(ref_bpm / 2.0, 1) if halftime_applied else round(ref_bpm, 1)
    bar_seconds = 240.0 / max(40.0, effective_bpm)
    sps = round(mean_syllables / bar_seconds, 2)

    if sps < 2.7:
        pocket_code = "laidback"
        pocket_badge = "여유로운 여백 · 싱잉랩 포켓" if not is_en else "Laid-Back / Singing-Rap Pocket"
        pocket_color = "#38bdf8"
        advice = (
            f"마디당 평균 {mean_syllables:.1f}음절로 공간감이 넓은 레이백/싱잉랩 호흡입니다. 여백을 살리거나 1~2음절 애드리브 라임을 채우면 더 쫀득해집니다."
            if not is_en
            else f"Averaging {mean_syllables:.1f} syllables/bar ({sps} syl/sec). Wide pocket suited for melodic phrasing or strategic breath rests."
        )
    elif sps <= 4.9:
        pocket_code = "optimal"
        pocket_badge = "타이트한 차트 황금 포켓" if not is_en else "Optimal Tight Groove Pocket"
        pocket_color = "#1ed760"
        advice = (
            f"{int(round(ref_bpm))} BPM(체감 {effective_bpm:g} BPM) 기준 초당 {sps}음절로 킥·스네어 박자에 가장 선명하게 꽂히는 안정적 밀도입니다."
            if not is_en
            else f"Locked in at {sps} syllables/sec against {int(round(ref_bpm))} BPM ({effective_bpm:g} feel) — crisp articulation and balanced drum pocket."
        )
    else:
        pocket_code = "dense"
        pocket_badge = "고밀도 더블타임 · 속사포 플로우" if not is_en else "High-Density Double-Time Flow"
        pocket_color = "#f472b6"
        advice = (
            f"초당 {sps}음절의 고밀도 타이트 플로우입니다! 발음 뭉개짐을 막으려면 16비트 강세 음절의 받침(P/T/K)을 또렷하게 끊어주세요."
            if not is_en
            else f"Fast {sps} syllables/sec density. Keep hard plosive consonants crisp so rapid phrases don’t blur behind the snare."
        )

    cv_note = (
        ("마디 길이 편차가 커서 호홉이 들쭉날쭉할 수 있습니다." if syllable_cv >= 0.28 else "마디별 음절 균형이 안정적입니다.")
        if not is_en
        else ("Line lengths vary noticeably across bars." if syllable_cv >= 0.28 else "Consistent syllable cadence across bars.")
    )

    return {
        "has_audio_bpm": has_audio_bpm,
        "bpm": round(ref_bpm, 1),
        "effective_bpm": effective_bpm,
        "halftime_applied": halftime_applied,
        "genre": (genre or "hip-hop").lower(),
        "bar_seconds": round(bar_seconds, 2),
        "syllables_per_sec": sps,
        "mean_syllables_per_bar": round(mean_syllables, 1),
        "syllable_count_cv": syllable_cv,
        "pocket_code": pocket_code,
        "pocket_badge": pocket_badge,
        "pocket_color": pocket_color,
        "advice": f"{advice} ({cv_note})",
    }


def _compute_embedding_features_only(lines: list[str], emb_map: dict[str, np.ndarray]) -> dict[str, float]:
    n = len(lines)
    line_vecs: list[np.ndarray | None] = []
    line_stem_vecs: list[list[np.ndarray]] = []
    for ln in lines:
        stems = [s for s in text_to_syllables(ln) if not s.is_tail_grammar]
        vecs = [emb_map[f"{s.vowel_cls}:{s.coda_cls}"] for s in stems if f"{s.vowel_cls}:{s.coda_cls}" in emb_map]
        line_stem_vecs.append(vecs)
        if vecs:
            v = np.mean(vecs[-2:], axis=0)
            line_vecs.append(v / (np.linalg.norm(v) + 1e-12))
        else:
            line_vecs.append(None)

    pair_sims: list[float] = []
    slant_hits = 0
    for i in range(n):
        for j in range(i + 1, min(n, i + 4)):
            r = score_rhyme_pair(lines[i], lines[j])
            if r["is_cliche_tail_echo"] or r["is_self_rhyme"] or r["matched_stem_syllables"] == 0:
                pair_sims.append(0.0)
                continue
            va, vb = line_vecs[i], line_vecs[j]
            if va is not None and vb is not None:
                cos = max(0.0, float(np.dot(va, vb)))
                pair_sims.append(cos)
                if 0.55 <= cos < 0.88:
                    slant_hits += 1
            else:
                pair_sims.append(0.0)

    internal_sims: list[float] = []
    for vecs in line_stem_vecs:
        if len(vecs) >= 4:
            mat = np.stack(vecs)
            sim = mat @ mat.T
            np.fill_diagonal(sim, -1.0)
            internal_sims.append(float(np.mean(np.maximum(0.0, np.max(sim, axis=1)))))

    return {
        "emb_end_cosine_mean": round(float(np.mean(pair_sims)) if pair_sims else 0.0, 4),
        "emb_end_cosine_max": round(float(np.max(pair_sims)) if pair_sims else 0.0, 4),
        "emb_slant_pair_rate": round(slant_hits / max(1, len(pair_sims)), 4),
        "emb_internal_cosine_mean": round(float(np.mean(internal_sims)) if internal_sims else 0.0, 4),
    }


def _match_rapper_styles(features: dict[str, float], bundle: dict[str, Any], score: float) -> list[dict[str, Any]]:
    if score < 35.0:
        return []
    style_data = bundle["profiles"]
    profiles = style_data.get("profiles") or {}
    if not profiles:
        return []
    mean = np.array(style_data["scaler_mean"], dtype=np.float64)
    std = np.array(style_data["scaler_std"], dtype=np.float64)
    x = np.array([features[c] for c in style_data["feature_cols"]], dtype=np.float64)
    z = (x - mean) / std
    z_unit = z / (np.linalg.norm(z) + 1e-12)

    # 소수 OST/발라드 보컬리스트(윈도우 수 소수) 제외하고 검증된 랩/힙합 프로파일 우선
    candidates: list[tuple[float, str, dict[str, Any]]] = []
    for art, info in profiles.items():
        if int(info.get("n_windows", 0)) < 18:
            continue
        u = np.array(info["z_unit"], dtype=np.float64)
        cos = float(np.dot(z_unit, u))
        pct = round(float(np.clip((cos + 1.0) * 50.0, 0.0, 99.9)), 1)
        candidates.append((pct, art, info))
    candidates.sort(reverse=True)
    return [
        {"artist": art, "market": info["market"], "similarity_pct": pct}
        for pct, art, info in candidates[:3]
    ]


def analyze_rhyme_payload(
    lyrics: str,
    bpm: float | None = None,
    genre: str | None = None,
    lang: str = "ko",
) -> dict[str, Any]:
    bundle = _load_model_bundle()
    raw_non_empty = [ln.strip() for ln in str(lyrics or "").splitlines() if ln.strip()]
    if len(raw_non_empty) < 2:
        raise ValueError("최소 2마디 이상의 가사를 입력해 주세요." if lang != "en" else "Please enter at least 2 bars of lyrics.")

    total_lines_submitted = len(raw_non_empty)
    truncated_over_8 = total_lines_submitted > 8
    active_raw = raw_non_empty[:8]

    wildcard_flags: list[bool] = []
    eval_lines: list[str] = []
    for ln in active_raw:
        has_q = bool(re.search(r"\?\s*$", ln))
        wildcard_flags.append(has_q)
        stripped = re.sub(r"\?\s*$", "", ln).strip()
        eval_lines.append(stripped if stripped else "음")

    computed = _compute_features_and_highlights(active_raw, eval_lines, wildcard_flags, bundle["emb_map"])
    fe = computed["features"]
    X_df = pd.DataFrame([fe])[FEATURE_COLS]
    raw_pred = float(np.clip(bundle["model"].predict(X_df)[0], 0.0, 100.0))
    tightness_score = round(raw_pred, 1)

    is_en = lang == "en"
    if tightness_score >= 80:
        grade_badge = "PRO MULTISYLLABLE" if is_en else "프로급 타이트 라임"
        grade_color = "#1ed760"
    elif tightness_score >= 60:
        grade_badge = "SOLID FLOW" if is_en else "탄탄한 랩 라임"
        grade_color = "#38bdf8"
    elif tightness_score >= 38:
        grade_badge = "DEVELOPING" if is_en else "보완 추천 · 기본 운율"
        grade_color = "#fbbf24"
    else:
        grade_badge = "PENALTY · LOW RHYME" if is_en else "어미반복 · 비라임 주의"
        grade_color = "#f472b6"

    # 마디별 추천 단어 생성 (? 와일드카드 및 약한 마디 우선)
    bars_out: list[dict[str, Any]] = []
    for idx, bar in enumerate(computed["bars"]):
        sugg = _suggest_words_for_bar(
            idx, eval_lines, wildcard_flags, computed["line_syllables"], computed["bars"], bundle, lang=lang
        )
        bars_out.append(
            {
                **bar,
                "suggestions": sugg["suggestions"],
                "anchor_label": sugg["anchor_label"],
            }
        )

    feedback_points: list[str] = []
    if fe["cliche_ending_echo_rate"] >= 0.25 and fe["end_stem_rhyme_density"] < 0.35:
        feedback_points.append(
            "~했어 / ~됐어 / ~잖아처럼 어미·조사만 반복된 구간이 있습니다. 앞의 실질 단어 모음까지 함께 맞추면 라임 연결이 훨씬 또렷해집니다."
            if not is_en
            else "Some bars repeat only grammatical endings — try matching the preceding content-word vowels as well."
        )
    if fe["self_rhyme_echo_rate"] >= 0.20:
        feedback_points.append(
            "동일한 단어로 끝나는 마디 반복이 감지되었습니다. 위 추천 단어로 끝 단어를 변주해 보세요."
            if not is_en
            else "Identical end-word repetition detected — swap one of the bars with a suggested rhyme word above."
        )
    if fe["multi_syllable_stem_rate"] >= 0.20:
        feedback_points.append(
            "2음절 이상 실질 어간이 맞물리는 다음절 라임 연결이 감지되었습니다!"
            if not is_en
            else "Strong multisyllabic content-stem rhyme interlocking detected."
        )
    if any(wildcard_flags):
        feedback_points.append(
            "? 표시된 마디를 선택하고 상단의 추천 라임 단어 5개 중 하나를 누르면 즉시 교체됩니다."
            if not is_en
            else "Select any ? bar and tap one of the 5 recommended rhyme chips above to insert immediately."
        )
    if not feedback_points:
        feedback_points.append(
            "보완하고 싶은 마디를 선택해 추천 라임 단어를 클릭하면 끝 단어가 즉시 치환됩니다."
            if not is_en
            else "Select any bar to swap its ending with a matching rhyme word in one click."
        )

    flow_diag = _diagnose_flow(fe["mean_syllables"], fe["syllable_count_cv"], bpm, genre, lang)
    top_styles = _match_rapper_styles(fe, bundle, tightness_score)

    return {
        "status": "success",
        "tightness_score": tightness_score,
        "grade_badge": grade_badge,
        "grade_color": grade_color,
        "active_bar_count": len(active_raw),
        "total_lines_submitted": total_lines_submitted,
        "truncated_over_8": truncated_over_8,
        "features": fe,
        "bars": bars_out,
        "flow_diagnostics": flow_diag,
        "top_styles": top_styles,
        "feedback_points": feedback_points,
    }
