"""
KKIRI AI v5.0 — Tier 2 Audio-Native Hybrid Coaching Engine & Supabase Shell Guard

Combines:
- Exact CPU studio physical metering facts (pro_dsp.py) to prevent LLM hallucination
- 45s 96kbps MP3 highlight clip sent to Gemini 2.5 Flash Audio API (Structured JSON)
- Server-side Supabase JWT verification, per-user concurrency lock, IP/day quota guard,
  and post-success shell deduction (consume_shells RPC).
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

import librosa
import numpy as np
from fastapi import HTTPException
from scipy.io import wavfile

_HERE_DIR = Path(__file__).resolve().parent
_ROOT_DIR = _HERE_DIR.parent

_DAW_LABELS = {
    "universal": "Universal Studio Mastering & Mixing DSP (Parametric EQ, Dynamic EQ, VCA/FET Compressor, Multiband Dynamics, De-Esser, M/S Imager, True-Peak Limiter)",
    "logic": "Logic Pro (Channel EQ, Compressor, Multipressor, ChromaVerb, Adaptive Limiter)",
    "cubase": "Cubase (Frequency 2, VintageCompressor, MultibandCompressor, REVerence, Limiter)",
    "ableton": "Ableton Live (EQ Eight, Glue Compressor, Multiband Dynamics, Reverb, Limiter)",
    "fl": "FL Studio (Fruity Parametric EQ 2, Fruity Limiter, Maximus, Fruity Reeverb 2)",
    "free": "Free Plugins (TDR Nova, LoudMax, OTT, Valhalla Supermassive, Youlean Loudness Meter)",
}

_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "required": [
        "headline",
        "ear_audit",
        "timecode_notes",
        "daw_prescriptions",
        "release_action",
    ],
    "properties": {
        "headline": {"type": "STRING"},
        "ear_audit": {
            "type": "OBJECT",
            "required": [
                "vocal_tone_and_diction",
                "arrangement_and_groove",
                "hook_memorability",
            ],
            "properties": {
                "vocal_tone_and_diction": {"type": "STRING"},
                "arrangement_and_groove": {"type": "STRING"},
                "hook_memorability": {"type": "STRING"},
            },
        },
        "timecode_notes": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "required": ["clip_sec", "tag", "comment", "action_fix"],
                "properties": {
                    "clip_sec": {"type": "INTEGER"},
                    "tag": {
                        "type": "STRING",
                        "enum": ["KILLING_PART", "MIX_BOTTLENECK", "ARRANGEMENT_TIP"],
                    },
                    "comment": {"type": "STRING"},
                    "action_fix": {"type": "STRING"},
                },
            },
        },
        "daw_prescriptions": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "required": ["target_element", "measured_fact", "why_and_effect", "plugin_and_knob", "daw_plugins"],
                "properties": {
                    "target_element": {"type": "STRING"},
                    "measured_fact": {"type": "STRING"},
                    "why_and_effect": {"type": "STRING"},
                    "plugin_and_knob": {"type": "STRING"},
                    "daw_plugins": {
                        "type": "OBJECT",
                        "required": ["logic", "ableton", "fl", "cubase", "free"],
                        "properties": {
                            "logic": {"type": "STRING"},
                            "ableton": {"type": "STRING"},
                            "fl": {"type": "STRING"},
                            "cubase": {"type": "STRING"},
                            "free": {"type": "STRING"},
                        },
                    },
                },
            },
        },
        "release_action": {
            "type": "OBJECT",
            "required": ["mastering_target", "shortform_cut_strategy"],
            "properties": {
                "mastering_target": {"type": "STRING"},
                "shortform_cut_strategy": {"type": "STRING"},
            },
        },
    },
}


def _fmt_sec(sec: float) -> str:
    sec_i = max(0, int(round(sec)))
    return f"{sec_i // 60}:{sec_i % 60:02d}"


def _parse_env_file(path: Path) -> dict[str, str]:
    parsed: dict[str, str] = {}
    if not path.exists():
        return parsed
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            parsed[k.strip()] = v.strip().strip('"').strip("'")
    return parsed


def _load_runtime_config() -> dict[str, str]:
    """Safely load API/Supabase runtime configuration without exposing secrets."""
    backend_env = _parse_env_file(_HERE_DIR / ".env")
    frontend_env = _parse_env_file(_ROOT_DIR / "frontend" / ".env")

    def _pick(*keys: str) -> str:
        for k in keys:
            val = os.environ.get(k) or backend_env.get(k) or frontend_env.get(k)
            if val:
                return val.strip()
        return ""

    return {
        "gemini_api_key": _pick("GEMINI_API_KEY", "GOOGLE_API_KEY"),
        "gemini_audio_model": _pick("GEMINI_AUDIO_MODEL") or "gemini-3.5-flash",
        "supabase_url": (
            _pick("SUPABASE_URL", "VITE_SUPABASE_URL")
            or "https://jinythhqgbrklnbabklx.supabase.co"
        ).rstrip("/"),
        "supabase_anon_key": (
            _pick("SUPABASE_ANON_KEY", "VITE_SUPABASE_ANON_KEY")
            or "sb_publishable_5HKAt-NGu7RufucCGEEbLw_A-cblrIq"
        ),
    }


def _resolve_ffmpeg_binary() -> str:
    """Locate ffmpeg on PATH, refreshing Windows registry PATH or WinGet packages if needed."""
    env_bin = os.environ.get("FFMPEG_BIN", "").strip()
    if env_bin and os.path.isfile(env_bin):
        return env_bin

    found = shutil.which("ffmpeg")
    if found:
        return found

    if os.name == "nt":
        candidate_dirs: list[str] = []
        try:
            import winreg

            for root, subkey in (
                (winreg.HKEY_CURRENT_USER, r"Environment"),
                (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
            ):
                try:
                    with winreg.OpenKey(root, subkey) as key:
                        raw_path, _ = winreg.QueryValueEx(key, "Path")
                        for entry in str(raw_path).split(os.pathsep):
                            expanded = os.path.expandvars(entry.strip())
                            if expanded and os.path.isdir(expanded):
                                candidate_dirs.append(expanded)
                except OSError:
                    continue
        except ImportError:
            pass

        local_appdata = os.environ.get("LOCALAPPDATA", "")
        if local_appdata:
            winget_pkgs = Path(local_appdata) / "Microsoft" / "WinGet" / "Packages"
            if winget_pkgs.is_dir():
                for exe in winget_pkgs.glob("Gyan.FFmpeg*/*/bin/ffmpeg.exe"):
                    candidate_dirs.append(str(exe.parent))

        if candidate_dirs:
            cur_parts = os.environ.get("PATH", "").split(os.pathsep)
            cur_norm = {os.path.normcase(p) for p in cur_parts if p}
            added = [d for d in candidate_dirs if os.path.normcase(d) not in cur_norm]
            if added:
                os.environ["PATH"] = os.pathsep.join([*cur_parts, *added])
            found = shutil.which("ffmpeg")
            if found:
                return found

    raise RuntimeError("ffmpeg binary is not available on PATH")


try:
    _resolve_ffmpeg_binary()
except RuntimeError:
    pass


def slice_highlight_mp3_bytes(
    source_audio_path: str | Path | None = None,
    highlight_offset: float = 0.0,
    y_full_48k: np.ndarray | None = None,
    clip_seconds: float = 36.0,
) -> tuple[bytes, float]:
    """
    Slice up to 36s highlight audio from file path (fast direct ffmpeg on ASCII paths)
    or in-memory 48kHz array, encode to 24kHz stereo 96kbps MP3, and clean up temp files.
    """
    ffmpeg_bin = _resolve_ffmpeg_binary()

    # Fast zero-RAM path when source_audio_path is ASCII (e.g. FastAPI NamedTemporaryFile)
    if y_full_48k is None and source_audio_path is not None:
        src_str = str(source_audio_path)
        if src_str.isascii() and os.path.exists(src_str):
            fast_mp3_path = None
            try:
                with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as mf:
                    fast_mp3_path = mf.name
                proc = subprocess.run(
                    [
                        ffmpeg_bin,
                        "-y",
                        "-v",
                        "error",
                        "-ss",
                        f"{max(0.0, float(highlight_offset)):.2f}",
                        "-t",
                        f"{float(clip_seconds):.2f}",
                        "-i",
                        src_str,
                        "-vn",
                        "-ac",
                        "2",
                        "-ar",
                        "24000",
                        "-b:a",
                        "96k",
                        fast_mp3_path,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if proc.returncode == 0 and os.path.exists(fast_mp3_path):
                    with open(fast_mp3_path, "rb") as f:
                        fast_bytes = f.read()
                    if fast_bytes:
                        try:
                            actual_fast_dur = round(float(librosa.get_duration(path=fast_mp3_path)), 2)
                        except Exception:
                            actual_fast_dur = round(float(clip_seconds), 2)
                        if actual_fast_dur >= 1.5:
                            return fast_bytes, actual_fast_dur
            except Exception:
                pass
            finally:
                if fast_mp3_path and os.path.exists(fast_mp3_path):
                    try:
                        os.remove(fast_mp3_path)
                    except OSError:
                        pass

    if y_full_48k is None:
        if source_audio_path is None:
            raise ValueError("Either source_audio_path or y_full_48k must be provided")
        y_loaded, _ = librosa.load(
            str(source_audio_path),
            sr=48000,
            mono=False,
            offset=max(0.0, float(highlight_offset)),
            duration=float(clip_seconds),
        )
        y_hl = np.asarray(y_loaded, dtype=np.float32)
        if y_hl.ndim == 1:
            y_hl = np.vstack([y_hl, y_hl])
        elif y_hl.shape[0] == 1:
            y_hl = np.vstack([y_hl[0], y_hl[0]])
        elif y_hl.shape[0] > 2:
            y_hl = y_hl[:2, :]
    else:
        arr = np.asarray(y_full_48k, dtype=np.float32)
        if arr.ndim == 1:
            arr = np.vstack([arr, arr])
        elif arr.shape[0] == 1:
            arr = np.vstack([arr[0], arr[0]])
        elif arr.shape[0] > 2:
            arr = arr[:2, :]
        n_samples = arr.shape[-1]
        s48 = max(0, int(round(highlight_offset * 48000)))
        e48 = min(n_samples, s48 + int(round(clip_seconds * 48000)))
        y_hl = arr[:, s48:e48]
        if y_hl.shape[-1] < 48000 * 2:
            y_hl = arr[:, : min(n_samples, int(round(clip_seconds * 48000)))]

    actual_dur = round(float(y_hl.shape[-1]) / 48000.0, 2)
    pcm_i16 = np.clip(y_hl.T, -1.0, 1.0)
    pcm_i16 = (pcm_i16 * 32767.0).astype(np.int16)

    wav_path = None
    mp3_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as wf:
            wav_path = wf.name
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as mf:
            mp3_path = mf.name

        wavfile.write(wav_path, 48000, pcm_i16)
        proc = subprocess.run(
            [
                ffmpeg_bin,
                "-y",
                "-v",
                "error",
                "-i",
                wav_path,
                "-vn",
                "-ac",
                "2",
                "-ar",
                "24000",
                "-b:a",
                "96k",
                mp3_path,
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"ffmpeg encode failed: {proc.stderr.strip()}")

        with open(mp3_path, "rb") as f:
            mp3_bytes = f.read()
        if not mp3_bytes:
            raise RuntimeError("ffmpeg produced empty mp3 output")
        return mp3_bytes, actual_dur
    finally:
        for p in (wav_path, mp3_path):
            if p and os.path.exists(p):
                try:
                    os.remove(p)
                except OSError:
                    pass


def _build_coaching_prompt(
    metering: dict[str, Any],
    context_info: dict[str, Any],
    highlight_offset: float,
    clip_dur: float,
    daw_id: str,
    lang: str,
) -> str:
    daw_desc = _DAW_LABELS.get(daw_id, _DAW_LABELS["universal"])
    is_instrumental = bool(context_info.get("is_instrumental", False))
    facts_payload = {
        "track_title_hint": context_info.get("file_name", "Untitled Track"),
        "detected_genre": context_info.get("detected_genre", "unknown"),
        "is_instrumental": is_instrumental,
        "bpm": context_info.get("bpm"),
        "key_name": context_info.get("key_name"),
        "highlight_clip_start_sec_in_song": round(highlight_offset, 1),
        "highlight_clip_duration_sec": round(clip_dur, 1),
        "studio_metering": {
            "loudness_standard": metering.get("loudness_standard"),
            "true_peak": metering.get("true_peak"),
            "stereo_phase": metering.get("stereo_phase"),
            "mix_separation_proxy": metering.get("mix_separation_proxy"),
            "structure_analysis": {
                k: v
                for k, v in (metering.get("structure_analysis") or {}).items()
                if k != "sections"
            },
        },
        "spectral_profile": context_info.get("spectral_profile", {}),
        "target_daw": daw_desc,
    }

    if lang == "en":
        lang_rule = (
            "LANGUAGE REQUIREMENT: Write 100% of all JSON string values in natural, sharp, "
            "professional US A&R and Mastering Engineer English. NEVER use any Korean/Hangul characters."
        )
    else:
        lang_rule = (
            "LANGUAGE REQUIREMENT: Write 100% of all JSON string values in natural, sharp, "
            "practical Korean studio A&R + Mastering Engineer tone (한국어 실무 프로듀서 말투)."
        )

    json_contract = (
        "OUTPUT JSON SCHEMA (return ONLY a single valid JSON object matching these exact keys):\n"
        "{\n"
        '  "headline": "1-sentence sharp A&R + Mixing verdict focusing on the single biggest commercial bottleneck or polish opportunity",\n'
        '  "ear_audit": {\n'
        '    "vocal_tone_and_diction": "concrete audible vocal tone, breath, tuning, diction (or if is_instrumental is true or no vocals are heard, audit lead melody clarity & 1.2-4.2kHz center pocket headroom), ALWAYS ending with one direct fix (`→ 처방: ...` in Korean / `→ Fix: ...` in English)",\n'
        '    "arrangement_and_groove": "rhythm pocket, drum/bass interplay, layering, dynamic contrast, ALWAYS ending with one direct fix (`→ 처방: ...` in Korean / `→ Fix: ...` in English)",\n'
        '    "hook_memorability": "melodic hook catchiness and short-form replay appeal, ALWAYS ending with one direct fix (`→ 처방: ...` in Korean / `→ Fix: ...` in English)"\n'
        "  },\n"
        '  "timecode_notes": [\n'
        '    {\n'
        '      "clip_sec": 0,\n'
        '      "tag": "KILLING_PART | MIX_BOTTLENECK | ARRANGEMENT_TIP",\n'
        '      "comment": "concrete audible issue or standout moment at that exact second (NO generic narration)",\n'
        '      "action_fix": "exact DAW edit to apply right at this timestamp (e.g., sidechain/dynamic EQ Hz & dB, transition mute/riser, automation, or exact 15s cut framing)"\n'
        '    }\n'
        "  ],\n"
        '  "daw_prescriptions": [\n'
        '    {\n'
        '      "target_element": "element name",\n'
        '      "measured_fact": "exact number quoted from studio_metering/spectral_profile",\n'
        '      "why_and_effect": "1 crisp sentence: [Root Cause] → [Audible Improvement After Fix]",\n'
        '      "plugin_and_knob": "step-by-step universal studio chain & numeric knob values (Hz, Q, dB, Threshold, Ratio, Attack/Release ms, Ceiling dBTP)",\n'
        '      "daw_plugins": {\n'
        '        "logic": "exact Logic Pro stock plugin chain (Channel EQ, Compressor, Multipressor, ChromaVerb, Direction Mixer, Adaptive Limiter) with identical numeric values",\n'
        '        "ableton": "exact Ableton Live stock plugin chain (EQ Eight, Glue Compressor, Multiband Dynamics, Utility, Limiter) with identical numeric values",\n'
        '        "fl": "exact FL Studio stock plugin chain (Fruity Parametric EQ 2, Fruity Limiter, Maximus, Fruity Reeverb 2) with identical numeric values",\n'
        '        "cubase": "exact Cubase stock plugin chain (Frequency 2, VintageCompressor, MultibandCompressor, REVerence, Maximizer) with identical numeric values",\n'
        '        "free": "exact Free Plugin chain (TDR Nova, OTT, LoudMax, Valhalla Supermassive, Youlean Loudness Meter) with identical numeric values"\n'
        '      }\n'
        '    }\n'
        "  ],\n"
        '  "release_action": {\n'
        '    "mastering_target": "LUFS/dBTP target & streaming normalization advice",\n'
        '    "shortform_cut_strategy": "concrete Reels/TikTok/Shorts 15s cut & promotion tip"\n'
        "  }\n"
        "}\n"
        "Constraints: `timecode_notes` MUST have 2 or 3 items (`clip_sec` integer 0..clip_dur, `tag` strictly one of KILLING_PART, MIX_BOTTLENECK, ARRANGEMENT_TIP). "
        "`daw_prescriptions` MUST have exactly 3 items ordered strictly from Priority 1 (most urgent sonic bottleneck) -> Priority 2 -> Priority 3.\n\n"
    )

    rx_rule = (
        "4. For `daw_prescriptions`, order strictly by urgency (Priority 1 = biggest sonic bottleneck -> Priority 2 -> Priority 3). "
        "In `plugin_and_knob`, give universal studio processor steps with concrete numeric knob values (Hz, Q, dB, Threshold, Ratio, Attack/Release ms, Ceiling dBTP). "
        "In `daw_plugins`, translate the EXACT same numeric settings into real stock/free plugin chains for all 5 keys (`logic`, `ableton`, `fl`, `cubase`, `free`).\n"
        if daw_id == "universal"
        else f"4. For `daw_prescriptions`, order strictly by urgency (Priority 1 -> Priority 2 -> Priority 3), give tailored settings for `{daw_desc}` in `plugin_and_knob`, and populate `daw_plugins` (`logic`, `ableton`, `fl`, `cubase`, `free`) with identical numeric settings.\n"
    )
    return (
        "You are a veteran commercial A&R director and mastering engineer at a major label studio.\n"
        "You are listening directly to the attached audio clip (the core highlight section of the song) "
        "AND you have exact calibrated DSP measurements below.\n\n"
        "STRICT ANTI-HALLUCINATION & SOLUTION-FIRST RULES:\n"
        "1. NEVER invent or guess LUFS, dBTP, Phase Correlation, BPM, or Hz measurements that contradict the JSON facts below. "
        "Whenever you cite a measurement in `daw_prescriptions.measured_fact`, quote the EXACT number from `studio_metering` or `spectral_profile`.\n"
        "2. Use your ears on the attached audio for what DSP numbers cannot hear: vocal tone/diction/emotion, "
        "melodic hook memorability, drum pocket/groove, arrangement excitement vs monotony, and whether vocals sit cleanly or clash. "
        "Never write passive praise without pairing a concrete actionable fix.\n"
        f"3. For `timecode_notes`, provide 2 to 3 concrete moments INSIDE this attached clip, using `clip_sec` as an integer from 0 to {int(clip_dur)}. "
        "Prohibit simple play-by-play narration; every note MUST include `action_fix` with an actionable mix/arrangement edit for that exact second. "
        "Do NOT add the song offset yourself; Python will convert clip_sec to the full-song timestamp.\n"
        f"{rx_rule}"
        f"5. {lang_rule}\n\n"
        f"{json_contract}"
        "MEASURED STUDIO FACTS JSON:\n"
        f"{json.dumps(facts_payload, ensure_ascii=False)}"
    )


def _post_gemini_generate(
    api_key: str,
    model: str,
    payload: dict[str, Any],
    timeout_sec: float = 28.0,
) -> dict[str, Any]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
        return json.loads(resp.read().decode("utf-8"))


_ALLOWED_TIMECODE_TAGS = {"KILLING_PART", "MIX_BOTTLENECK", "ARRANGEMENT_TIP"}


def _validate_and_normalize_coaching_json(
    coaching_obj: Any,
    highlight_offset: float,
    clip_dur: float,
) -> dict[str, Any]:
    if not isinstance(coaching_obj, dict):
        raise ValueError("Coaching JSON root must be an object")

    def _req_str(obj: dict[str, Any], key: str, label: str) -> str:
        val = obj.get(key)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"Missing or empty string field: {label}")
        return val.strip()

    headline = _req_str(coaching_obj, "headline", "headline")

    ear_raw = coaching_obj.get("ear_audit")
    if not isinstance(ear_raw, dict):
        raise ValueError("Missing ear_audit object")
    ear_audit = {
        "vocal_tone_and_diction": _req_str(ear_raw, "vocal_tone_and_diction", "ear_audit.vocal_tone_and_diction"),
        "arrangement_and_groove": _req_str(ear_raw, "arrangement_and_groove", "ear_audit.arrangement_and_groove"),
        "hook_memorability": _req_str(ear_raw, "hook_memorability", "ear_audit.hook_memorability"),
    }

    notes_raw = coaching_obj.get("timecode_notes")
    if not isinstance(notes_raw, list) or len(notes_raw) < 2:
        raise ValueError("timecode_notes must contain at least 2 items")
    max_clip_i = max(1, int(round(clip_dur)))
    resolved_notes = []
    for idx, note in enumerate(notes_raw[:3]):
        if not isinstance(note, dict):
            raise ValueError(f"timecode_notes[{idx}] must be an object")
        raw_csec = int(round(float(note.get("clip_sec", 0))))
        clamped_csec = max(0, min(max_clip_i, raw_csec))
        raw_tag = str(note.get("tag", "ARRANGEMENT_TIP")).strip().upper()
        tag = raw_tag if raw_tag in _ALLOWED_TIMECODE_TAGS else "ARRANGEMENT_TIP"
        comment = _req_str(note, "comment", f"timecode_notes[{idx}].comment")
        song_sec = round(float(highlight_offset) + clamped_csec, 1)
        resolved_notes.append(
            {
                "clip_sec": clamped_csec,
                "song_sec": song_sec,
                "time_label": _fmt_sec(song_sec),
                "tag": tag,
                "comment": comment,
                "action_fix": str(note.get("action_fix") or "").strip(),
            }
        )

    rx_raw = coaching_obj.get("daw_prescriptions")
    if not isinstance(rx_raw, list) or len(rx_raw) != 3:
        raise ValueError(f"daw_prescriptions must contain exactly 3 items, got {len(rx_raw) if isinstance(rx_raw, list) else 'non-list'}")
    resolved_rx = []
    for idx, rx in enumerate(rx_raw):
        if not isinstance(rx, dict):
            raise ValueError(f"daw_prescriptions[{idx}] must be an object")
        raw_daws = rx.get("daw_plugins")
        daw_plugins = (
            {
                k: str(raw_daws.get(k) or "").strip()
                for k in ("logic", "ableton", "fl", "cubase", "free")
                if str(raw_daws.get(k) or "").strip()
            }
            if isinstance(raw_daws, dict)
            else {}
        )
        resolved_rx.append(
            {
                "target_element": _req_str(rx, "target_element", f"daw_prescriptions[{idx}].target_element"),
                "measured_fact": _req_str(rx, "measured_fact", f"daw_prescriptions[{idx}].measured_fact"),
                "why_and_effect": str(rx.get("why_and_effect") or "").strip(),
                "plugin_and_knob": _req_str(rx, "plugin_and_knob", f"daw_prescriptions[{idx}].plugin_and_knob"),
                "daw_plugins": daw_plugins,
            }
        )

    rel_raw = coaching_obj.get("release_action")
    if not isinstance(rel_raw, dict):
        raise ValueError("Missing release_action object")
    release_action = {
        "mastering_target": _req_str(rel_raw, "mastering_target", "release_action.mastering_target"),
        "shortform_cut_strategy": _req_str(rel_raw, "shortform_cut_strategy", "release_action.shortform_cut_strategy"),
    }

    return {
        "headline": headline,
        "ear_audit": ear_audit,
        "timecode_notes": resolved_notes,
        "daw_prescriptions": resolved_rx,
        "release_action": release_action,
    }


def generate_deep_audio_coaching(
    mp3_bytes: bytes,
    clip_dur: float,
    highlight_offset: float,
    metering: dict[str, Any],
    context_info: dict[str, Any],
    daw_id: str = "universal",
    lang: str = "ko",
) -> dict[str, Any]:
    """Call Gemini Flash Audio API with fast failover, JSON validation & cost tracking."""
    cfg = _load_runtime_config()
    api_key = cfg["gemini_api_key"]
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured")

    primary_model = cfg["gemini_audio_model"]
    candidate_models = [primary_model]
    if primary_model != "gemini-3.8-flash":
        candidate_models.append("gemini-3.8-flash")

    lang_norm = "en" if str(lang).lower().startswith("en") else "ko"
    daw_norm = daw_id if daw_id in _DAW_LABELS else "universal"

    prompt = _build_coaching_prompt(
        metering=metering,
        context_info=context_info,
        highlight_offset=highlight_offset,
        clip_dur=clip_dur,
        daw_id=daw_norm,
        lang=lang_norm,
    )

    b64_mp3 = base64.b64encode(mp3_bytes).decode("ascii")
    base_payload: dict[str, Any] = {
        "contents": [
            {
                "parts": [
                    {
                        "inline_data": {
                            "mime_type": "audio/mp3",
                            "data": b64_mp3,
                        }
                    },
                    {"text": prompt},
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.35,
            "maxOutputTokens": 6144,
            "responseMimeType": "application/json",
            "thinkingConfig": {"thinkingLevel": "MEDIUM"},
        },
    }

    raw_resp = None
    used_model = primary_model
    last_err: Exception | None = None
    t0 = time.perf_counter()

    for m_idx, model_name in enumerate(candidate_models):
        payload = json.loads(json.dumps(base_payload))
        try:
            raw_resp = _post_gemini_generate(api_key, model_name, payload, timeout_sec=42.0)
            used_model = model_name
            break
        except urllib.error.HTTPError as e:
            err_body = ""
            try:
                err_body = e.read().decode("utf-8", errors="ignore")
            except Exception:
                pass
            if e.code == 400 and "thinking" in err_body.lower():
                payload["generationConfig"].pop("thinkingConfig", None)
                try:
                    raw_resp = _post_gemini_generate(api_key, model_name, payload, timeout_sec=42.0)
                    used_model = model_name
                    break
                except Exception as retry_err:
                    last_err = retry_err
            elif e.code in (429, 500, 502, 503, 504) and m_idx < len(candidate_models) - 1:
                last_err = RuntimeError(f"{model_name} HTTP {e.code}: {err_body[:200]}")
                continue
            else:
                raise RuntimeError(f"Gemini API HTTP {e.code} ({model_name}): {err_body[:300]}") from e
        except (TimeoutError, urllib.error.URLError, OSError) as net_err:
            last_err = net_err
            if m_idx < len(candidate_models) - 1:
                continue
            raise RuntimeError(f"Gemini API timeout/network failure ({model_name}): {net_err}") from net_err

    if raw_resp is None:
        raise RuntimeError(f"All Gemini candidate models failed: {last_err}")

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)

    candidates = raw_resp.get("candidates") or []
    if not candidates:
        raise RuntimeError("Gemini API returned no candidates")

    parts = candidates[0].get("content", {}).get("parts", [])
    raw_text = "".join(
        p.get("text", "") for p in parts if isinstance(p, dict) and not p.get("thought")
    ).strip()
    if not raw_text:
        raise RuntimeError("Gemini API returned empty text")

    if raw_text.startswith("```"):
        raw_text = raw_text.strip("`").lstrip("json").strip()
    coaching_obj = _validate_and_normalize_coaching_json(
        json.loads(raw_text),
        highlight_offset=highlight_offset,
        clip_dur=clip_dur,
    )

    usage = raw_resp.get("usageMetadata") or {}
    prompt_tokens = int(usage.get("promptTokenCount") or 0)
    cand_tokens = int(usage.get("candidatesTokenCount") or 0)
    thought_tokens = int(usage.get("thoughtsTokenCount") or 0)
    total_tokens = int(usage.get("totalTokenCount") or (prompt_tokens + cand_tokens + thought_tokens))

    audio_tokens = None
    for detail in usage.get("promptTokensDetails") or []:
        if isinstance(detail, dict) and detail.get("modality") == "AUDIO":
            audio_tokens = int(detail.get("tokenCount") or 0)
            break
    if audio_tokens is None:
        audio_tokens = min(prompt_tokens, int(round(clip_dur * 25)))
    text_prompt_tokens = max(0, prompt_tokens - audio_tokens)
    output_tokens_billed = cand_tokens + thought_tokens

    if "3.5-flash" in used_model:
        # Gemini 3.5 Flash: Input $1.50/1M, Output (incl. thoughts) $9.00/1M
        usd_cost = (prompt_tokens / 1_000_000.0) * 1.50 + (output_tokens_billed / 1_000_000.0) * 9.00
        krw_cost = round(usd_cost * 1400.0, 2)
        usage_payload: dict[str, Any] = {
            "prompt_tokens": prompt_tokens,
            "audio_tokens": audio_tokens,
            "text_prompt_tokens": text_prompt_tokens,
            "candidates_tokens": cand_tokens,
            "thoughts_tokens": thought_tokens,
            "total_tokens": total_tokens,
            "estimated_usd": round(usd_cost, 6),
            "estimated_krw": krw_cost,
        }
    else:
        # Gemini 3.8 Flash: Intro $0.75 / $3.75 (2026), Standard $1.50 / $7.50 (2027+)
        usd_cost_intro = (prompt_tokens / 1_000_000.0) * 0.75 + (output_tokens_billed / 1_000_000.0) * 3.75
        usd_cost_std = (prompt_tokens / 1_000_000.0) * 1.50 + (output_tokens_billed / 1_000_000.0) * 7.50
        krw_cost = round(usd_cost_intro * 1400.0, 2)
        usage_payload = {
            "prompt_tokens": prompt_tokens,
            "audio_tokens": audio_tokens,
            "text_prompt_tokens": text_prompt_tokens,
            "candidates_tokens": cand_tokens,
            "thoughts_tokens": thought_tokens,
            "total_tokens": total_tokens,
            "estimated_usd": round(usd_cost_intro, 6),
            "estimated_krw": krw_cost,
            "estimated_usd_2027_std": round(usd_cost_std, 6),
            "estimated_krw_2027_std": round(usd_cost_std * 1400.0, 2),
        }

    return {
        "model": used_model,
        "lang": lang_norm,
        "daw_id": daw_norm,
        "latency_ms": latency_ms,
        "audio_payload_kb": round(len(mp3_bytes) / 1024.0, 1),
        "coaching": coaching_obj,
        "usage": usage_payload,
    }


class SupabaseShellGuard:
    """Server-side JWT verification, per-user concurrency lock, IP/day limits & shell deduction."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._inflight_users: set[str] = set()
        self._ip_log: dict[str, list[float]] = {}
        self._day_count: dict[str, Any] = {"day": "", "n": 0}

    def check_quota(self, ip: str) -> None:
        per_ip_hr = int(os.environ.get("DEEP_COACH_LIMIT_PER_IP_HOUR", "8"))
        per_day = int(os.environ.get("DEEP_COACH_LIMIT_PER_DAY", "150"))
        now = time.time()
        today = datetime.now().strftime("%Y-%m-%d")
        with self._lock:
            if self._day_count["day"] != today:
                self._day_count = {"day": today, "n": 0}
            if per_day > 0 and self._day_count["n"] >= per_day:
                raise HTTPException(
                    status_code=429,
                    detail="금일 정밀 AI 청음 코칭 서버 한도가 모두 소진되었습니다. 내일 다시 이용해 주세요.",
                )
            recent = [t for t in self._ip_log.get(ip, []) if now - t < 3600.0]
            if per_ip_hr > 0 and len(recent) >= per_ip_hr:
                raise HTTPException(
                    status_code=429,
                    detail=f"시간당 정밀 코칭 요청 한도({per_ip_hr}회)를 초과했습니다. 잠시 후 다시 시도해 주세요.",
                )
            recent.append(now)
            self._ip_log[ip] = recent
            self._day_count["n"] += 1

    def acquire_user_inflight(self, user_id: str) -> bool:
        with self._lock:
            if user_id in self._inflight_users:
                return False
            self._inflight_users.add(user_id)
            return True

    def release_user_inflight(self, user_id: str) -> None:
        with self._lock:
            self._inflight_users.discard(user_id)

    def _supabase_request(
        self,
        path: str,
        bearer_token: str,
        method: str = "GET",
        payload: dict[str, Any] | None = None,
    ) -> Any:
        cfg = _load_runtime_config()
        sb_url = cfg["supabase_url"]
        sb_key = cfg["supabase_anon_key"]
        if not sb_url or not sb_key:
            raise HTTPException(status_code=500, detail="Supabase server configuration missing")

        url = f"{sb_url}{path}"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {
            "apikey": sb_key,
            "Authorization": f"Bearer {bearer_token}",
            "Content-Type": "application/json",
        }
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw = resp.read().decode("utf-8")
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403):
                raise HTTPException(status_code=401, detail="로그인이 필요하거나 세션이 만료되었습니다.") from e
            raise HTTPException(status_code=502, detail=f"Supabase verification error (HTTP {e.code})") from e
        except Exception as e:
            raise HTTPException(status_code=502, detail="인증 서버 연결 중 오류가 발생했습니다.") from e

    def verify_user_and_balance(self, bearer_token: str, required_shells: int = 3) -> dict[str, Any]:
        if not bearer_token or bearer_token.count(".") != 2:
            raise HTTPException(status_code=401, detail="로그인이 필요한 기능입니다.")

        try:
            rows = self._supabase_request(
                "/rest/v1/user_wallets?select=user_id,tokens,billing_blocked&limit=1",
                bearer_token=bearer_token,
                method="GET",
            )
        except HTTPException as exc:
            # Backward compatibility before billing_blocked column migration runs
            if exc.status_code != 401:
                raise
            rows = self._supabase_request(
                "/rest/v1/user_wallets?select=user_id,tokens&limit=1",
                bearer_token=bearer_token,
                method="GET",
            )

        if not isinstance(rows, list) or len(rows) == 0:
            raise HTTPException(status_code=401, detail="유효한 사용자 지갑을 찾을 수 없습니다.")

        wallet = rows[0]
        if bool(wallet.get("billing_blocked", False)):
            raise HTTPException(
                status_code=403,
                detail="부정 환불 이력으로 서비스 이용이 제한된 계정입니다. 1:1 고객센터에 문의해 주세요.",
            )

        tokens = int(wallet.get("tokens") or 0)
        if tokens < required_shells:
            raise HTTPException(
                status_code=402,
                detail=f"조개가 부족합니다. (필요: {required_shells}개, 보유: {tokens}개)",
            )
        return {"user_id": str(wallet["user_id"]), "tokens": tokens}

    def consume_user_shells(
        self,
        bearer_token: str,
        cost: int = 3,
        feature: str = "studio_feature",
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "p_cost": int(cost),
            "p_feature": str(feature or "studio_feature")[:64],
            "p_meta": meta,
        }
        try:
            res = self._supabase_request(
                "/rest/v1/rpc/consume_shells",
                bearer_token=bearer_token,
                method="POST",
                payload=payload,
            )
        except HTTPException as exc:
            # Fallback to legacy 1-arg RPC signature before SQL migration runs
            if exc.status_code not in (400, 401, 502):
                raise
            res = self._supabase_request(
                "/rest/v1/rpc/consume_shells",
                bearer_token=bearer_token,
                method="POST",
                payload={"p_cost": int(cost)},
            )

        if isinstance(res, dict) and res.get("blocked"):
            raise HTTPException(
                status_code=403,
                detail=str(res.get("message") or "부정 환불 이력으로 서비스 이용이 제한된 계정입니다."),
            )
        if not isinstance(res, dict) or not res.get("ok"):
            tokens = int(res.get("tokens", 0)) if isinstance(res, dict) else 0
            raise HTTPException(
                status_code=402,
                detail=f"조개 차감 실패 (보유: {tokens}개)",
            )
        return res

    def reward_daily_analysis_shell(self, bearer_token: str) -> dict[str, Any] | None:
        """Best-effort daily +1 shell gift after a logged-in user completes a single track analysis."""
        clean = (bearer_token or "").strip()
        if not clean or clean.count(".") != 2:
            return None
        try:
            res = self._supabase_request(
                "/rest/v1/rpc/reward_daily_analysis_shell",
                bearer_token=clean,
                method="POST",
                payload={},
            )
            if isinstance(res, dict) and "tokens" in res:
                return {
                    "awarded": bool(res.get("awarded", False)),
                    "tokens": int(res.get("tokens") or 0),
                }
        except Exception as exc:
            print(f"[daily_analysis_reward] skipped: {exc}")
        return None
