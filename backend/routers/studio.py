"""Deep Coach, AI Mastering, and Rhyme Checker endpoints."""

from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import threading
import time
import urllib.parse
from typing import Any, Callable

from fastapi import APIRouter, File, Form, Header, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel

from deep_coach import generate_deep_audio_coaching, slice_highlight_mp3_bytes
from mastering_engine import (
    VALID_INTENSITIES as _MASTER_INTENSITIES,
    VALID_STYLES as _MASTER_STYLES,
    normalize_master_genre as _normalize_master_genre,
    render_master_full,
    render_master_preview,
    render_master_preview_from_cache,
)
from mix_dsp_engine import (
    render_mix_full,
    render_mix_preview,
    render_mix_preview_from_cache,
)
from mix_recipe import (
    build_mix_recipe,
    normalize_mix_intensity as _normalize_mix_intensity,
)
from hub_economy import (
    EconomyError,
    HUB_ECONOMY,
    is_admin_email,
    verify_supabase_user_token,
)
from runtime import (
    DEEP_COACH_GUARD,
    audio_concurrency_slot,
    check_predict_quota,
    extract_bearer_token,
    get_client_ip,
    is_delegated_hub_request,
    save_checked_audio_upload,
)
from scoring_engine import is_lossy_filename

_MASTER_PREVIEW_LOCK = threading.Lock()
_MASTER_PREVIEW_IP_LOG: dict[str, list[float]] = {}


def _check_master_preview_quota(ip: str) -> None:
    max_calls = int(os.environ.get("MASTER_PREVIEW_LIMIT_10MIN", "30"))
    if max_calls <= 0:
        return
    now = time.time()
    with _MASTER_PREVIEW_LOCK:
        recent = [ts for ts in _MASTER_PREVIEW_IP_LOG.get(ip, []) if now - ts < 600]
        if len(recent) >= max_calls:
            raise HTTPException(
                status_code=429,
                detail="무료 마스터링 미리듣기 요청이 잠시 집중되었습니다. 몇 분 후 다시 시도해 주세요.",
            )
        recent.append(now)
        _MASTER_PREVIEW_IP_LOG[ip] = recent
        if len(_MASTER_PREVIEW_IP_LOG) > 3000:
            for k in [k for k, v in _MASTER_PREVIEW_IP_LOG.items() if not v or now - v[-1] > 600]:
                _MASTER_PREVIEW_IP_LOG.pop(k, None)


class RhymeAnalyzeRequest(BaseModel):
    lyrics: str
    bpm: float | None = None
    genre: str | None = None
    lang: str = "ko"


class MixRecipeRequest(BaseModel):
    analysis_payload: dict[str, Any] = {}
    intensity: str = "standard"
    file_name: str | None = None


def _parse_optional_json_dict(raw: str | None) -> dict[str, Any] | None:
    if not raw or not str(raw).strip():
        return None
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None


def build_studio_router(extract_features_fn: Callable[[str], Any]) -> APIRouter:
    router = APIRouter(tags=["studio"])

    @router.post("/api/deep-coach")
    async def deep_coach_endpoint(
        request: Request,
        file: UploadFile = File(...),
        daw_id: str = Form("universal"),
        lang: str = Form("ko"),
        detected_genre: str = Form("auto"),
        bpm: str = Form(""),
        key_name: str = Form(""),
        highlight_offset: str = Form(""),
        studio_metering_json: str = Form(""),
        spectral_profile_json: str = Form("{}"),
        is_instrumental: str = Form(""),
        authorization: str | None = Header(default=None),
    ):
        bearer = extract_bearer_token(authorization)
        user_info = verify_supabase_user_token(bearer)
        user_id = user_info["user_id"]
        user_is_admin = is_admin_email(user_info.get("email"))
        delegated_hub = is_delegated_hub_request(request)
        if delegated_hub:
            if not user_is_admin:
                st = HUB_ECONOMY.get_status(user_id, is_admin=False)
                if int((st.get("daily_pass") or {}).get("deep_coach_used") or 0) <= 0:
                    raise HTTPException(
                        status_code=402,
                        detail="통합웹에서 Deep Coach 일일 패스 또는 미션 조개 승인 후 다시 시도해 주세요.",
                    )
        else:
            try:
                HUB_ECONOMY.verify_can_use(user_id, "deep_coach", is_admin=user_is_admin)
            except EconomyError as exc:
                raise exc.to_http() from exc

        DEEP_COACH_GUARD.check_quota(get_client_ip(request))
        if not DEEP_COACH_GUARD.acquire_user_inflight(user_id):
            raise HTTPException(status_code=429, detail="이전 정밀 청음 코칭을 처리 중입니다. 잠시 후 다시 시도해 주세요.")

        temp_path = None
        try:
            temp_path = await save_checked_audio_upload(
                file,
                empty_detail="빈 파일은 분석할 수 없습니다.",
                unsupported_detail="지원하지 않는 파일 형식입니다.",
            )

            parsed_metering = None
            if studio_metering_json:
                try:
                    cand_m = json.loads(studio_metering_json)
                    if isinstance(cand_m, dict) and "loudness_standard" in cand_m:
                        parsed_metering = cand_m
                except Exception:
                    parsed_metering = None

            parsed_hl = None
            if highlight_offset != "":
                try:
                    hl_cand = float(highlight_offset)
                    if hl_cand >= 0.0:
                        parsed_hl = hl_cand
                except Exception:
                    parsed_hl = None

            try:
                spec_prof = json.loads(spectral_profile_json) if spectral_profile_json else {}
            except Exception:
                spec_prof = {}

            if parsed_metering is not None and parsed_hl is not None:
                metering = parsed_metering
                hl_offset = parsed_hl
                bpm_val = float(bpm) if bpm else None
                key_val = key_name or None
            else:
                audio_feats, _, _, hl_offset, _ = extract_features_fn(temp_path)
                metering = audio_feats.get("studio_metering") or {}
                bpm_val = float(bpm) if bpm else audio_feats.get("tempo")
                key_val = key_name or audio_feats.get("key_name")
                if not spec_prof:
                    spec_prof = audio_feats.get("spectral_profile") or {}

            mp3_bytes, clip_dur = slice_highlight_mp3_bytes(
                source_audio_path=temp_path,
                highlight_offset=hl_offset,
                clip_seconds=36.0,
            )

            source_is_lossy = is_lossy_filename(file.filename)
            if isinstance(metering, dict):
                metering.setdefault("source_is_lossy", source_is_lossy)

            context_info = {
                "file_name": file.filename or "Untitled Track",
                "source_is_lossy": source_is_lossy,
                "detected_genre": detected_genre,
                "bpm": bpm_val,
                "key_name": key_val,
                "is_instrumental": str(is_instrumental).strip().lower() in {"1", "true", "yes"},
                "spectral_profile": spec_prof if isinstance(spec_prof, dict) else {},
            }

            coach_res = generate_deep_audio_coaching(
                mp3_bytes=mp3_bytes,
                clip_dur=clip_dur,
                highlight_offset=hl_offset,
                metering=metering,
                context_info=context_info,
                daw_id=daw_id,
                lang=lang,
            )

            if delegated_hub:
                econ = HUB_ECONOMY.get_status(user_id, is_admin=user_is_admin)
                deduct = {"shells_spent": 0, "used_source": "hub_delegated", "economy": econ}
            else:
                try:
                    deduct = HUB_ECONOMY.consume_feature(user_id, "deep_coach", is_admin=user_is_admin)
                except EconomyError as exc:
                    raise exc.to_http() from exc
                econ = deduct["economy"]
            return {
                "status": "success",
                "file_name": file.filename,
                "highlight_offset": round(float(hl_offset), 2),
                "deep_coach": coach_res,
                "shells_spent": int(deduct.get("shells_spent") or 0),
                "used_source": deduct.get("used_source"),
                "tokens_remaining": econ.get("mission_shells", 0),
                "economy": econ,
            }
        except HTTPException:
            raise
        except Exception as e:
            print(f"[deep_coach] 코칭 오류: {e}")
            raise HTTPException(status_code=500, detail="AI 정밀 청음 코칭 처리 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.")
        finally:
            DEEP_COACH_GUARD.release_user_inflight(user_id)
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)

    @router.post("/api/master-preview")
    async def master_preview_endpoint(
        request: Request,
        file: UploadFile | None = File(default=None),
        style: str = Form("balanced"),
        intensity: str = Form("standard"),
        genre: str = Form("auto"),
        highlight_offset: str = Form(""),
        preview_id: str = Form(""),
        skip_before: str = Form("0"),
        mix_handoff_json: str = Form(""),
    ):
        _check_master_preview_quota(get_client_ip(request))
        style_norm = style.strip().lower() if style.strip().lower() in _MASTER_STYLES else "balanced"
        inten_norm = intensity.strip().lower() if intensity.strip().lower() in _MASTER_INTENSITIES else "standard"
        genre_norm = _normalize_master_genre(genre)
        pid_clean = preview_id.strip()
        skip_b = skip_before.strip() == "1"
        mix_handoff = _parse_optional_json_dict(mix_handoff_json)

        if pid_clean and file is None:
            try:
                async with audio_concurrency_slot("fast"):
                    cached_preview = await asyncio.to_thread(
                        render_master_preview_from_cache,
                        pid_clean,
                        style_norm,
                        inten_norm,
                        skip_b,
                        genre_norm,
                        mix_handoff,
                    )
                if cached_preview is None:
                    raise HTTPException(status_code=404, detail="PREVIEW_CACHE_EXPIRED")
                return {
                    "status": "success",
                    "style": style_norm,
                    "intensity": inten_norm,
                    "genre": genre_norm,
                    **cached_preview,
                }
            except HTTPException:
                raise
            except Exception as e:
                print(f"[master_preview] 캐시 프리뷰 오류: {e}")
                raise HTTPException(status_code=500, detail="마스터링 미리듣기 처리 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.")

        if file is None:
            raise HTTPException(status_code=400, detail="마스터링할 음원 파일을 업로드해 주세요.")

        parsed_hl = None
        if highlight_offset != "":
            try:
                hl_val = float(highlight_offset)
                if hl_val >= 0.0:
                    parsed_hl = hl_val
            except Exception:
                parsed_hl = None

        temp_path = None
        try:
            temp_path = await save_checked_audio_upload(
                file,
                empty_detail="빈 파일은 마스터링할 수 없습니다.",
                unsupported_detail="지원하지 않는 오디오 파일 형식입니다.",
            )

            async with audio_concurrency_slot("fast"):
                preview = await asyncio.to_thread(
                    render_master_preview,
                    temp_path,
                    style_norm,
                    inten_norm,
                    parsed_hl,
                    30.0,
                    genre_norm,
                    mix_handoff,
                )

            return {
                "status": "success",
                "file_name": file.filename or "track.mp3",
                "style": style_norm,
                "intensity": inten_norm,
                "genre": genre_norm,
                **preview,
            }
        except HTTPException:
            raise
        except Exception as e:
            print(f"[master_preview] 마스터링 미리듣기 오류: {e}")
            raise HTTPException(status_code=500, detail="마스터링 미리듣기 처리 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.")
        finally:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)

    @router.post("/api/master-full")
    async def master_full_endpoint(
        request: Request,
        file: UploadFile = File(...),
        style: str = Form("balanced"),
        intensity: str = Form("standard"),
        genre: str = Form("auto"),
        output_format: str = Form("mp3"),
        mix_handoff_json: str = Form(""),
        authorization: str | None = Header(default=None),
    ):
        fmt_norm = "wav" if str(output_format).strip().lower() == "wav" else "mp3"
        mix_handoff = _parse_optional_json_dict(mix_handoff_json)

        bearer = extract_bearer_token(authorization)
        user_info = verify_supabase_user_token(bearer)
        user_id = user_info["user_id"]
        user_is_admin = is_admin_email(user_info.get("email"))
        delegated_hub = is_delegated_hub_request(request)
        if delegated_hub:
            if not user_is_admin:
                st = HUB_ECONOMY.get_status(user_id, is_admin=False)
                if int((st.get("daily_pass") or {}).get("master_used") or 0) <= 0:
                    raise HTTPException(
                        status_code=402,
                        detail="통합웹에서 마스터링 일일 패스 또는 미션 조개 승인 후 다시 시도해 주세요.",
                    )
        else:
            try:
                HUB_ECONOMY.verify_can_use(user_id, "mastering", is_admin=user_is_admin)
            except EconomyError as exc:
                raise exc.to_http() from exc

        DEEP_COACH_GUARD.check_quota(get_client_ip(request))
        if not DEEP_COACH_GUARD.acquire_user_inflight(user_id):
            raise HTTPException(status_code=429, detail="이전 마스터링/분석 작업을 처리 중입니다. 잠시 후 다시 시도해 주세요.")

        style_norm = style.strip().lower() if style.strip().lower() in _MASTER_STYLES else "balanced"
        inten_norm = intensity.strip().lower() if intensity.strip().lower() in _MASTER_INTENSITIES else "standard"
        genre_norm = _normalize_master_genre(genre)

        temp_path = None
        try:
            temp_path = await save_checked_audio_upload(
                file,
                empty_detail="빈 파일은 마스터링할 수 없습니다.",
                unsupported_detail="지원하지 않는 오디오 파일 형식입니다.",
            )

            async with audio_concurrency_slot("heavy"):
                audio_bytes, media_type, ext, metrics = await asyncio.to_thread(
                    render_master_full,
                    temp_path,
                    style_norm,
                    inten_norm,
                    fmt_norm,
                    genre_norm,
                    mix_handoff,
                )

            if delegated_hub:
                econ = HUB_ECONOMY.get_status(user_id, is_admin=user_is_admin)
                deduct = {"shells_spent": 0, "used_source": "hub_delegated", "economy": econ}
            else:
                try:
                    deduct = HUB_ECONOMY.consume_feature(user_id, "mastering", is_admin=user_is_admin)
                except EconomyError as exc:
                    raise exc.to_http() from exc
                econ = deduct["economy"]
            tokens_rem = econ.get("mission_shells", 0)
            spent_shells = int(deduct.get("shells_spent") or 0)

            raw_stem = os.path.splitext(os.path.basename(file.filename or "track"))[0]
            safe_ascii = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_stem).strip("_") or "kkiri_track"
            dl_name_ascii = f"{safe_ascii}_KKIRI_MASTER_{style_norm}.{ext}"
            dl_name_utf8 = urllib.parse.quote(f"{raw_stem}_KKIRI_MASTER_{style_norm}.{ext}")
            metrics_b64 = base64.b64encode(json.dumps(metrics, ensure_ascii=False).encode("utf-8")).decode("ascii")

            headers = {
                "Content-Disposition": f'attachment; filename="{dl_name_ascii}"; filename*=UTF-8\'\'{dl_name_utf8}',
                "X-KKIRI-Master-Metrics": metrics_b64,
                "X-KKIRI-Shells-Spent": str(spent_shells),
                "X-KKIRI-Used-Source": str(deduct.get("used_source") or "daily_pass"),
                "X-KKIRI-Tokens-Remaining": "" if tokens_rem is None else str(tokens_rem),
                "Cache-Control": "no-store",
            }
            return Response(content=audio_bytes, media_type=media_type, headers=headers)
        except HTTPException:
            raise
        except Exception as e:
            print(f"[master_full] 전곡 마스터링 오류: {e}")
            raise HTTPException(status_code=500, detail="전곡 마스터링 처리 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.")
        finally:
            DEEP_COACH_GUARD.release_user_inflight(user_id)
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)

    @router.post("/api/mix/recipe")
    def mix_recipe_endpoint(payload: MixRecipeRequest, request: Request = None):
        check_predict_quota(get_client_ip(request))
        recipe = build_mix_recipe(
            payload.analysis_payload,
            intensity=payload.intensity,
            file_name=payload.file_name,
        )
        return {"status": "success", "recipe": recipe}

    @router.post("/api/mix/preview")
    async def mix_preview_endpoint(
        request: Request,
        file: UploadFile | None = File(default=None),
        intensity: str = Form("standard"),
        highlight_offset: str = Form(""),
        preview_id: str = Form(""),
        skip_before: str = Form("0"),
        analysis_json: str = Form(""),
        file_name: str = Form(""),
    ):
        _check_master_preview_quota(get_client_ip(request))
        inten_norm = _normalize_mix_intensity(intensity)
        pid_clean = preview_id.strip()
        skip_b = skip_before.strip() == "1"
        parsed_analysis = _parse_optional_json_dict(analysis_json)
        eff_name = (file.filename if file is not None else "") or file_name.strip() or None

        if pid_clean and file is None:
            try:
                async with audio_concurrency_slot("fast"):
                    cached_mix = await asyncio.to_thread(
                        render_mix_preview_from_cache,
                        pid_clean,
                        parsed_analysis,
                        inten_norm,
                        eff_name,
                        skip_b,
                    )
                if cached_mix is None:
                    raise HTTPException(status_code=404, detail="PREVIEW_CACHE_EXPIRED")
                return {
                    "status": "success",
                    "intensity": inten_norm,
                    **cached_mix,
                }
            except HTTPException:
                raise
            except Exception as e:
                print(f"[mix_preview] 캐시 프리뷰 오류: {e}")
                raise HTTPException(status_code=500, detail="AI 믹싱 미리듣기 처리 중 오류가 발생했습니다.")

        if file is None:
            raise HTTPException(status_code=400, detail="AI 믹싱할 음원 파일을 업로드해 주세요.")

        parsed_hl = None
        if highlight_offset != "":
            try:
                hl_val = float(highlight_offset)
                if hl_val >= 0.0:
                    parsed_hl = hl_val
            except Exception:
                parsed_hl = None

        temp_path = None
        try:
            temp_path = await save_checked_audio_upload(
                file,
                empty_detail="빈 파일은 믹싱할 수 없습니다.",
                unsupported_detail="지원하지 않는 오디오 파일 형식입니다.",
            )
            async with audio_concurrency_slot("fast"):
                preview = await asyncio.to_thread(
                    render_mix_preview,
                    temp_path,
                    parsed_analysis,
                    inten_norm,
                    parsed_hl,
                    30.0,
                    eff_name,
                    skip_b,
                )
            return {
                "status": "success",
                "file_name": file.filename or eff_name or "track.mp3",
                "intensity": inten_norm,
                **preview,
            }
        except HTTPException:
            raise
        except Exception as e:
            print(f"[mix_preview] 믹싱 미리듣기 오류: {e}")
            raise HTTPException(status_code=500, detail="AI 믹싱 미리듣기 처리 중 오류가 발생했습니다.")
        finally:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)

    @router.post("/api/mix/render")
    async def mix_render_endpoint(
        request: Request,
        file: UploadFile = File(...),
        intensity: str = Form("standard"),
        output_format: str = Form("wav"),
        for_mastering: str = Form("0"),
        analysis_json: str = Form(""),
        authorization: str | None = Header(default=None),
    ):
        bearer = extract_bearer_token(authorization)
        user_info = verify_supabase_user_token(bearer)
        user_id = user_info["user_id"]

        DEEP_COACH_GUARD.check_quota(get_client_ip(request))
        if not DEEP_COACH_GUARD.acquire_user_inflight(user_id):
            raise HTTPException(status_code=429, detail="이전 오디오 렌더링 작업을 처리 중입니다. 잠시 후 다시 시도해 주세요.")

        inten_norm = _normalize_mix_intensity(intensity)
        fmt_norm = "wav" if str(output_format).strip().lower() == "wav" else "mp3"
        to_master = str(for_mastering or "0").strip() in {"1", "true", "yes"}
        parsed_analysis = _parse_optional_json_dict(analysis_json)

        temp_path = None
        try:
            temp_path = await save_checked_audio_upload(
                file,
                empty_detail="빈 파일은 믹싱할 수 없습니다.",
                unsupported_detail="지원하지 않는 오디오 파일 형식입니다.",
            )
            async with audio_concurrency_slot("heavy"):
                audio_bytes, media_type, ext, metrics, mix_handoff = await asyncio.to_thread(
                    render_mix_full,
                    temp_path,
                    parsed_analysis,
                    inten_norm,
                    fmt_norm,
                    to_master,
                    file.filename,
                )

            raw_stem = os.path.splitext(os.path.basename(file.filename or "track"))[0]
            safe_ascii = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_stem).strip("_") or "kkiri_track"
            dl_name_ascii = f"{safe_ascii}_KKIRI_MIX_{inten_norm}.{ext}"
            dl_name_utf8 = urllib.parse.quote(f"{raw_stem}_KKIRI_MIX_{inten_norm}.{ext}")
            metrics_b64 = base64.b64encode(json.dumps(metrics, ensure_ascii=False).encode("utf-8")).decode("ascii")
            handoff_b64 = base64.b64encode(json.dumps(mix_handoff, ensure_ascii=False).encode("utf-8")).decode("ascii")

            headers = {
                "Content-Disposition": f'attachment; filename="{dl_name_ascii}"; filename*=UTF-8\'\'{dl_name_utf8}',
                "X-KKIRI-Mix-Metrics": metrics_b64,
                "X-KKIRI-Mix-Handoff": handoff_b64,
                "Cache-Control": "no-store",
            }
            return Response(content=audio_bytes, media_type=media_type, headers=headers)
        except HTTPException:
            raise
        except Exception as e:
            print(f"[mix_render] 풀트랙 AI 믹싱 오류: {e}")
            raise HTTPException(status_code=500, detail="AI 믹싱 풀트랙 렌더링 중 오류가 발생했습니다.")
        finally:
            DEEP_COACH_GUARD.release_user_inflight(user_id)
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)

    @router.post("/api/analyze-rhyme")
    @router.post("/api/check-rhyme")
    def analyze_rhyme_endpoint(payload: RhymeAnalyzeRequest, request: Request = None):
        check_predict_quota(get_client_ip(request))
        try:
            from rhyme_engine import analyze_rhyme_payload

            return analyze_rhyme_payload(
                lyrics=payload.lyrics,
                bpm=payload.bpm,
                genre=payload.genre,
                lang=payload.lang,
            )
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=str(ve))
        except Exception as exc:
            print(f"[analyze_rhyme] 오류: {exc}")
            raise HTTPException(status_code=500, detail="라임 분석 처리 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.")

    return router
