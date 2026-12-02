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

VOWEL_DISPLAY_EN: dict[str, str] = {
    "A": "AH", "AE": "EH", "EO": "UH", "O": "OH", "U": "OO", "EU": "EU", "I": "EE",
    "AY": "AY", "EY": "EY", "AW": "AW", "OW": "OW", "OY": "OY",
}

GROUP_LABELS: list[str] = list("ABCDEFGHIJ")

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
            "들의", "들이", "들을", "들은", "들에", "들도",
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

# 한 줄 내 단순 연결어/부사/조사형 어절이 내부 라임으로 과잉 하이라이트되는 것을 방지
_WEAK_INTERNAL_FILLERS: set[str] = {
    "위를", "속을", "안을", "앞을", "뒤를", "위로", "속으로", "앞에", "앞엔", "뒤에",
    "에서", "으로", "처럼", "같이", "너무", "정말", "진짜", "그냥", "다시", "계속",
    "모든", "항상", "매우", "아주", "조금", "많이",
    "every", "single", "always", "never", "really", "very", "just", "like",
    "into", "over", "under", "about", "around",
}

# 추천 칩에서 부적절하거나 뜬금없는 단어를 걸러내기 위한 필터
_SUGGESTION_BLOCKLIST: set[str] = {
    "suicide", "murder", "rape", "nigger", "nigga", "fuck", "fucking",
    "shit", "bitch", "cunt", "whore", "slut",
    "자살", "시발", "씨발", "병신", "개새끼", "존나",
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
    "#fb923c",  # sunset orange
    "#2dd4bf",  # mint teal
    "#a3e635",  # electric lime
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
    elif not variants and len(raw_syllables) >= 2 and clean.endswith(
        ("in'", "in", "ing", "en", "on", "an", "er", "or", "ar", "al", "el", "le")
    ):
        v_last, c_last, _ = raw_syllables[-1]
        raw_syllables[-1] = (v_last, c_last, True)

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


_EDGE_PUNCT_RE = re.compile(r"^[^0-9A-Za-z가-힣]+|[^0-9A-Za-z가-힣]+$")

_COMPOUND_LOCATIVE_SUFFIXES: tuple[str, ...] = tuple(
    sorted(
        {
            "사이에서", "가운데서", "속에서", "속으로", "위에서", "안에서", "안으로",
            "앞에서", "앞으로", "뒤에서", "뒤로", "밑에서", "옆에서",
            "가운데", "사이에", "속에", "속을", "속은", "속이",
            "위에", "위를", "위로", "안에", "안을",
            "앞에", "앞을", "뒤에", "뒤를", "밑에", "옆에",
        },
        key=len,
        reverse=True,
    )
)


@dataclass
class EojeolToken:
    idx: int
    text: str
    start: int
    end: int
    syllables: list[SyllableUnit]
    syls_std: list[SyllableUnit]
    syls_cross: list[SyllableUnit]
    langs: set[str]
    is_all_tail: bool
    norm_key: str


def tokenize_eojeols(raw_line: str, line_idx: int = 0) -> list[EojeolToken]:
    """원문을 공백 어절 단위로 분리하고(필요 시 복합 처소 조사 분리) 각 어절별 음절 시퀀스를 원문 인덱스와 매핑한다."""
    tokens: list[EojeolToken] = []
    for m in re.finditer(r"\S+", raw_line):
        raw_tok = m.group(0)
        start, end = m.span()
        lead_m = re.match(r"^[^0-9A-Za-z가-힣]+", raw_tok)
        trail_m = re.search(r"[^0-9A-Za-z가-힣]+$", raw_tok)
        if lead_m:
            start += len(lead_m.group(0))
        if trail_m:
            end -= len(trail_m.group(0))
        if end <= start:
            continue
        clean_text = raw_line[start:end]
        slices: list[tuple[str, int, int]] = [(clean_text, start, end)]
        if len(clean_text) >= 5 and all(is_hangul_syllable(ch) for ch in clean_text):
            for suf in _COMPOUND_LOCATIVE_SUFFIXES:
                if clean_text.endswith(suf) and (len(clean_text) - len(suf)) >= 3:
                    split_pt = len(clean_text) - len(suf)
                    slices = [
                        (clean_text[:split_pt], start, start + split_pt),
                        (suf, start + split_pt, end),
                    ]
                    break

        for seg_text, seg_start, seg_end in slices:
            syls = text_to_syllables(seg_text, line_idx=line_idx)
            if not syls:
                continue
            eidx = len(tokens)
            shifted: list[SyllableUnit] = []
            for s in syls:
                shifted.append(
                    SyllableUnit(
                        surface=s.surface,
                        pron=s.pron,
                        vowel_cls=s.vowel_cls,
                        coda_cls=s.coda_cls,
                        lang=s.lang,
                        is_tail_grammar=s.is_tail_grammar,
                        word_idx=eidx,
                        norm_word=s.norm_word,
                        raw_cho=s.raw_cho,
                        raw_jung=s.raw_jung,
                        raw_orig_jong=s.raw_orig_jong,
                        carried_stem_coda=s.carried_stem_coda,
                        line_idx=line_idx,
                        char_start=seg_start + s.char_start,
                        char_end=seg_start + s.char_end,
                        is_epenthetic_loan=s.is_epenthetic_loan,
                        is_unstressed=s.is_unstressed,
                    )
                )
            syls_std = _effective_syllable_seq(shifted, cross_lingual=False)
            syls_cross = _effective_syllable_seq(shifted, cross_lingual=True)
            langs = {s.lang for s in shifted}
            is_all_tail = all(s.is_tail_grammar for s in shifted)
            stem_words: list[str] = []
            for s in shifted:
                if not s.is_tail_grammar and s.norm_word:
                    w = s.norm_word.lower()
                    if not stem_words or stem_words[-1] != w:
                        stem_words.append(w)
            norm_key = "".join(stem_words) if stem_words else seg_text.lower()
            tokens.append(
                EojeolToken(
                    idx=eidx,
                    text=seg_text,
                    start=seg_start,
                    end=seg_end,
                    syllables=shifted,
                    syls_std=syls_std,
                    syls_cross=syls_cross,
                    langs=langs,
                    is_all_tail=is_all_tail,
                    norm_key=norm_key,
                )
            )
    return tokens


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
        elif s.lang == "EN" and s.vowel_cls == "OW" and s.is_unstressed and s.coda_cls == "OPEN":
            out.append(
                SyllableUnit(
                    surface=s.surface,
                    pron="O:OPEN",
                    vowel_cls="O",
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
        if eff_stem == 0 and matched_one_tail >= 2 and one_tail_weight >= 1.4:
            eff_stem = matched_one_tail
        if eff_stem == 1 and weak_schwa_only and coda_matches == 0:
            eff_stem = 0
            matched_stem = 0
        if eff_stem == 1 and seq_a and seq_b and seq_a[-1].lang == "EN" and seq_b[-1].lang == "EN":
            if seq_a[-1].is_unstressed or seq_b[-1].is_unstressed:
                eff_stem = 0
                matched_stem = 0

        eff_stem_weight = stem_weight + (one_tail_weight if (matched_stem >= 1 or eff_stem >= 2) else 0.0)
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
    if not is_cross and (
        any(s.is_epenthetic_loan for s in syl_a[-4:]) or any(s.is_epenthetic_loan for s in syl_b[-4:])
    ):
        loan_a = _effective_syllable_seq(syl_a, cross_lingual=True)[-6:]
        loan_b = _effective_syllable_seq(syl_b, cross_lingual=True)[-6:]
        loan_res = _eval_right_anchored(loan_a, loan_b, allow_bridge=False)
        if loan_res["matched_stem_syllables"] >= 2 and loan_res["rhyme_score"] > best["rhyme_score"]:
            best = loan_res
    return best


_PLOSIVE_CODAS: set[str] = {"K", "T", "P"}
_NASAL_CODAS: set[str] = {"N", "M", "NG"}


def _codas_compatible(ca: str, cb: str) -> bool:
    return ca == cb or (ca in _PLOSIVE_CODAS and cb in _PLOSIVE_CODAS)


def _syl_pair_match(
    sa: SyllableUnit,
    sb: SyllableUnit,
    is_anchor: bool = False,
    cross_single_beat: bool = False,
) -> tuple[bool, float]:
    """두 음절의 모음·받침·연음 어간 종성을 함께 비교해 매칭 여부와 유사도를 반환한다."""
    v_sim = vowel_similarity(sa.vowel_cls, sb.vowel_cls)
    if sa.lang == "KR" and sb.lang == "KR" and {sa.raw_jung, sb.raw_jung} == {"ㅟ", "ㅣ"}:
        v_sim = min(v_sim, 0.72)
    if cross_single_beat and sa.lang != sb.lang:
        if {sa.vowel_cls, sb.vowel_cls} in ({"EY", "AE"}, {"OW", "O"}):
            v_sim = max(v_sim, 0.88)
    reduced_a = sa.lang == "EN" and (sa.is_unstressed or sa.is_tail_grammar)
    reduced_b = sb.lang == "EN" and (sb.is_unstressed or sb.is_tail_grammar)
    if v_sim < 0.70 and sa.coda_cls == sb.coda_cls and (
        (reduced_a and reduced_b)
        or (cross_single_beat and sa.lang != sb.lang and (reduced_a or reduced_b) and sa.coda_cls != "OPEN")
    ):
        if sa.vowel_cls in {"EO", "I", "EU"} and sb.vowel_cls in {"EO", "I", "EU"}:
            v_sim = 0.85
    coda_same = sa.coda_cls != "OPEN" and sa.coda_cls == sb.coda_cls
    carried_same = bool(sa.carried_stem_coda and sa.carried_stem_coda == sb.carried_stem_coda)
    eff_sim = min(1.0, v_sim + (0.18 if coda_same else 0.0) + (0.22 if carried_same else 0.0))
    if is_anchor:
        return v_sim >= 0.85, eff_sim
    matched = v_sim >= 0.70 or (eff_sim >= 0.60 and (coda_same or carried_same))
    return matched, eff_sim


def _is_identical_eojeol(a: EojeolToken, b: EojeolToken) -> bool:
    la, lb = a.text.lower(), b.text.lower()
    if la == lb:
        return True
    if a.norm_key and b.norm_key and not a.is_all_tail and not b.is_all_tail:
        if a.norm_key == b.norm_key:
            return True
        if b.norm_key in {"못" + a.norm_key, "안" + a.norm_key} or a.norm_key in {"못" + b.norm_key, "안" + b.norm_key}:
            return True
    return False


def _eval_eojeol_seq_pair(seq_a: list[SyllableUnit], seq_b: list[SyllableUnit]) -> tuple[float, int, int]:
    k_max = min(len(seq_a), len(seq_b))
    if k_max == 0:
        return 0.0, 0, 0
    matched_total = 0
    matched_stem = 0
    sim_sum = 0.0
    # 단일 어절 내부 비교에서는 중간 불일치 모음을 건너뛰지 않도록 연속 매칭만 허용 (거리를/어둠을 병합 방지)
    gap_budget = 0
    consec_miss = 0
    strict_match_exists = False

    for offset in range(1, k_max + 1):
        sa, sb = seq_a[-offset], seq_b[-offset]
        ok, eff_sim = _syl_pair_match(sa, sb, is_anchor=(offset == 1))
        if (
            not ok
            and offset == 2
            and matched_total == 1
            and seq_a[-1].coda_cls in _NASAL_CODAS
            and seq_b[-1].coda_cls in _NASAL_CODAS
            and seq_a[-1].vowel_cls == seq_b[-1].vowel_cls
            and sa.vowel_cls in {"O", "U"}
            and sb.vowel_cls in {"O", "U"}
        ):
            ok, eff_sim = True, 0.78
        if not ok:
            if offset == 1 or gap_budget <= 0 or consec_miss > 0:
                break
            gap_budget -= 1
            consec_miss += 1
            continue
        consec_miss = 0
        matched_total += 1
        sim_sum += eff_sim
        both_tail = sa.is_tail_grammar and sb.is_tail_grammar
        carried_same = bool(sa.carried_stem_coda and sa.carried_stem_coda == sb.carried_stem_coda)
        if not both_tail or carried_same:
            matched_stem += 1
        if vowel_similarity(sa.vowel_cls, sb.vowel_cls) >= 0.85:
            strict_match_exists = True

    if matched_stem == 0:
        return 0.0, 0, 0
    if matched_total == 1:
        sa, sb = seq_a[-1], seq_b[-1]
        coda_same = sa.coda_cls != "OPEN" and sa.coda_cls == sb.coda_cls
        carried_same = bool(sa.carried_stem_coda and sa.carried_stem_coda == sb.carried_stem_coda)
        if not (min(len(seq_a), len(seq_b)) == 1 and (coda_same or carried_same) and sim_sum >= 0.95):
            return 0.0, 0, 0
    elif not strict_match_exists and matched_stem < 2:
        return 0.0, 0, 0

    avg_sim = round(sim_sum / max(1, matched_total), 4)
    return avg_sim, matched_total, matched_stem


def _eojeol_pair_score(a: EojeolToken, b: EojeolToken) -> tuple[float, int, int]:
    """두 어절 토큰 사이의 라임 유사도(점수, 총 매칭 음절, 어간 매칭 음절)를 반환한다."""
    if _is_identical_eojeol(a, b) or (a.is_all_tail and b.is_all_tail):
        return 0.0, 0, 0
    if a.text.lower() in _WEAK_INTERNAL_FILLERS or b.text.lower() in _WEAK_INTERNAL_FILLERS:
        return 0.0, 0, 0

    has_loan_or_cross = (
        a.langs != b.langs
        or any(s.is_epenthetic_loan for s in a.syllables)
        or any(s.is_epenthetic_loan for s in b.syllables)
    )
    candidates: list[tuple[list[SyllableUnit], list[SyllableUnit]]] = [(a.syls_std, b.syls_std)]
    if has_loan_or_cross:
        candidates.append((a.syls_cross, b.syls_cross))

    # 끝 조사/어미 1음절을 제외한 어간 정렬도 보조 평가 (예: 자격이 / 가격은, 바닥을 / 사라져)
    for seq_a, seq_b in list(candidates):
        sa_trim = seq_a[:-1] if len(seq_a) >= 2 and seq_a[-1].is_tail_grammar else seq_a
        sb_trim = seq_b[:-1] if len(seq_b) >= 2 and seq_b[-1].is_tail_grammar else seq_b
        if len(sa_trim) != len(seq_a) or len(sb_trim) != len(seq_b):
            candidates.append((sa_trim, sb_trim))

    best = (0.0, 0, 0)
    for seq_a, seq_b in candidates:
        res = _eval_eojeol_seq_pair(seq_a, seq_b)
        if (res[2], res[0], res[1]) > (best[2], best[0], best[1]):
            best = res
    return best


def _extract_interline_end_span(
    toks_a: list[EojeolToken],
    toks_b: list[EojeolToken],
    group_id: int,
    color: str,
    matched_stem_syllables: int,
) -> dict[str, Any] | None:
    """줄 간 각운 매칭에서 음절이 중간에 잘리지 않도록 어절 경계 단위로 스팬을 추출한다."""
    if not toks_a or not toks_b:
        return None
    tail_a = toks_a[-3:]
    tail_b = toks_b[-3:]
    langs_a = {lg for t in tail_a for lg in t.langs}
    langs_b = {lg for t in tail_b for lg in t.langs}
    use_cross = (
        langs_a != langs_b
        or any(s.is_epenthetic_loan for t in tail_a for s in t.syllables)
        or any(s.is_epenthetic_loan for t in tail_b for s in t.syllables)
    )

    def _run_end_align(use_cross_seq: bool, cross_single: bool) -> tuple[list[int], list[int], int, bool, int]:
        fa = [
            (t.idx, s)
            for t in tail_a
            for s in (t.syls_cross if use_cross_seq else t.syls_std)
        ][-7:]
        fb = [
            (t.idx, s)
            for t in tail_b
            for s in (t.syls_cross if use_cross_seq else t.syls_std)
        ][-7:]
        km = min(len(fa), len(fb))
        m_eidxs: list[int] = []
        pre_eidxs: list[int] = []
        m_stem = 0
        gb = 0
        cm = 0
        pg_stem = 0
        ug = False
        for off in range(1, km + 1):
            ea, sa = fa[-off]
            _, sb = fb[-off]
            ok, _ = _syl_pair_match(sa, sb, is_anchor=(off == 1), cross_single_beat=cross_single)
            if not ok:
                if off == 1 or gb <= 0 or cm > 0:
                    break
                gb -= 1
                cm += 1
                ug = True
                continue
            cm = 0
            bt = sa.is_tail_grammar and sb.is_tail_grammar
            cs = bool(sa.carried_stem_coda and sa.carried_stem_coda == sb.carried_stem_coda)
            if (not bt) or cs:
                m_stem += 1
                if ug:
                    pg_stem += 1
            m_eidxs.append(ea)
            if not ug:
                pre_eidxs.append(ea)
        return m_eidxs, pre_eidxs, m_stem, ug, pg_stem

    matched_eidxs, pre_gap_eidxs, matched_stem_count, used_gap, post_gap_stem = _run_end_align(use_cross, False)
    if matched_stem_count == 0 and langs_a != langs_b:
        alt_res = _run_end_align(False, True)
        if alt_res[2] >= 2:
            matched_eidxs, pre_gap_eidxs, matched_stem_count, used_gap, post_gap_stem = alt_res

    # 끝 어절이 달라서 직전 어절(예: 자격이 / 가격이)에서 각운이 성립한 경우 보조 탐색
    if matched_stem_count == 0:
        best_tok_idx = -1
        best_sc = (0.0, 0, 0)
        for ta in reversed(tail_a):
            for tb in reversed(tail_b):
                sc = _eojeol_pair_score(ta, tb)
                if sc[2] >= 1 and sc[0] >= 0.72 and (sc[2], sc[0], sc[1]) > (best_sc[2], best_sc[0], best_sc[1]):
                    best_sc = sc
                    best_tok_idx = ta.idx
        if best_tok_idx >= 0:
            t_hit = toks_a[best_tok_idx]
            return {
                "start": t_hit.start,
                "end": t_hit.end,
                "group_id": group_id,
                "color": color,
                "kind": "end",
                "matched_stem_syllables": matched_stem_syllables,
            }
        return None

    # 브리지 갭을 넘었으나 갭 너머에 유효 어간 매칭이 없으면 갭 이전 매칭 어절까지만 유지
    if used_gap and post_gap_stem == 0:
        matched_eidxs = pre_gap_eidxs or [toks_a[-1].idx]

    min_eidx = min(matched_eidxs)
    max_eidx = max(matched_eidxs)
    # 3어절 초과 시 최근 2어절로 컴팩트하게 정규화
    if max_eidx - min_eidx >= 2:
        min_eidx = max(min_eidx, max_eidx - 1)

    return {
        "start": toks_a[min_eidx].start,
        "end": toks_a[max_eidx].end,
        "group_id": group_id,
        "color": color,
        "kind": "end",
        "matched_stem_syllables": matched_stem_syllables,
    }


def _compute_group_vowel_pattern(
    group_items: list[tuple[int, dict[str, Any]]],
    line_eojeols: list[list[EojeolToken]],
    lang: str,
) -> tuple[str, int]:
    """그룹에 속한 스팬들의 공통 모음 패턴(예: ㅏ-ㅕ-ㅣ)과 음절 깊이를 계산한다."""
    seqs: list[list[str]] = []
    langs_in_group: set[str] = set()
    for b_idx, sp in group_items:
        toks = [
            tk for tk in line_eojeols[b_idx]
            if not (tk.end <= sp["start"] or tk.start >= sp["end"])
        ]
        for tk in toks:
            langs_in_group |= tk.langs

    use_cross = len(langs_in_group) > 1
    for b_idx, sp in group_items:
        toks = [
            tk for tk in line_eojeols[b_idx]
            if not (tk.end <= sp["start"] or tk.start >= sp["end"])
        ]
        if not toks:
            continue
        syls = [
            s for tk in toks
            for s in (tk.syls_cross if (use_cross or any(x.is_epenthetic_loan for x in tk.syllables)) else tk.syls_std)
        ]
        if syls:
            seqs.append([s.vowel_cls for s in syls[-4:]])

    if not seqs:
        return "", 0

    min_len = min(len(s) for s in seqs)
    common_rev: list[str] = []
    for offset in range(1, min(4, min_len) + 1):
        cand_vs = [s[-offset] for s in seqs]
        anchor = cand_vs[0]
        if all(vowel_similarity(anchor, v) >= 0.70 for v in cand_vs):
            # 대표 모음은 다수결 우선
            common_rev.append(Counter(cand_vs).most_common(1)[0][0])
        elif offset >= 2 and all(vowel_similarity(anchor, v) >= 0.45 for v in cand_vs):
            # 받침이 맞물린 슬랜트 음절(예: 벌건/볼 건)도 모음 결에 포함
            common_rev.append(Counter(cand_vs).most_common(1)[0][0])
        else:
            if offset == 1:
                common_rev.append(Counter(cand_vs).most_common(1)[0][0])
            else:
                break

    if len(common_rev) == 1 and min_len >= 2:
        # 1음절만 일치할 때는 직전 모음까지 2음절 맥락 표시
        prev_cand = Counter(s[-2] for s in seqs if len(s) >= 2).most_common(1)
        if prev_cand:
            common_rev.append(prev_cand[0][0])

    pattern_cls = list(reversed(common_rev))
    disp_map = VOWEL_DISPLAY_EN if (lang == "en" and langs_in_group == {"EN"}) else VOWEL_DISPLAY_KR
    pattern_str = "-".join(disp_map.get(v, v) for v in pattern_cls)
    return pattern_str, len(pattern_cls)


@dataclass
class PhraseWindow:
    eidx_start: int
    eidx_end: int
    start: int
    end: int
    text: str
    syls_std: list[SyllableUnit]
    syls_cross: list[SyllableUnit]
    langs: set[str]
    is_all_tail: bool


def _build_phrase_windows(toks: list[EojeolToken], raw_line: str) -> list[PhraseWindow]:
    """띄어쓰기를 넘나드는 1~3어절 구문 윈도우를 생성한다 ('벌건' <-> '볼 건' 등)."""
    windows: list[PhraseWindow] = []
    n_tok = len(toks)
    for i in range(n_tok):
        if toks[i].text.lower() in _WEAK_INTERNAL_FILLERS:
            continue
        for span_len in (1, 2, 3):
            j = i + span_len - 1
            if j >= n_tok:
                break
            if toks[j].text.lower() in _WEAK_INTERNAL_FILLERS:
                continue
            sub = toks[i : j + 1]
            if span_len == 2 and toks[i].text.lower() == toks[j].text.lower():
                continue
            if span_len == 3 and not any(len(t.syllables) == 1 for t in sub):
                continue
            syls_std = [s for t in sub for s in t.syls_std]
            syls_cross = [s for t in sub for s in t.syls_cross]
            if not (2 <= len(syls_std) <= 6):
                continue
            if span_len == 3 and len(syls_std) < 3:
                continue
            is_all_tail = all(t.is_all_tail for t in sub)
            if is_all_tail:
                continue
            st, ed = toks[i].start, toks[j].end
            windows.append(
                PhraseWindow(
                    eidx_start=i,
                    eidx_end=j,
                    start=st,
                    end=ed,
                    text=raw_line[st:ed],
                    syls_std=syls_std,
                    syls_cross=syls_cross,
                    langs={lg for t in sub for lg in t.langs},
                    is_all_tail=is_all_tail,
                )
            )
    return windows


def _phrase_pair_score(
    pa: PhraseWindow,
    pb: PhraseWindow,
    toks_a: list[EojeolToken],
    toks_b: list[EojeolToken],
) -> tuple[float, int, int, int]:
    """두 구문 윈도우의 연속 말미 음운 매칭 점수(avg_sim, total, stem, coda_locks)를 계산한다."""
    if pa.text.lower() == pb.text.lower() or (pa.is_all_tail and pb.is_all_tail):
        return 0.0, 0, 0, 0
    if pa.eidx_start == pa.eidx_end and pb.eidx_start == pb.eidx_end:
        if _is_identical_eojeol(toks_a[pa.eidx_start], toks_b[pb.eidx_start]):
            return 0.0, 0, 0, 0

    same_last_tok = toks_a[pa.eidx_end].text.lower() == toks_b[pb.eidx_end].text.lower()
    if same_last_tok and (pa.eidx_start == pa.eidx_end or pb.eidx_start == pb.eidx_end):
        return 0.0, 0, 0, 0

    has_loan_or_cross = (
        pa.langs != pb.langs
        or any(s.is_epenthetic_loan for s in pa.syls_std)
        or any(s.is_epenthetic_loan for s in pb.syls_std)
    )
    seq_a = pa.syls_cross if has_loan_or_cross else pa.syls_std
    seq_b = pb.syls_cross if has_loan_or_cross else pb.syls_std
    if (
        len(seq_a) >= 3
        and len(seq_a) == len(seq_b)
        and [s.surface for s in seq_a[:-1]] == [s.surface for s in seq_b[:-1]]
    ):
        return 0.0, 0, 0, 0

    k_max = min(len(seq_a), len(seq_b))
    matched_total = 0
    matched_stem = 0
    coda_locks = 0
    sim_sum = 0.0
    touched_a: set[int] = set()
    touched_b: set[int] = set()
    start_a_non_tail = False
    start_a_coda = False
    start_b_non_tail = False
    start_b_coda = False

    for offset in range(1, k_max + 1):
        sa, sb = seq_a[-offset], seq_b[-offset]
        ok, eff_sim = _syl_pair_match(sa, sb, is_anchor=(offset == 1))
        if (
            not ok
            and offset == 2
            and matched_total == 1
            and seq_a[-1].coda_cls in _NASAL_CODAS
            and seq_b[-1].coda_cls in _NASAL_CODAS
            and seq_a[-1].vowel_cls == seq_b[-1].vowel_cls
            and sa.vowel_cls in {"O", "U"}
            and sb.vowel_cls in {"O", "U"}
        ):
            ok, eff_sim = True, 0.78
        if not ok:
            break
        matched_total += 1
        sim_sum += eff_sim
        touched_a.add(sa.word_idx)
        touched_b.add(sb.word_idx)
        both_tail = sa.is_tail_grammar and sb.is_tail_grammar
        carried_same = bool(sa.carried_stem_coda and sa.carried_stem_coda == sb.carried_stem_coda)
        coda_locked = (sa.coda_cls != "OPEN" and sa.coda_cls == sb.coda_cls) or carried_same
        if not both_tail or carried_same:
            matched_stem += 1
        if coda_locked:
            coda_locks += 1
        if sa.word_idx == pa.eidx_start:
            if not sa.is_tail_grammar or carried_same:
                start_a_non_tail = True
            if coda_locked:
                start_a_coda = True
        if sb.word_idx == pb.eidx_start:
            if not sb.is_tail_grammar or carried_same:
                start_b_non_tail = True
            if coda_locked:
                start_b_coda = True

    # 시작 어절까지 실제로 음운 매칭에 참여했을 때만 해당 구문 길이 인정 (쓸데없는 앞단어 팽창 방지)
    if pa.eidx_start not in touched_a or pb.eidx_start not in touched_b:
        return 0.0, 0, 0, 0
    if matched_stem == 0:
        return 0.0, 0, 0, 0
    if same_last_tok and matched_total <= len(toks_a[pa.eidx_end].syllables):
        return 0.0, 0, 0, 0
    if matched_total == 2 and (len(seq_a) > 3 or len(seq_b) > 3):
        return 0.0, 0, 0, 0
    if pa.eidx_start < pa.eidx_end and not start_a_non_tail and not start_a_coda:
        if not (matched_total >= 3 and coda_locks >= 2):
            return 0.0, 0, 0, 0
    if pb.eidx_start < pb.eidx_end and not start_b_non_tail and not start_b_coda:
        if not (matched_total >= 3 and coda_locks >= 2):
            return 0.0, 0, 0, 0

    sa1, sb1 = seq_a[-1], seq_b[-1]
    carried_same1 = bool(sa1.carried_stem_coda and sa1.carried_stem_coda == sb1.carried_stem_coda)
    if sa1.coda_cls != sb1.coda_cls and not carried_same1:
        v2 = vowel_similarity(seq_a[-2].vowel_cls, seq_b[-2].vowel_cls) if matched_total >= 2 else 0.0
        if not (matched_total >= 3 and v2 >= 0.85) and not (matched_total == 2 and coda_locks >= 1 and v2 >= 0.85):
            return 0.0, 0, 0, 0

    avg_sim = round(sim_sum / max(1, matched_total), 4)
    coverage = matched_total / max(1, len(seq_a), len(seq_b))
    if matched_total >= 3 and matched_stem >= 2 and avg_sim >= 0.78 and (coda_locks >= 2 or coverage >= 0.60):
        return avg_sim, matched_total, matched_stem, coda_locks
    if matched_total == 2 and matched_stem >= 2 and (
        (avg_sim >= 0.80 and coda_locks >= 2)
        or (avg_sim >= 0.92 and len(seq_a) <= 2 and len(seq_b) <= 2)
    ):
        return avg_sim, matched_total, matched_stem, coda_locks
    return 0.0, 0, 0, 0


def _score_highlight_end_pair(
    toks_a: list[EojeolToken],
    toks_b: list[EojeolToken],
) -> tuple[float, int, int, int]:
    """하이라이트 Pass A 전용 무갭(gap_budget=0) 엄격 각운 검증 (파열음 종성·한영 1박자 이중정렬 포함)."""
    if not toks_a or not toks_b:
        return 0.0, 0, 0, 0
    if _is_identical_eojeol(toks_a[-1], toks_b[-1]):
        return 0.0, 0, 0, 0
    tail_a = toks_a[-3:]
    tail_b = toks_b[-3:]
    langs_a = {lg for t in tail_a for lg in t.langs}
    langs_b = {lg for t in tail_b for lg in t.langs}
    use_cross = (
        langs_a != langs_b
        or any(s.is_epenthetic_loan for t in tail_a for s in t.syllables)
        or any(s.is_epenthetic_loan for t in tail_b for s in t.syllables)
    )

    def _eval_seq(use_cross_seq: bool, cross_single: bool) -> tuple[float, int, int, int]:
        seq_a = [s for t in tail_a for s in (t.syls_cross if use_cross_seq else t.syls_std)][-6:]
        seq_b = [s for t in tail_b for s in (t.syls_cross if use_cross_seq else t.syls_std)][-6:]
        k_max = min(len(seq_a), len(seq_b))
        if k_max == 0:
            return 0.0, 0, 0, 0

        matched_total = 0
        matched_stem = 0
        coda_locks = 0
        compat_locks = 0
        sim_sum = 0.0
        for offset in range(1, k_max + 1):
            sa, sb = seq_a[-offset], seq_b[-offset]
            ok, eff_sim = _syl_pair_match(sa, sb, is_anchor=(offset == 1), cross_single_beat=cross_single)
            if not ok:
                break
            matched_total += 1
            sim_sum += eff_sim
            both_tail = sa.is_tail_grammar and sb.is_tail_grammar
            carried_same = bool(sa.carried_stem_coda and sa.carried_stem_coda == sb.carried_stem_coda)
            if not both_tail or carried_same:
                matched_stem += 1
            if (sa.coda_cls != "OPEN" and sa.coda_cls == sb.coda_cls) or carried_same:
                coda_locks += 1
                compat_locks += 1
            elif sa.coda_cls != "OPEN" and sb.coda_cls != "OPEN" and _codas_compatible(sa.coda_cls, sb.coda_cls):
                compat_locks += 1

        if matched_total == 0 or matched_stem == 0:
            return 0.0, 0, 0, 0

        sa1, sb1 = seq_a[-1], seq_b[-1]
        if (
            sa1.lang == "EN"
            and sb1.lang == "EN"
            and sa1.is_unstressed
            and sb1.is_unstressed
            and sa1.coda_cls != sb1.coda_cls
        ):
            return 0.0, 0, 0, 0
        carried_same1 = bool(sa1.carried_stem_coda and sa1.carried_stem_coda == sb1.carried_stem_coda)
        if not _codas_compatible(sa1.coda_cls, sb1.coda_cls) and not carried_same1:
            v1 = vowel_similarity(sa1.vowel_cls, sb1.vowel_cls)
            v2 = vowel_similarity(seq_a[-2].vowel_cls, seq_b[-2].vowel_cls) if matched_total >= 2 else 0.0
            cross_l_bridge = cross_single and sa1.lang != sb1.lang and matched_total >= 3 and coda_locks >= 1
            two_syl_plosive_bridge = (
                matched_total >= 2
                and matched_stem >= 2
                and compat_locks >= 1
                and v1 >= 0.90
                and v2 >= 0.90
            )
            if not cross_l_bridge and not two_syl_plosive_bridge and not (matched_total >= 3 and v2 >= 0.85) and not (matched_total == 2 and coda_locks >= 1 and v2 >= 0.85):
                return 0.0, 0, 0, 0
        elif sa1.coda_cls != sb1.coda_cls and not carried_same1:
            # 파열음 종성 호환(K/T/P): 직전 모음 강일치 요구 ('희극' <-> '희끗')
            v2 = vowel_similarity(seq_a[-2].vowel_cls, seq_b[-2].vowel_cls) if matched_total >= 2 else 0.0
            if matched_total < 2 or v2 < 0.85:
                return 0.0, 0, 0, 0

        avg_sim = round(sim_sum / max(1, matched_total), 4)
        if matched_total >= 3 and (matched_stem >= 2 or (matched_stem >= 1 and coda_locks >= 1)) and avg_sim >= 0.78:
            return avg_sim, matched_total, matched_stem, coda_locks
        if matched_total == 2:
            if matched_stem >= 1 and avg_sim >= 0.80 and (matched_stem >= 2 or coda_locks >= 1):
                return avg_sim, matched_total, matched_stem, max(coda_locks, compat_locks)
            v2_exact = vowel_similarity(seq_a[-2].vowel_cls, seq_b[-2].vowel_cls) >= 0.95
            if (
                matched_stem == 1
                and avg_sim >= 0.95
                and _codas_compatible(sa1.coda_cls, sb1.coda_cls)
                and v2_exact
                and len(toks_a[-1].syls_std) <= 2
                and len(toks_b[-1].syls_std) <= 2
            ):
                return avg_sim, matched_total, matched_stem, coda_locks
        if matched_total == 1 and matched_stem == 1 and avg_sim >= 0.92 and (
            coda_locks >= 1
            or (len(toks_a[-1].syls_std) == 1 and len(toks_b[-1].syls_std) == 1)
        ):
            return avg_sim, matched_total, matched_stem, coda_locks
        return 0.0, 0, 0, 0

    cand_modes = [(use_cross, False)]
    if langs_a != langs_b:
        cand_modes.append((False, True))
    best = (0.0, 0, 0, 0)
    for uc, csb in cand_modes:
        cur = _eval_seq(uc, csb)
        if (cur[1], cur[2], cur[0]) > (best[1], best[2], best[0]):
            best = cur
    return best


def _is_head_tail_mosaic_rhyme(ta: EojeolToken, tb: EojeolToken) -> bool:
    """앞 2음절 어간(받침 잠금 포함)과 끝 모음이 동시에 맞물리는 다음절 모자이크 라임 판별 ('자존심' <-> '자본주의')."""
    sa, sb = ta.syls_std, tb.syls_std
    if not (3 <= len(sa) <= 5 and 3 <= len(sb) <= 5):
        return False
    if _is_identical_eojeol(ta, tb) or ta.is_all_tail or tb.is_all_tail:
        return False
    if sa[0].is_tail_grammar or sb[0].is_tail_grammar or sa[1].is_tail_grammar or sb[1].is_tail_grammar:
        return False
    if vowel_similarity(sa[0].vowel_cls, sb[0].vowel_cls) < 0.90:
        return False
    if vowel_similarity(sa[1].vowel_cls, sb[1].vowel_cls) < 0.90:
        return False
    coda_locked_head = any(
        sa[k].coda_cls != "OPEN" and sa[k].coda_cls == sb[k].coda_cls
        for k in (0, 1)
    )
    if not coda_locked_head:
        return False
    if vowel_similarity(sa[-1].vowel_cls, sb[-1].vowel_cls) < 0.85:
        return False
    return True


def _bar_end_bend_key(tok: EojeolToken) -> tuple[str, str, str] | None:
    """각운 위치에서 모음 벤딩(ㅗ/ㅓ/ㅜ)과 자음 조음 위치 브리지를 공유하는 2음절+ 체인 키."""
    if tok.is_all_tail or not tok.syllables or tok.syllables[-1].is_tail_grammar:
        return None
    if tok.text.lower() in _WEAK_INTERNAL_FILLERS:
        return None
    seq = tok.syls_cross
    if len(seq) < 2:
        return None
    s_prev, s_last = seq[-2], seq[-1]
    if s_last.vowel_cls not in {"O", "EO", "U", "OW"}:
        return None
    bend_fam = "BACK_BEND"

    kr_chos = {s.raw_cho for s in tok.syllables[1:] if s.lang == "KR" and s.raw_cho}
    codas = {s.coda_cls for s in seq[-2:] if s.coda_cls != "OPEN"}
    en_word = re.sub(r"[^a-z]", "", tok.text.lower())
    m_v = re.search(r"[aeiouy]+(.*)", en_word)
    en_tail_cons = set(re.sub(r"[aeiouy]", "", m_v.group(1))) if m_v else set()

    if (kr_chos & {"ㅂ", "ㅃ", "ㅍ", "ㅁ"}) or (codas & {"P", "M"}) or (en_tail_cons & {"p", "b", "f", "v", "m"}):
        bridge_cls = "LABIAL"
    elif (kr_chos & {"ㄱ", "ㄲ", "ㅋ"}) or (codas & {"K", "NG"}) or (en_tail_cons & {"k", "g", "c", "x"}):
        bridge_cls = "VELAR"
    elif (kr_chos & {"ㄷ", "ㄸ", "ㅌ", "ㅅ", "ㅆ", "ㅈ", "ㅉ", "ㅊ", "ㄴ", "ㄹ"}) or (codas & {"T", "N", "L"}) or (en_tail_cons & {"t", "d", "s", "z", "n", "l", "r"}):
        bridge_cls = "CORONAL"
    else:
        return None
    return (s_prev.vowel_cls, bend_fam, bridge_cls)


def _compute_features_and_highlights(
    raw_lines: list[str],
    eval_lines: list[str],
    wildcard_flags: list[bool],
    emb_map: dict[str, np.ndarray],
    lang: str = "ko",
) -> dict[str, Any]:
    n_lines = len(eval_lines)
    line_eojeols = [tokenize_eojeols(raw_lines[i], line_idx=i) for i in range(n_lines)]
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
    highlight_partner_score = [0.0] * n_lines
    highlight_partner_stem = [0] * n_lines
    highlight_partner_idx = [-1] * n_lines
    bar_cliche_hits = [False] * n_lines
    bar_self_hits = [False] * n_lines
    rhyme_adj: dict[int, list[int]] = {i: [] for i in range(n_lines)}
    highlight_adj: dict[int, list[int]] = {i: [] for i in range(n_lines)}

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
    line_tail_langs = [{lg for t in line_eojeols[k][-3:] for lg in t.langs} for k in range(n_lines)]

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
            cross_langs = bool(line_tail_langs[i] and line_tail_langs[j] and line_tail_langs[i] != line_tail_langs[j])
            if sc >= 0.52 or ms >= 2 or cross_langs:
                hl_sim, hl_tot, hl_stem, _ = _score_highlight_end_pair(line_eojeols[i], line_eojeols[j])
                if hl_sim > 0.0 and (sc >= 0.52 or ms >= 2 or (hl_sim >= 0.82 and hl_tot >= 3)):
                    hl_rank = max(sc, hl_sim)
                    eff_hl_ms = max(ms, hl_stem)
                    if hl_rank > highlight_partner_score[i]:
                        highlight_partner_score[i] = hl_rank
                        highlight_partner_idx[i] = j
                    if hl_rank > highlight_partner_score[j]:
                        highlight_partner_score[j] = hl_rank
                        highlight_partner_idx[j] = i
                    highlight_partner_stem[i] = max(highlight_partner_stem[i], eff_hl_ms)
                    highlight_partner_stem[j] = max(highlight_partner_stem[j], eff_hl_ms)
                    highlight_adj[i].append(j)
                    highlight_adj[j].append(i)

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
        if line_group_ids[i] == -1 and highlight_adj[i]:
            stack = [i]
            line_group_ids[i] = gid
            while stack:
                cur = stack.pop()
                for nxt in highlight_adj[cur]:
                    if line_group_ids[nxt] == -1:
                        line_group_ids[nxt] = gid
                        stack.append(nxt)
            gid += 1

    # 각 마디 어절 단위 다중 하이라이트 스팬 추출 (Pass A: 줄 간 각운 / Pass B: 줄 간 중간운 / Pass C: 한 줄 내 연속·내부 라임)
    line_tok_counts = [Counter(t.text.lower() for t in toks) for toks in line_eojeols]
    raw_spans_by_line: list[list[dict[str, Any]]] = [[] for _ in range(n_lines)]
    next_gid = max((g for g in line_group_ids if g >= 0), default=-1) + 1

    def _overlaps_existing(line_i: int, st: int, ed: int) -> bool:
        return any(not (ed <= sp["start"] or st >= sp["end"]) for sp in raw_spans_by_line[line_i])

    def _is_filler_or_repeated(line_i: int, tk: EojeolToken) -> bool:
        tl = tk.text.lower()
        return (
            tl in _WEAK_INTERNAL_FILLERS
            or tk.is_all_tail
            or (line_tok_counts[line_i].get(tl, 0) >= 2 and len(tk.syllables) <= 1)
        )

    def _find_overlapping_span(line_i: int, st: int, ed: int) -> dict[str, Any] | None:
        for sp in raw_spans_by_line[line_i]:
            if not (ed <= sp["start"] or st >= sp["end"]):
                return sp
        return None

    # Pass A: 줄 간 각운(end) 스팬
    for idx in range(n_lines):
        g = line_group_ids[idx]
        partner = highlight_partner_idx[idx]
        if wildcard_flags[idx] or g < 0 or partner < 0:
            continue
        color = RHYME_PALETTE[g % len(RHYME_PALETTE)]
        end_span = _extract_interline_end_span(
            line_eojeols[idx],
            line_eojeols[partner],
            group_id=g,
            color=color,
            matched_stem_syllables=highlight_partner_stem[idx],
        )
        if end_span is not None and end_span["end"] > end_span["start"]:
            # 반복 조사/부사 어절(예: '위를')이 앞쪽에 함께 묶인 경우 끝 어절만 깔끔하게 유지
            covered = [
                tk for tk in line_eojeols[idx]
                if not (tk.end <= end_span["start"] or tk.start >= end_span["end"])
            ]
            while len(covered) >= 2 and _is_filler_or_repeated(idx, covered[0]):
                if len(covered) == 2 and covered[0].langs == {"EN"} and covered[1].langs == {"EN"}:
                    break
                covered.pop(0)
                end_span["start"] = covered[0].start
            raw_spans_by_line[idx].append(end_span)

    # Pass A_slant: 연속 4마디 끝자리 한정 모음 벤딩(ㅗ/ㅓ/ㅜ) · 조음 브리지 3마디+ 체인
    bend_keys = [
        _bar_end_bend_key(line_eojeols[i][-1]) if (not wildcard_flags[i] and line_eojeols[i]) else None
        for i in range(n_lines)
    ]
    for w0 in range(max(1, n_lines - 2)):
        w_end = min(n_lines, w0 + 4)
        key_buckets: dict[tuple[str, str, str], list[int]] = {}
        for b_i in range(w0, w_end):
            bk = bend_keys[b_i]
            if bk is not None:
                key_buckets.setdefault(bk, []).append(b_i)
        for idxs in key_buckets.values():
            if len(idxs) < 3:
                continue
            distinct_norms = {line_eojeols[b_i][-1].norm_key for b_i in idxs if line_eojeols[b_i]}
            if len(distinct_norms) < 2:
                continue
            existing_gid = next((line_group_ids[b_i] for b_i in idxs if line_group_ids[b_i] >= 0), -1)
            if existing_gid >= 0:
                gid_slant = existing_gid
            else:
                gid_slant = next_gid
                next_gid += 1
            color_slant = RHYME_PALETTE[gid_slant % len(RHYME_PALETTE)]
            for b_i in idxs:
                if line_group_ids[b_i] < 0:
                    line_group_ids[b_i] = gid_slant
                best_partner_score[b_i] = max(best_partner_score[b_i], 0.58)
                if best_partner_idx[b_i] < 0:
                    others = [o for o in idxs if o != b_i]
                    if others:
                        best_partner_idx[b_i] = min(others, key=lambda o: abs(o - b_i))
                last_tk = line_eojeols[b_i][-1]
                if not _overlaps_existing(b_i, last_tk.start, last_tk.end):
                    raw_spans_by_line[b_i].append(
                        {
                            "start": last_tk.start,
                            "end": last_tk.end,
                            "group_id": gid_slant,
                            "color": color_slant,
                            "kind": "slant",
                            "matched_stem_syllables": 2,
                        }
                    )
                    slant_hits += 1

    # Pass A2: 띄어쓰기 초월 구문(1~3어절) & 인접 마디 꼬리물기(chain) 라임 스팬
    line_phrases = [_build_phrase_windows(line_eojeols[i], raw_lines[i]) for i in range(n_lines)]
    for i in range(n_lines - 1):
        j = i + 1
        if wildcard_flags[i] or wildcard_flags[j] or not line_phrases[i] or not line_phrases[j]:
            continue
        cands: list[tuple[tuple[int, int, int, float], PhraseWindow, PhraseWindow]] = []
        for pa in line_phrases[i]:
            for pb in line_phrases[j]:
                is_multi = (pa.eidx_end > pa.eidx_start) or (pb.eidx_end > pb.eidx_start)
                avg_sim, m_tot, m_stem, coda_locks = _phrase_pair_score(
                    pa, pb, line_eojeols[i], line_eojeols[j]
                )
                if avg_sim <= 0.0:
                    continue
                if not is_multi and m_tot < 3:
                    continue
                if not is_multi and (len(pa.syls_std) >= 4 or len(pb.syls_std) >= 4) and m_stem < 3:
                    continue
                cands.append(((m_tot, m_stem, coda_locks, avg_sim), pa, pb))
        cands.sort(key=lambda x: x[0], reverse=True)
        for _, pa, pb in cands:
            sp_a = _find_overlapping_span(i, pa.start, pa.end)
            sp_b = _find_overlapping_span(j, pb.start, pb.end)
            if sp_a is not None and sp_b is not None:
                continue
            if sp_a is not None:
                if not (pa.start == sp_a["start"] and pa.end == sp_a["end"]):
                    continue
                raw_spans_by_line[j].append(
                    {"start": pb.start, "end": pb.end, "group_id": sp_a["group_id"], "color": sp_a["color"], "kind": "chain"}
                )
            elif sp_b is not None:
                if not (pb.start == sp_b["start"] and pb.end == sp_b["end"]):
                    continue
                raw_spans_by_line[i].append(
                    {"start": pa.start, "end": pa.end, "group_id": sp_b["group_id"], "color": sp_b["color"], "kind": "chain"}
                )
            else:
                gid_ch = next_gid
                next_gid += 1
                ch_color = RHYME_PALETTE[gid_ch % len(RHYME_PALETTE)]
                kind_lbl = "chain" if (pa.eidx_end >= len(line_eojeols[i]) - 1 or pb.eidx_end >= len(line_eojeols[j]) - 1) else "mid"
                raw_spans_by_line[i].append(
                    {"start": pa.start, "end": pa.end, "group_id": gid_ch, "color": ch_color, "kind": kind_lbl}
                )
                raw_spans_by_line[j].append(
                    {"start": pb.start, "end": pb.end, "group_id": gid_ch, "color": ch_color, "kind": kind_lbl}
                )

    def _coda_sym_ok(tk_a: EojeolToken, tk_b: EojeolToken, m_tot_v: int, coda_locks_v: int) -> bool:
        """중간운/내부운 끝 음절 받침 유무·종성이 어긋날 때 최소 1개 이상 잠금과 직전 모음 일치를 요구한다."""
        sa1, sb1 = tk_a.syllables[-1], tk_b.syllables[-1]
        carried1 = bool(sa1.carried_stem_coda and sa1.carried_stem_coda == sb1.carried_stem_coda)
        if sa1.coda_cls == sb1.coda_cls or carried1:
            return True
        if sa1.coda_cls in _NASAL_CODAS and sb1.coda_cls in _NASAL_CODAS and vowel_similarity(sa1.vowel_cls, sb1.vowel_cls) >= 0.90:
            return True
        if coda_locks_v < 1 or sa1.is_tail_grammar != sb1.is_tail_grammar:
            return False
        if m_tot_v >= 2 and len(tk_a.syllables) >= 2 and len(tk_b.syllables) >= 2:
            if vowel_similarity(tk_a.syllables[-2].vowel_cls, tk_b.syllables[-2].vowel_cls) < 0.85:
                return False
        return True

    # Pass B: 줄 간 중간운(mid) 스팬 (인접 마디 모자이크/중간운 + 2~3마디 간 3음절 정밀 중간운)
    for i in range(n_lines - 1):
        if wildcard_flags[i] or len(line_eojeols[i]) < 2:
            continue
        for ta in line_eojeols[i]:
            if ta.is_all_tail or _is_filler_or_repeated(i, ta) or _overlaps_existing(i, ta.start, ta.end):
                continue
            best_j = -1
            best_tb = None
            best_pair = (0.0, 0, 0)
            for j in range(i + 1, min(n_lines, i + 4)):
                if wildcard_flags[j] or len(line_eojeols[j]) < 2:
                    continue
                for tb in line_eojeols[j]:
                    if tb.is_all_tail or _is_filler_or_repeated(j, tb) or _overlaps_existing(j, tb.start, tb.end):
                        continue
                    is_mosaic = (j == i + 1) and _is_head_tail_mosaic_rhyme(ta, tb)
                    if j > i + 1:
                        # 원거리 줄 간 중간운은 3음절 이상 정밀 일치만 허용
                        if abs(ta.idx - tb.idx) > 2:
                            continue
                        end_ok = _syl_pair_match(ta.syllables[-1], tb.syllables[-1], is_anchor=True)[0] or (
                            ta.syllables[-1].is_tail_grammar and tb.syllables[-1].is_tail_grammar
                        )
                        if not end_ok:
                            continue
                        sc, m_tot, m_stem = _eojeol_pair_score(ta, tb)
                        cov = m_tot / max(1, len(ta.syllables), len(tb.syllables))
                        c_locks = sum(
                            1
                            for sa, sb in zip(ta.syllables[-m_tot:], tb.syllables[-m_tot:])
                            if (sa.coda_cls != "OPEN" and sa.coda_cls == sb.coda_cls)
                            or (sa.carried_stem_coda and sa.carried_stem_coda == sb.carried_stem_coda)
                        )
                        if m_tot >= 3 and m_stem >= 2 and sc >= 0.92 and cov >= 0.75 and _coda_sym_ok(ta, tb, m_tot, c_locks):
                            if (m_stem, sc, m_tot) > (best_pair[2], best_pair[0], best_pair[1]):
                                best_pair = (sc, m_tot, m_stem)
                                best_tb = tb
                                best_j = j
                    elif is_mosaic:
                        if abs(ta.idx - tb.idx) > 3:
                            continue
                        cand_tuple = (0.95, min(len(ta.syllables), len(tb.syllables)), 3)
                        if (cand_tuple[2], cand_tuple[0], cand_tuple[1]) > (best_pair[2], best_pair[0], best_pair[1]):
                            best_pair = cand_tuple
                            best_tb = tb
                            best_j = j
                    else:
                        if abs(ta.idx - tb.idx) > 2:
                            continue
                        end_ok = _syl_pair_match(ta.syllables[-1], tb.syllables[-1], is_anchor=True)[0] or (
                            ta.syllables[-1].is_tail_grammar and tb.syllables[-1].is_tail_grammar
                        )
                        if not end_ok:
                            continue
                        sc, m_tot, m_stem = _eojeol_pair_score(ta, tb)
                        cov = m_tot / max(1, len(ta.syllables), len(tb.syllables))
                        c_locks = sum(
                            1
                            for sa, sb in zip(ta.syllables[-m_tot:], tb.syllables[-m_tot:])
                            if (sa.coda_cls != "OPEN" and sa.coda_cls == sb.coda_cls)
                            or (sa.carried_stem_coda and sa.carried_stem_coda == sb.carried_stem_coda)
                        )
                        if m_stem >= 2 and sc >= 0.88 and cov >= 0.60 and _coda_sym_ok(ta, tb, m_tot, c_locks):
                            if (m_stem, sc, m_tot) > (best_pair[2], best_pair[0], best_pair[1]):
                                best_pair = (sc, m_tot, m_stem)
                                best_tb = tb
                                best_j = j
            if best_tb is not None and best_j >= 0:
                gid_mid = next_gid
                next_gid += 1
                mid_color = RHYME_PALETTE[gid_mid % len(RHYME_PALETTE)]
                raw_spans_by_line[i].append(
                    {"start": ta.start, "end": ta.end, "group_id": gid_mid, "color": mid_color, "kind": "mid"}
                )
                raw_spans_by_line[best_j].append(
                    {"start": best_tb.start, "end": best_tb.end, "group_id": gid_mid, "color": mid_color, "kind": "mid"}
                )

    # Pass C: 한 줄 내 구문(2~3어절) + 단일 어절 연속/내부 라임(internal) 스팬
    intra_rhyme_pairs = 0
    for idx in range(n_lines):
        toks = line_eojeols[idx]
        if wildcard_flags[idx] or len(toks) < 2:
            continue

        # C-1: 한 줄 내 구문 간 라임 (예: '배를 벌건' <-> '몇백억을 벌건')
        phrases_here = [p for p in line_phrases[idx] if p.eidx_end > p.eidx_start]
        intra_p_cands: list[tuple[tuple[int, int, int, float], PhraseWindow, PhraseWindow]] = []
        for a_p_i in range(len(phrases_here)):
            pa = phrases_here[a_p_i]
            for b_p_i in range(a_p_i + 1, len(phrases_here)):
                pb = phrases_here[b_p_i]
                if pa.eidx_end >= pb.eidx_start:
                    continue
                avg_sim, m_tot, m_stem, coda_locks = _phrase_pair_score(pa, pb, toks, toks)
                if m_tot >= 3 and m_stem >= 2 and avg_sim >= 0.72:
                    intra_p_cands.append(((m_tot, m_stem, coda_locks, avg_sim), pa, pb))
        intra_p_cands.sort(key=lambda x: x[0], reverse=True)
        for _, pa, pb in intra_p_cands:
            sp_a = _find_overlapping_span(idx, pa.start, pa.end)
            sp_b = _find_overlapping_span(idx, pb.start, pb.end)
            if sp_a is not None and sp_b is not None:
                continue
            if sp_a is not None and pa.start == sp_a["start"] and pa.end == sp_a["end"]:
                raw_spans_by_line[idx].append(
                    {"start": pb.start, "end": pb.end, "group_id": sp_a["group_id"], "color": sp_a["color"], "kind": "internal"}
                )
                intra_rhyme_pairs += 1
            elif sp_b is not None and pb.start == sp_b["start"] and pb.end == sp_b["end"]:
                raw_spans_by_line[idx].append(
                    {"start": pa.start, "end": pa.end, "group_id": sp_b["group_id"], "color": sp_b["color"], "kind": "internal"}
                )
                intra_rhyme_pairs += 1
            elif sp_a is None and sp_b is None:
                gid_ip = next_gid
                next_gid += 1
                ip_color = RHYME_PALETTE[gid_ip % len(RHYME_PALETTE)]
                raw_spans_by_line[idx].append(
                    {"start": pa.start, "end": pa.end, "group_id": gid_ip, "color": ip_color, "kind": "internal"}
                )
                raw_spans_by_line[idx].append(
                    {"start": pb.start, "end": pb.end, "group_id": gid_ip, "color": ip_color, "kind": "internal"}
                )
                intra_rhyme_pairs += 1

        end_spans_here = [sp for sp in raw_spans_by_line[idx] if sp.get("kind") in {"end", "slant"}]

        def _inside_end_span_allow(tk: EojeolToken, sc_val: float, m_tot_val: int, partner: EojeolToken) -> bool:
            """기존 각운 스팬과 겹칠 때는 각운 핵심 어절과 2음절 이상+모음결이 맞물릴 때만 같은 그룹으로 병합."""
            for esp in end_spans_here:
                if not (tk.end <= esp["start"] or tk.start >= esp["end"]):
                    cov = [t for t in toks if not (t.end <= esp["start"] or t.start >= esp["end"])]
                    if not cov or m_tot_val < 2 or len(tk.syllables) < 2 or len(partner.syllables) < 2:
                        return False
                    v1 = vowel_similarity(tk.syllables[-1].vowel_cls, partner.syllables[-1].vowel_cls)
                    v2 = vowel_similarity(tk.syllables[-2].vowel_cls, partner.syllables[-2].vowel_cls)
                    if tk.idx == cov[-1].idx:
                        return v1 >= 0.85 and v2 >= 0.70
                    if len(cov) >= 2 and len(cov[-1].syllables) == 1 and tk.idx in {t.idx for t in cov[:-1] if not t.is_all_tail}:
                        return v1 >= 0.85 and v2 >= 0.85
                    return False
            return True

        intra_adj: dict[int, list[int]] = {k: [] for k in range(len(toks))}
        for a_i in range(len(toks)):
            if toks[a_i].is_all_tail or _is_filler_or_repeated(idx, toks[a_i]):
                continue
            for b_i in range(a_i + 1, min(len(toks), a_i + 5)):
                if toks[b_i].is_all_tail or _is_filler_or_repeated(idx, toks[b_i]):
                    continue
                if _is_head_tail_mosaic_rhyme(toks[a_i], toks[b_i]):
                    overlaps_end_a = any(not (toks[a_i].end <= esp["start"] or toks[a_i].start >= esp["end"]) for esp in end_spans_here)
                    overlaps_end_b = any(not (toks[b_i].end <= esp["start"] or toks[b_i].start >= esp["end"]) for esp in end_spans_here)
                    if not overlaps_end_a and not overlaps_end_b:
                        intra_adj[a_i].append(b_i)
                        intra_adj[b_i].append(a_i)
                        continue
                sc, m_tot, m_stem = _eojeol_pair_score(toks[a_i], toks[b_i])
                max_len = max(len(toks[a_i].syllables), len(toks[b_i].syllables))
                if toks[a_i].langs != toks[b_i].langs and max_len >= 4 and m_tot < 3:
                    continue
                syl_len_diff = abs(len(toks[a_i].syllables) - len(toks[b_i].syllables))
                cov = m_tot / max(1, max_len)
                ok_intra = (
                    (m_stem >= 2 and sc >= 0.85 and cov >= 0.55)
                    or (
                        m_tot >= 2
                        and m_stem >= 1
                        and sc >= 0.92
                        and len(toks[a_i].syllables) <= 3
                        and len(toks[b_i].syllables) <= 3
                        and syl_len_diff <= 1
                    )
                )
                last_coda_locks = sum(
                    1
                    for sa, sb in zip(toks[a_i].syllables[-m_tot:], toks[b_i].syllables[-m_tot:])
                    if (sa.coda_cls != "OPEN" and sa.coda_cls == sb.coda_cls)
                    or (sa.carried_stem_coda and sa.carried_stem_coda == sb.carried_stem_coda)
                    or (sa.coda_cls != "OPEN" and sb.coda_cls != "OPEN" and _codas_compatible(sa.coda_cls, sb.coda_cls))
                )
                asym_tail_open = (
                    m_tot <= 2
                    and max_len >= 3
                    and last_coda_locks == 0
                    and (toks[a_i].syllables[-1].is_tail_grammar or toks[b_i].syllables[-1].is_tail_grammar)
                )
                if ok_intra and not asym_tail_open and _coda_sym_ok(toks[a_i], toks[b_i], m_tot, last_coda_locks):
                    if (
                        _inside_end_span_allow(toks[a_i], sc, m_tot, toks[b_i])
                        and _inside_end_span_allow(toks[b_i], sc, m_tot, toks[a_i])
                    ):
                        intra_adj[a_i].append(b_i)
                        intra_adj[b_i].append(a_i)

        visited_tok: set[int] = set()
        non_end_clusters: list[tuple[int, list[int]]] = []
        for a_i in range(len(toks)):
            if a_i in visited_tok or not intra_adj[a_i]:
                continue
            cluster: list[int] = []
            stack = [a_i]
            visited_tok.add(a_i)
            while stack:
                cur = stack.pop()
                cluster.append(cur)
                for nxt in intra_adj[cur]:
                    if nxt not in visited_tok:
                        visited_tok.add(nxt)
                        stack.append(nxt)
            if len(cluster) < 2:
                continue

            # 기존 스팬(각운/중간운)과 겹치는 어절이 있으면 해당 그룹으로 병합, 없으면 새 내부 그룹 후보로 보관
            reuse_gid = None
            reuse_color = None
            for t_idx in cluster:
                tk = toks[t_idx]
                for sp in raw_spans_by_line[idx]:
                    if not (tk.end <= sp["start"] or tk.start >= sp["end"]):
                        reuse_gid = sp["group_id"]
                        reuse_color = sp["color"]
                        break
                if reuse_gid is not None:
                    break

            if reuse_gid is not None:
                intra_rhyme_pairs += len(cluster) - 1
                for t_idx in sorted(cluster):
                    tk = toks[t_idx]
                    if not _overlaps_existing(idx, tk.start, tk.end):
                        raw_spans_by_line[idx].append(
                            {
                                "start": tk.start,
                                "end": tk.end,
                                "group_id": reuse_gid,
                                "color": reuse_color,
                                "kind": "internal",
                            }
                        )
            else:
                syl_weight = sum(len(toks[t_i].syllables) for t_i in cluster)
                non_end_clusters.append((syl_weight, sorted(cluster)))

        # 과도한 도배 방지: 한 줄 내 독립 내부 그룹은 음절 가중치 TOP 2까지만 노출
        non_end_clusters.sort(reverse=True)
        for _, cluster in non_end_clusters[:2]:
            intra_rhyme_pairs += len(cluster) - 1
            gid_in = next_gid
            next_gid += 1
            color_in = RHYME_PALETTE[gid_in % len(RHYME_PALETTE)]
            for t_idx in cluster:
                tk = toks[t_idx]
                if not _overlaps_existing(idx, tk.start, tk.end):
                    raw_spans_by_line[idx].append(
                        {
                            "start": tk.start,
                            "end": tk.end,
                            "group_id": gid_in,
                            "color": color_in,
                            "kind": "internal",
                        }
                    )

    # 1차 정규화(비겹침) 후 그룹 재인덱싱 (A, B, C...) 및 모음 설계도 생성
    norm_spans_by_line: list[list[dict[str, Any]]] = []
    group_occurrences: dict[int, list[tuple[int, dict[str, Any]]]] = {}
    for idx in range(n_lines):
        raw_ln = raw_lines[idx]
        candidates = [
            {
                **sp,
                "start": max(0, int(sp["start"])),
                "end": min(len(raw_ln), int(sp["end"])),
            }
            for sp in raw_spans_by_line[idx]
            if int(sp["end"]) > int(sp["start"])
        ]
        candidates.sort(key=lambda sp: (sp["start"], -(sp["end"] - sp["start"])))
        clean_spans: list[dict[str, Any]] = []
        for sp in candidates:
            if not clean_spans or sp["start"] >= clean_spans[-1]["end"]:
                clean_spans.append(sp)
                group_occurrences.setdefault(int(sp["group_id"]), []).append((idx, sp))
        norm_spans_by_line.append(clean_spans)

    # 2개 이상 스팬이 연결된 유효 그룹만 채택하고 각운(end) 전부 + 상위 비각운(빈 마디 강한 라임 구제 포함) 노출
    def _group_syl_len(old_g: int) -> int:
        return sum(
            sum(
                len(tk.syllables)
                for tk in line_eojeols[b_i]
                if not (tk.end <= sp["start"] or tk.start >= sp["end"])
            )
            for b_i, sp in group_occurrences[old_g]
        )

    def _group_rank_key(old_g: int) -> tuple[int, int, int, tuple[int, int]]:
        items = group_occurrences[old_g]
        is_non_end = 0 if any(sp.get("kind") in {"end", "slant"} for _, sp in items) else 1
        first_pos = min((b_i, sp["start"]) for b_i, sp in items)
        return (is_non_end, -_group_syl_len(old_g), -len(items), first_pos)

    valid_gids = [
        old_g for old_g, items in group_occurrences.items()
        if len(items) >= 2
    ]
    valid_gids.sort(key=_group_rank_key)
    end_gids = [g for g in valid_gids if any(sp.get("kind") in {"end", "slant"} for _, sp in group_occurrences[g])]
    non_end_gids = [g for g in valid_gids if g not in end_gids]
    if n_lines >= 13:
        base_max_groups, rescue_cap = 7, 8
    elif n_lines >= 9:
        base_max_groups, rescue_cap = 6, 7
    elif n_lines >= 6:
        base_max_groups, rescue_cap = 4, 5
    else:
        base_max_groups, rescue_cap = 3, 5
    max_groups = max(base_max_groups, len(end_gids))
    kept_gids = end_gids + non_end_gids[: max(0, max_groups - len(end_gids))]
    covered_bars = {b_i for g in kept_gids for b_i, _ in group_occurrences[g]}
    rescue_cands = sorted(
        (g for g in non_end_gids if g not in kept_gids),
        key=lambda g: (
            0 if len({b_i for b_i, _ in group_occurrences[g]}) >= 2 else 1,
            -_group_syl_len(g),
        ),
    )
    for g in rescue_cands:
        if len(kept_gids) >= rescue_cap:
            break
        g_bars = {b_i for b_i, _ in group_occurrences[g]}
        if g_bars and g_bars.isdisjoint(covered_bars) and _group_syl_len(g) >= 6:
            kept_gids.append(g)
            covered_bars |= g_bars
    kept_gids.sort(
        key=lambda old_g: (
            0 if any(sp.get("kind") in {"end", "slant"} for _, sp in group_occurrences[old_g]) else 1,
            min((b_i, sp["start"]) for b_i, sp in group_occurrences[old_g]),
        )
    )
    gid_remap = {old_g: new_i for new_i, old_g in enumerate(kept_gids)}

    rhyme_groups: list[dict[str, Any]] = []
    group_meta_map: dict[int, dict[str, Any]] = {}
    for old_g, new_g in gid_remap.items():
        items = group_occurrences[old_g]
        label = GROUP_LABELS[new_g % len(GROUP_LABELS)]
        color = RHYME_PALETTE[new_g % len(RHYME_PALETTE)]
        vowel_pattern, syl_depth = _compute_group_vowel_pattern(items, line_eojeols, lang=lang)
        examples: list[str] = []
        seen_ex: set[str] = set()
        bar_indices: list[int] = []
        for b_i, sp in sorted(items, key=lambda x: (0 if x[1].get("kind") in {"end", "slant"} else 1, x[0], x[1]["start"])):
            seg = raw_lines[b_i][sp["start"]:sp["end"]]
            if seg and seg.lower() not in seen_ex:
                seen_ex.add(seg.lower())
                examples.append(seg)
            if b_i not in bar_indices:
                bar_indices.append(b_i)
        kinds = {sp.get("kind", "end") for _, sp in items}
        g_kind = "end" if "end" in kinds else ("slant" if "slant" in kinds else ("chain" if "chain" in kinds else ("mid" if "mid" in kinds else "internal")))
        meta = {
            "group_id": new_g,
            "label": label,
            "color": color,
            "vowel_pattern": vowel_pattern,
            "syllable_depth": syl_depth,
            "kind": g_kind,
            "examples": examples[:4],
            "bar_indices": bar_indices,
        }
        rhyme_groups.append(meta)
        group_meta_map[new_g] = meta

    line_highlights: list[dict[str, Any]] = []
    for idx in range(n_lines):
        raw_ln = raw_lines[idx]
        spans: list[dict[str, Any]] = []
        for sp in norm_spans_by_line[idx]:
            old_g = int(sp["group_id"])
            if old_g not in gid_remap:
                continue
            new_g = gid_remap[old_g]
            gm = group_meta_map[new_g]
            spans.append(
                {
                    **sp,
                    "group_id": new_g,
                    "group_label": gm["label"],
                    "color": gm["color"],
                    "vowel_pattern": gm["vowel_pattern"],
                }
            )

        end_sp = next((sp for sp in spans if sp.get("kind") in {"end", "slant"}), None)
        if end_sp is not None:
            g = end_sp["group_id"]
            color = end_sp["color"]
        elif spans:
            g = spans[0]["group_id"]
            color = spans[0]["color"]
        else:
            g = -1
            color = None

        has_intra_or_mid = any(sp.get("kind") in {"internal", "mid", "chain"} for sp in spans)
        has_multi_word_span = any(" " in raw_ln[sp["start"]:sp["end"]].strip() for sp in spans)
        if bar_self_hits[idx] and best_partner_score[idx] < 0.45 and not has_intra_or_mid and not has_multi_word_span:
            warn = "self_rhyme"
        elif bar_cliche_hits[idx] and best_partner_score[idx] < 0.45:
            warn = "cliche"
        elif best_partner_score[idx] < 0.45 and not wildcard_flags[idx] and not has_intra_or_mid:
            warn = "weak"
        else:
            warn = None

        line_highlights.append(
            {
                "line_index": idx,
                "text": raw_ln,
                "syllable_count": syl_counts[idx],
                "group_id": g,
                "group_label": group_meta_map[g]["label"] if g in group_meta_map else None,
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
        "line_eojeols": line_eojeols,
        "bars": line_highlights,
        "rhyme_groups": rhyme_groups,
        "intra_rhyme_pairs": intra_rhyme_pairs,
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
            if wl in seen_picks or wl in used_words or wl in _SUGGESTION_BLOCKLIST:
                continue
            if any(blk in wl for blk in _SUGGESTION_BLOCKLIST if len(blk) >= 2):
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


def _eojeol_vowel_hint(tk: EojeolToken, lang: str) -> str:
    syls = [s for s in tk.syls_std[-3:]]
    disp = VOWEL_DISPLAY_EN if (lang == "en" and tk.langs == {"EN"}) else VOWEL_DISPLAY_KR
    return "-".join(disp.get(s.vowel_cls, s.vowel_cls) for s in syls)


def _build_pinpoint_coaching(
    fe: dict[str, float],
    bars: list[dict[str, Any]],
    rhyme_groups: list[dict[str, Any]],
    line_eojeols: list[list[EojeolToken]],
    intra_rhyme_pairs: int,
    flow_diag: dict[str, Any],
    lang: str,
) -> tuple[str, str, list[dict[str, Any]], str | None]:
    """점수 없이 데모 가사의 현재 라임 결과 살릴 포인트를 짚어주고, 어미 반복 참고 메모(subtle_hint)를 생성한다."""
    is_en = lang == "en"
    sps = float(flow_diag.get("syllables_per_sec", 3.8))
    pocket_code = flow_diag.get("pocket_code", "optimal")
    if fe.get("cross_lingual_rhyme_rate", 0.0) >= 0.20:
        style_label = "Cross-Lingual Hip-Hop" if is_en else "한·영 교차 힙합"
    elif intra_rhyme_pairs >= 2 and fe.get("multi_syllable_stem_rate", 0.0) >= 0.25:
        style_label = "Tight Multisyllabic BoomBap" if is_en else "타이트한 다음절 붐뱁"
    elif intra_rhyme_pairs >= 1:
        style_label = "Internal-Rhyme BoomBap" if is_en else "연속 내부 라임 붐뱁"
    elif fe.get("multi_syllable_stem_rate", 0.0) >= 0.25:
        style_label = "Punchline BoomBap" if is_en else "펀치라인 붐뱁"
    elif sps >= 5.5:
        style_label = "Double-Time Flow" if is_en else "더블타임 · 속사포 플로우"
    elif pocket_code == "laidback":
        style_label = "Laid-Back Melodic Flow" if is_en else "여백 · 멜로딕 플로우"
    else:
        style_label = "Narrative Groove Flow" if is_en else "서사 · 리듬 중심 플로우"

    # --- 선택적 "💡 여기서 라임을 더 살려볼 수도 있어요" upgrade_spots 생성 (8마디 이하 최대 2개, 9~16마디 최대 3개) ---
    upgrade_spots: list[dict[str, Any]] = []
    seen_bar_spots: set[int] = set()
    spot_cap = 3 if len(bars) >= 9 else 2

    def _add_spot(bar_i: int, tag: str, focus_text: str, target_vowel: str, aha_message: str) -> None:
        if bar_i in seen_bar_spots or len(upgrade_spots) >= spot_cap:
            return
        seen_bar_spots.add(bar_i)
        upgrade_spots.append(
            {
                "bar_index": bar_i,
                "tag": tag,
                "focus_text": focus_text,
                "target_vowel": target_vowel,
                "aha_message": aha_message,
            }
        )

    # 1) ? 와일드카드 마디
    for b in bars:
        if b.get("has_wildcard"):
            idx = b["line_index"]
            suggs = b.get("suggestions") or []
            sugg_str = " · ".join(suggs[:3])
            _add_spot(
                idx,
                "? Fill Blank" if is_en else "? 빈칸 채우기",
                "?",
                b.get("anchor_label", ""),
                (
                    f"Bar {idx+1} ends with ? — tap one of [{sugg_str}] below to lock the rhyme immediately."
                    if is_en
                    else f"{idx+1}번 마디 끝(?)에 아래 추천 단어 [{sugg_str}] 중 하나를 눌러 바로 채워보세요."
                ),
            )

    # 2) 어미만 반복된 마디 (cliche)
    cliche_bars = [b for b in bars if b.get("bar_warning") == "cliche" and not b.get("has_wildcard")]
    if cliche_bars:
        b0 = cliche_bars[0]
        i0 = b0["line_index"]
        end_w0 = line_eojeols[i0][-1].text if line_eojeols[i0] else b0["text"]
        partner_i = b0.get("best_partner_idx", -1)
        if partner_i < 0:
            partner_i = 1 if i0 == 0 and len(bars) > 1 else max(0, i0 - 1)
        end_wp = line_eojeols[partner_i][-1].text if (0 <= partner_i < len(line_eojeols) and line_eojeols[partner_i]) else ""
        stems_p = [s for s in (line_eojeols[partner_i][-1].syllables if (0 <= partner_i < len(line_eojeols) and line_eojeols[partner_i]) else []) if not s.is_tail_grammar]
        v_hint = "-".join((VOWEL_DISPLAY_EN if is_en else VOWEL_DISPLAY_KR).get(s.vowel_cls, s.vowel_cls) for s in stems_p[-2:]) if stems_p else ("AH-UH" if is_en else "ㅏ-ㅓ")
        _add_spot(
            i0,
            "Stem Vowel Lift" if is_en else "어미 앞 모음 살리기",
            end_w0,
            v_hint,
            (
                f"Bar {i0+1} '{end_w0}' and '{end_wp}' share endings casually — if you want more punch, match the stem vowel before the ending ([{v_hint}])."
                if is_en
                else f"'{end_w0}' / '{end_wp}'는 끝 어미만 자연스럽게 이어진 구어체예요. 타격감을 더 원한다면 어미 앞 모음([{v_hint}] 결)까지 맞춰보세요."
            ),
        )

    # 3) 동일어 반복 (self_rhyme)
    self_bars = [b for b in bars if b.get("bar_warning") == "self_rhyme" and not b.get("has_wildcard")]
    if self_bars:
        b0 = self_bars[0]
        i0 = b0["line_index"]
        end_w0 = line_eojeols[i0][-1].text if line_eojeols[i0] else ""
        _add_spot(
            i0,
            "Word Variation" if is_en else "반복 단어 변주",
            end_w0,
            "",
            (
                f"Bar {i0+1} repeats '{end_w0}' — intentional repetition works for hooks, or swap it with a rhyming word below for freshness."
                if is_en
                else f"{i0+1}번 마디 '{end_w0}' 반복은 의도된 훅이 아니라면 아래 비슷한 모음 단어로 살짝 변주해 볼 수도 있어요."
            ),
        )

    # 4) 앞쪽/중간 라임은 있는데 끝이 열린 마디 (9~16마디인 경우 후반부 열린 마디도 1개 제안)
    unlinked_bars = [
        b for b in bars
        if not b.get("has_wildcard") and b.get("end_rhyme_score", 0.0) < 0.45 and b.get("bar_warning") not in {"cliche", "self_rhyme"}
    ]
    if unlinked_bars:
        picked_unlinked = [unlinked_bars[0]]
        if len(bars) >= 9:
            second_half_ub = next(
                (b for b in unlinked_bars if b["line_index"] >= 8 and b["line_index"] not in seen_bar_spots and b["line_index"] != unlinked_bars[0]["line_index"]),
                None,
            )
            if second_half_ub is not None:
                picked_unlinked.append(second_half_ub)
        for ub in picked_unlinked:
            ui = ub["line_index"]
            end_u = line_eojeols[ui][-1].text if line_eojeols[ui] else ""
            nbr_i = ui - 1 if ui > 0 else (1 if len(bars) > 1 else 0)
            nbr_tok = line_eojeols[nbr_i][-1] if line_eojeols[nbr_i] else None
            nbr_v = _eojeol_vowel_hint(nbr_tok, lang) if nbr_tok else ""
            nbr_w = nbr_tok.text if nbr_tok else ""
            has_internal_here = any(sp.get("kind") in {"internal", "mid"} for sp in ub.get("spans", []))
            if has_internal_here:
                msg = (
                    f"Bar {ui+1} already rides nice internal rhymes — if you want to lock the tail too, try matching '{end_u}' to '{nbr_w}' [{nbr_v}]."
                    if is_en
                    else f"{ui+1}번 마디 앞쪽 내부 라임이 이미 좋아요. 끝까지 꽉 감고 싶다면 '{end_u}'를 {nbr_i+1}번 끝 '{nbr_w}'([{nbr_v}]) 결로 이어보세요."
                )
            else:
                msg = (
                    f"Bar {ui+1} leaves '{end_u}' open for storytelling — keep the breath as-is, or rhyme it with '{nbr_w}' [{nbr_v}] for an extra drop."
                    if is_en
                    else f"{ui+1}번 마디는 서사를 자연스럽게 흘린 여백이에요. 포인트를 주고 싶다면 '{end_u}'를 {nbr_i+1}번 끝 '{nbr_w}'([{nbr_v}]) 결에 맞춰볼 수 있어요."
                )
            _add_spot(
                ui,
                "Connect Ending" if is_en else "끝 라임 이어보기",
                end_u,
                nbr_v,
                msg,
            )

    # 5) 각운은 찰진데 내부 라임이 비어있는 경우 -> 선택적 내부 라임 아이디어
    if not upgrade_spots and intra_rhyme_pairs == 0 and rhyme_groups:
        target_b = max(bars, key=lambda b: len(line_eojeols[b["line_index"]]))
        ti = target_b["line_index"]
        g0 = rhyme_groups[0]
        v0 = g0.get("vowel_pattern", "")
        _add_spot(
            ti,
            "Internal Rhyme Idea" if is_en else "내부 라임 아이디어",
            target_b["text"],
            v0,
            (
                f"The end punchline already lands well. If you want extra bounce, slip a [{v0}] word into the middle of Bar {ti+1}."
                if is_en
                else f"끝 라임 타격감이 깔끔합니다! 여백을 유지해도 좋고, {ti+1}번 마디 중간에 [{v0}] 모음을 한 번 더 깔면 리듬감이 배가돼요."
            ),
        )

    # 6) 이미 다음절 + 내부라임까지 잡힌 경우 -> 다음 마디 모음 전환 제안
    if not upgrade_spots and rhyme_groups:
        g0 = rhyme_groups[0]
        ti = bars[-1]["line_index"]
        _add_spot(
            ti,
            "Vowel Switch Idea" if is_en else "다음 마디 모음 전환",
            g0["examples"][-1] if g0.get("examples") else "",
            g0.get("vowel_pattern", ""),
            (
                f"[{g0['label']} · {g0.get('vowel_pattern', '')}] is locked tightly. Switching to a contrasting vowel on the next 2 bars keeps ear tension fresh."
                if is_en
                else f"[{g0['label']} · {g0.get('vowel_pattern', '')}] 결이 이미 단단히 잡혀 있어요. 이어지는 다음 2마디는 다른 모음으로 꺾어주면 전개가 훨씬 입체적으로 들립니다."
            ),
        )

    # --- 점수 없는 순수 데모 작사/업그레이드 코멘트 & 가벼운 참고 메모 생성 ---
    subtle_hint: str | None = None
    if rhyme_groups:
        g0 = rhyme_groups[0]
        ex_list = g0.get("examples", [])
        vp = g0.get("vowel_pattern", "")
        pair_quote = f"'{ex_list[0]}' ↔ '{ex_list[1]}'" if len(ex_list) >= 2 else (f"'{ex_list[0]}'" if ex_list else "")
        if intra_rhyme_pairs >= 1:
            comment = (
                f"{pair_quote} [{vp}] interlocks with internal rhymes nicely — keep this groove and try the word ideas below on any bar you want to sharpen."
                if is_en
                else f"{pair_quote} [{vp}] 결에 마디 안쪽 라임까지 자연스럽게 맞물려 있어요. 이 흐름을 살려 아쉬운 마디만 아래 추천 단어로 가볍게 다듬어 보세요."
            )
        else:
            comment = (
                f"{pair_quote} [{vp}] lands cleanly at the bar endings — tap any bar you want to punch up and test matching rhyme words below."
                if is_en
                else f"{pair_quote} [{vp}] 끝 라임이 깔끔하게 잡혀 있어요. 타격감을 더 주고 싶은 마디를 눌러 어울리는 추천 단어를 대입해 보세요."
            )
        if cliche_bars:
            b0 = cliche_bars[0]
            i0 = b0["line_index"]
            end_w0 = line_eojeols[i0][-1].text if line_eojeols[i0] else b0["text"]
            subtle_hint = (
                f"Note · Bar {i0+1} ('{end_w0}') connects lightly on its grammatical ending — keep the relaxed conversational feel, or match the vowel before the ending for extra punch."
                if is_en
                else f"참고 · {i0+1}번('{end_w0}') 등 일부 마디는 끝 어미 위주로 가볍게 이어져 있어요. 담백한 구어체 맛으로 두거나, 힘을 주고 싶다면 어미 앞 단어 모음까지 맞춰볼 수 있어요."
            )
        elif self_bars:
            b0 = self_bars[0]
            i0 = b0["line_index"]
            end_w0 = line_eojeols[i0][-1].text if line_eojeols[i0] else ""
            subtle_hint = (
                f"Note · Bar {i0+1} ('{end_w0}') repeats the same ending word — keep it for an intentional hook, or try a suggested rhyme word below for variation."
                if is_en
                else f"참고 · {i0+1}번('{end_w0}')에 같은 끝 단어가 반복돼요. 의도한 훅이라면 그대로 살리고, 변주를 주고 싶다면 아래 추천 단어를 대입해 보세요."
            )
    elif cliche_bars:
        i0 = cliche_bars[0]["line_index"]
        i1 = cliche_bars[1]["line_index"] if len(cliche_bars) > 1 else (1 if i0 == 0 and len(bars) > 1 else max(0, i0 - 1))
        w1 = line_eojeols[i0][-1].text if (0 <= i0 < len(line_eojeols) and line_eojeols[i0]) else ""
        w2 = line_eojeols[i1][-1].text if (0 <= i1 < len(line_eojeols) and line_eojeols[i1]) else ""
        comment = (
            f"'{w1}' and '{w2}' connect casually on their endings — if you want tighter punch on this demo, try matching the stem vowel before the ending below."
            if is_en
            else f"'{w1}' · '{w2}'처럼 끝 어미가 편하게 이어진 데모 흐름이에요. 라임의 쫀득함을 더 살리고 싶다면 어미 앞 단어 모음까지 추천 단어로 맞춰보세요."
        )
    else:
        comment = (
            f"A storytelling-first demo flow — pick one or two key bars below and drop in a matching rhyme word where you want extra impact."
            if is_en
            else f"서사와 호흡을 먼저 편하게 풀어낸 데모 가사예요. 힘을 실어주고 싶은 핵심 마디 끝에만 아래 추천 단어로 라임 포인트를 얹어보세요."
        )

    return comment, style_label, upgrade_spots, subtle_hint


def analyze_rhyme_payload(
    lyrics: str,
    bpm: float | None = None,
    genre: str | None = None,
    lang: str = "ko",
) -> dict[str, Any]:
    bundle = _load_model_bundle()
    safe_lyrics = str(lyrics or "")[:8000]
    raw_non_empty = [ln.strip() for ln in safe_lyrics.splitlines() if ln.strip()]
    if len(raw_non_empty) < 2:
        raise ValueError("최소 2마디 이상의 가사를 입력해 주세요." if lang != "en" else "Please enter at least 2 bars of lyrics.")

    MAX_BARS = 16
    total_lines_submitted = len(raw_non_empty)
    truncated_over_max = total_lines_submitted > MAX_BARS
    active_raw = raw_non_empty[:MAX_BARS]

    wildcard_flags: list[bool] = []
    eval_lines: list[str] = []
    for ln in active_raw:
        has_q = bool(re.search(r"(?:^|\s)\?+\s*$", ln))
        wildcard_flags.append(has_q)
        stripped = re.sub(r"(?:^|\s)\?+\s*$", "", ln).strip() if has_q else ln.strip()
        eval_lines.append(stripped if stripped else "음")

    computed = _compute_features_and_highlights(active_raw, eval_lines, wildcard_flags, bundle["emb_map"], lang=lang)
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
    rhyme_comment, rhyme_style, upgrade_spots, subtle_hint = _build_pinpoint_coaching(
        fe,
        bars_out,
        computed["rhyme_groups"],
        computed["line_eojeols"],
        int(computed.get("intra_rhyme_pairs", 0)),
        flow_diag,
        lang,
    )

    return {
        "status": "success",
        "tightness_score": tightness_score,
        "rhyme_comment": rhyme_comment,
        "subtle_hint": subtle_hint,
        "rhyme_style": rhyme_style,
        "rhyme_groups": computed["rhyme_groups"],
        "upgrade_spots": upgrade_spots,
        "grade_badge": grade_badge,
        "grade_color": grade_color,
        "active_bar_count": len(active_raw),
        "max_bars": MAX_BARS,
        "total_lines_submitted": total_lines_submitted,
        "truncated_over_8": truncated_over_max,
        "truncated_over_max": truncated_over_max,
        "features": fe,
        "bars": bars_out,
        "flow_diagnostics": flow_diag,
        "top_styles": top_styles,
        "feedback_points": feedback_points,
    }
