"""Dynamic AI Sound Doctor diagnostic engine and Doctor QA knowledge base builder."""

from __future__ import annotations

import json
import os

from runtime import HERE_DIR
from scoring_engine import (
    GENRE_AIR_MIN_PCT,
    GENRE_LUFS_TARGETS,
    GENRE_SUB_MAX_PCT,
    evaluate_tonal_corridor,
)

_DOCTOR_KB_PATH = os.path.join(HERE_DIR, "doctor_qa_kb.json")
try:
    with open(_DOCTOR_KB_PATH, "r", encoding="utf-8") as f:
        DOCTOR_KB = json.load(f)
    print(f"✅ AI Sound Doctor 지식 뱅크(doctor_qa_kb.json) 로드 완료! (모듈 {len(DOCTOR_KB.get('defect_modules', {}))}종)")
except Exception as _kb_err:
    print(f"⚠️ doctor_qa_kb.json 로드 실패(폴백 사용): {_kb_err}")
    DOCTOR_KB = {"genre_benchmarks": {}, "defect_modules": {}, "ar_playbooks": {}, "decision_tree": {}}


def generate_sound_doctor(
    features: dict,
    timeline: list,
    genre: str,
    chart_target: dict,
    clap_diag: dict | None = None,
    top_ref: dict | None = None,
    final_score: float = 65.0,
    studio_metering: dict | None = None,
    is_instrumental: bool = False,
    is_lossy: bool = False,
):
    """동적 AI Sound Doctor:
    - 1위 유사 히트곡(similar_tracks[0])과 1:1 델타 비교
    - 18종 음향·구조·스튜디오(pro_dsp) 결함 모듈 중 심각도(Severity) 상위 3개 동적 선별
    - 보컬 트랙 vs 인스트루멘탈(보컬 미검출) 자동 분기
    - 이원화 출력: 상단(ar_summary / text: A&R 대중성·멜로디 각인·숏폼 바이럴·차트인 포텐셜) + 하단(pro_prescription: 프로듀서 DAW 실전 수치)
    """
    dance = float(features["danceability"])
    energy = float(features["energy"])
    loudness = float(features["loudness"])
    tempo = max(60.0, float(features["tempo"]))
    speech = float(features["speechiness"])
    acoust = float(features["acousticness"])
    valence = float(features.get("valence", 0.5))
    key_name = features.get("key_name", "C Major")
    spec = features.get("spectral_profile", {})
    sm = studio_metering or features.get("studio_metering") or {}
    ls = sm.get("loudness_standard") or {}
    tp_info = sm.get("true_peak") or {}
    sp_info = sm.get("stereo_phase") or {}
    mx_info = sm.get("mix_separation_proxy") or {}
    bands_ms = sm.get("spectral_bands_ms") or {}

    lufs_val = round(float(ls.get("integrated_lufs", loudness)), 1)
    lra_lu = round(float(ls.get("lra_lu", 5.5)), 1)
    tp_db = round(float(tp_info.get("true_peak_dbtp", -1.0)), 2)
    phase_corr = round(float(sp_info.get("phase_correlation", 0.75)), 3)
    low_120_side = round(float(sp_info.get("low_120hz_side_pct", 10.0)), 1)
    low_120_corr = round(float(sp_info.get("low_120hz_phase_corr", 0.85)), 3)
    v_mud_db = round(float(mx_info.get("vocal_to_mud_db", 0.0)), 2)
    c_foc_db = mx_info.get("center_vocal_focus_db")
    punch_db = round(float(mx_info.get("transient_punch_db", 12.0)), 1)

    sub_pct = float(spec.get("sub_pct", 18.0))
    low_mud_pct = float(spec.get("low_mud_pct", 32.0))
    mid_body_pct = float(spec.get("mid_body_pct", 28.0))
    presence_pct = float(spec.get("presence_pct", 14.0))
    air_pct = float(spec.get("air_pct", 4.5))
    kick_hz = int(spec.get("kick_fund_hz", 62))
    mud_hz = int(bands_ms.get("mud_peak_hz") or spec.get("mud_peak_hz", 235))
    boxy_hz = int(spec.get("boxy_peak_hz", 460))
    harsh_hz = int(spec.get("harsh_peak_hz", 3350))
    sib_hz = int(bands_ms.get("sibilance_peak_hz") or spec.get("sibilance_peak_hz", 6800))
    crest_db = float(spec.get("crest_factor_db", 9.5))
    stereo_w = int(spec.get("stereo_width_pct", 32))
    low_sum = round(sub_pct + low_mud_pct, 1)

    genre_lower = (genre or "pop").lower()
    genre_target_lufs = GENRE_LUFS_TARGETS.get(genre_lower, float(chart_target.get("loudness", -8.5)))
    genre_air_min = GENRE_AIR_MIN_PCT.get(genre_lower, 5.0)
    genre_sub_max = GENRE_SUB_MAX_PCT.get(genre_lower, 26.5)

    true_air_pct = bands_ms.get("air_10000_16000_pct")
    sib_pct_48k = bands_ms.get("sibilance_4500_8000_pct")
    sib_vs_vocal_db = bands_ms.get("sibilance_vs_vocal_db")
    mud_vs_body_db = bands_ms.get("mud_vs_body_db")
    eff_lossy = bool(is_lossy or sm.get("source_is_lossy", False))
    tonal_eval = evaluate_tonal_corridor(sm.get("tonal_balance_pink"), genre_lower, is_lossy=eff_lossy)
    tb = tonal_eval.get("bands") or {}

    sc_release_ms = int(round((60000.0 / tempo) / 4.0))
    predelay_ms = int(round((60000.0 / tempo) / 8.0))
    dotted_8th_ms = int(round((60000.0 / tempo) * 0.75))

    # 1위 유사 히트곡(similar_tracks[0])과 1:1 델타 기준점 설정 (통합 LUFS 기준으로 통일)
    ref_title = f"{top_ref['title']} ({top_ref['artist']})" if top_ref else f"{genre.upper()} 차트 1위권 평균"
    ref_loud = float(top_ref.get("raw_loudness", genre_target_lufs)) if top_ref else genre_target_lufs
    ref_bpm = int(top_ref.get("bpm", chart_target.get("bpm", 118))) if top_ref else int(chart_target.get("bpm", 118))
    ref_energy = int(top_ref.get("raw_energy", int(chart_target.get("energy", 0.74) * 100))) if top_ref else int(chart_target.get("energy", 0.74) * 100)
    ref_groove = int(top_ref.get("raw_danceability", int(chart_target.get("danceability", 0.72) * 100))) if top_ref else int(chart_target.get("danceability", 0.72) * 100)

    my_energy = int(round(energy * 100))
    my_dance = int(round(dance * 100))
    loud_vs_ref = round(lufs_val - ref_loud, 1)
    loud_vs_target = round(lufs_val - genre_target_lufs, 1)
    energy_vs_ref = my_energy - ref_energy
    groove_vs_ref = my_dance - ref_groove
    bpm_vs_ref = int(round(tempo)) - ref_bpm

    ref_delta_str = f"근접 히트곡 [{ref_title}] 대비 음압 {loud_vs_ref:+.1f} LUFS · 에너지 {energy_vs_ref:+d}%p · 그루브 {groove_vs_ref:+d}%p"

    top_defect = (clap_diag or {}).get("top_defect", "mud_low")
    all_probs = (clap_diag or {}).get("all_probs", {})
    clean_pct = float((clap_diag or {}).get("clean_master_pct", 18.0))

    intro_e = timeline[0]["energy"] if len(timeline) >= 4 else 50
    verse_e = timeline[1]["energy"] if len(timeline) >= 4 else 60
    chorus_e = timeline[2]["energy"] if len(timeline) >= 4 else 75
    outro_e = timeline[3]["energy"] if len(timeline) >= 4 else 55
    verse_db = timeline[1]["loudness"] if len(timeline) >= 4 else -10.0
    chorus_db = timeline[2]["loudness"] if len(timeline) >= 4 else -8.0
    drop_jump = chorus_e - verse_e
    db_jump = round(chorus_db - verse_db, 1)

    # 15종 음향·구조 진단 모듈 (severity 점수가 높은 TOP 3를 동적 선별)
    modules = []

    # [M01] 중저역 부밍/마스킹 (mud_low) - 5-Band/48kHz 밀도비/Tonal Corridor 통합
    lm_band = tb.get("low_mid_250_500") or {}
    lm_high_delta = float(lm_band["delta_db"]) if lm_band.get("status") == "HIGH" else 0.0
    sev_mud_band = (low_sum - 42.5) * 2.2 + (8.0 if top_defect == "mud_low" else 0.0) if low_sum > 42.0 else -10.0
    sev_mud_dsp = (-2.2 - v_mud_db) * 2.4 + (3.0 if top_defect == "mud_low" else 0.0) if v_mud_db < -2.2 else -10.0
    sev_mud_48k = (float(mud_vs_body_db) - 2.6) * 3.6 + (4.0 if top_defect == "mud_low" else 0.0) if (mud_vs_body_db is not None and float(mud_vs_body_db) > 3.2) else -10.0
    sev_mud_corr = (lm_high_delta * 3.5) + (3.0 if top_defect == "mud_low" else 0.0) if lm_high_delta > 0.5 else -10.0
    sev_mud = max(sev_mud_band, sev_mud_dsp, sev_mud_48k, sev_mud_corr)
    modules.append((sev_mud, {
        "module_id": "M01_MUD_LOW",
        "category": f"🎛️ 중저역 부밍 해소 & 멜로디 각인력 강화 ({mud_hz}Hz · 저역 {low_sum}%)",
        "status": "warning",
        "delta_badge": f"저역 점유율 {low_sum}% · 포켓 대 저역비 {v_mud_db:+.1f}dB · 공명 {mud_hz}Hz",
        "expected_gain": "+5.8%p",
        "ar_summary": (
            f"초반 15초 숏폼 구간에서 {mud_hz}Hz 중저역 먹먹함이 리드 멜로디의 선명도를 가리고 있습니다. 중저역 안개를 걷어내면 탑라인/비트 각인력이 즉시 살아납니다."
            if is_instrumental
            else f"초반 15초 숏폼 구간에서 {mud_hz}Hz 먹먹함이 보컬 멜로디의 첫인상을 가리고 있습니다. 중저역 안개를 걷어내면 후렴구 대중성과 귀에 꽂히는 멜로디 각인력이 즉시 살아납니다."
        ),
        "text": (
            f"중저역({mud_hz}Hz) 에너지가 과밀집(저역 {low_sum}%, 포켓비 {v_mud_db:+.1f}dB)되어 리드 멜로디와 스네어 어택을 마스킹하고 있습니다."
            if is_instrumental
            else f"중저역({mud_hz}Hz) 에너지가 과밀집(전체 {low_sum}%)되어 보컬 전달력과 스네어 어택을 마스킹하고 있습니다."
        ),
        "pro_prescription": {
            "step1": f"다이나믹 EQ 컷: 베이스·신스 버스 {mud_hz}Hz(Q=2.6) 대역을 -2.0dB ~ -3.0dB 다이나믹 감쇄",
            "step2": f"킥·베이스 분리: 킥 기본주파수({kick_hz}Hz) 기준 사이드체인 릴리즈를 {sc_release_ms}ms({int(tempo)}BPM 1/16음표)로 설정",
            "step3": "초저역 위상 정리: 마스터 Mid 30Hz, Side 110Hz 이하 24dB/oct 하이패스 필터 적용"
        }
    }))

    # [M02] 보컬/리드 매몰 / 존재감 부족 (vocal_buried) - Presence% 또는 Pink-Noise 2-6kHz Hi-Mid 이탈 기준
    m02_thresh = 16.0 if is_instrumental else 18.0
    hm_band = tb.get("hi_mid_2000_6000") or {}
    hm_low_dev = abs(float(hm_band["delta_db"])) if hm_band.get("status") == "LOW" else 0.0
    sev_voc_pct = (
        (m02_thresh + 0.5 - presence_pct) * (1.8 if is_instrumental else 2.5)
        + (4.0 if (is_instrumental and top_defect == "vocal_buried") else (8.0 if top_defect == "vocal_buried" else 0.0))
        if presence_pct < m02_thresh
        else -10.0
    )
    sev_voc_corr = (
        (hm_low_dev * 3.0) + (3.0 if top_defect == "vocal_buried" else 0.0)
        if hm_low_dev > 0.5
        else -10.0
    )
    sev_voc = max(sev_voc_pct, sev_voc_corr)
    modules.append((sev_voc, {
        "module_id": "M02_VOCAL_BURIED",
        "category": (
            f"🎹 리드 악기 존재감 & 센터 멜로디 포켓 보강 (Presence {presence_pct}%)"
            if is_instrumental
            else f"🎤 메인 보컬 전면 배치 & 가사 전달력 강화 (Presence {presence_pct}%)"
        ),
        "status": "warning",
        "delta_badge": (
            f"리드 Presence 대역 {presence_pct}% (권장 16~40%)"
            if is_instrumental
            else f"보컬 존재감 대역 {presence_pct}% (권장 18~40%)"
        ),
        "expected_gain": "+5.5%p",
        "ar_summary": (
            f"보컬이 없는 인스트루멘탈 트랙 기준, 반주 중역대({boxy_hz}Hz)가 두터워 리드 악기 멜로디가 한 발짝 뒤로 물러나 있습니다. 핵심 멜로디 대역을 열어주면 비트 완성도가 올라갑니다."
            if is_instrumental
            else f"대중이 노래를 기억하는 핵심은 보컬 탑라인입니다. 현재 반주 악기({boxy_hz}Hz)에 보컬이 반 발짝 뒤로 밀려 있어, 보컬을 전면으로 끌어당기면 차트인 포텐셜이 크게 상승합니다."
        ),
        "text": (
            f"반주의 {boxy_hz}Hz 중역대({mid_body_pct}%) 밀도가 높아 리드 멜로디 핵심 대역(1.2~4.8kHz, 현재 {presence_pct}%)이 묻히고 있습니다."
            if is_instrumental
            else f"반주 트랙의 {boxy_hz}Hz 중역대({mid_body_pct}%) 밀도가 높아 보컬 핵심 전달 대역(1.2~4.8kHz, 현재 {presence_pct}%)이 마스킹되고 있습니다."
        ),
        "pro_prescription": {
            "step1": (
                f"센터 포켓 정리: 패드·코드 버스 {boxy_hz}Hz(Q=1.8, -2.0dB)를 리드 악기 또는 추후 보컬 탑라인용으로 비워두기"
                if is_instrumental
                else f"반주 포켓 덕킹: 악기 버스 {boxy_hz}Hz(Q=1.8, -2.2dB) 및 {harsh_hz}Hz(Q=2.2, -1.8dB)를 보컬 사이드체인으로 덕킹"
            ),
            "step2": (
                f"리드 선명도 보강: 메인 신스/기타 {harsh_hz}Hz(+1.5dB, Q=1.2) 및 11kHz 하이쉘프(+1.5dB)로 윤곽 확보"
                if is_instrumental
                else f"보컬 에어 부스트: 리드 보컬 {harsh_hz}Hz(+1.5dB, Q=1.2) 및 11kHz 하이쉘프(+1.8dB)로 전면 존재감 확보"
            ),
            "step3": (
                f"공간감 분리: 리드 악기 리버브 Pre-delay를 {predelay_ms}ms로 설정해 어택이 번지지 않게 분리"
                if is_instrumental
                else f"자음 분리: 보컬 리버브 Pre-delay를 {predelay_ms}ms로 설정해 가사 첫 자음이 묻히지 않게 분리"
            ),
        }
    }))

    # [M03] 중고역 하쉬니스 피크 (harsh_high) - 틸트 보정 스펙트럼 실측 기준(41% 초과 시 발동)
    sev_harsh = (presence_pct - 40.5) * 2.2 + (6.0 if top_defect == "harsh_high" else 0.0) if presence_pct > 40.5 else -10.0
    modules.append((sev_harsh, {
        "module_id": "M03_HARSH_HIGH",
        "category": f"⚡ 중고역 피로도({harsh_hz}Hz) 제어 & 스트리밍 청감 개선",
        "status": "warning",
        "delta_badge": f"중고역 비중 {presence_pct}% (권장 18~40%) · 공명 피크 {harsh_hz}Hz",
        "expected_gain": "+4.2%p",
        "ar_summary": f"볼륨을 높였을 때 {harsh_hz}Hz 대역의 날카로운 질감이 청취 피로도를 높여 반복 재생(리텐션)을 방해할 수 있습니다. 고역을 매끄럽게 다듬으면 장시간 스트리밍 잔존율이 올라갑니다.",
        "text": f"{harsh_hz}Hz 공명 피크가 강하게 검출되어 스트리밍 AAC/Opus 인코딩 시 고역 거칠음이 부각될 수 있습니다.",
        "pro_prescription": {
            "step1": f"공명 억제: Soothe 또는 다이나믹 EQ로 {harsh_hz}Hz(Q=4.0) 피크 발생 시에만 -2.2dB 자동 감쇄",
            "step2": f"하모닉 보상: 깎인 중고역 대신 {mud_hz + 40}Hz 대역에 테이프 새추레이션을 살짝 더해 따뜻한 밀도감 유지",
            "step3": "트루피크 제어: 고역 트랜지언트 클리핑 방지를 위해 오버샘플링(4x) 리미터 적용"
        }
    }))

    # [M04] 치찰음/고역 피크 과다 (sibilance_peak) - 48kHz 4.5-8kHz 대역 밀도비 기준 (10kHz+ 에어감과 분리)
    if sib_vs_vocal_db is not None:
        sev_sib = (float(sib_vs_vocal_db) - 2.2) * 3.8 if float(sib_vs_vocal_db) > 2.2 else -10.0
        if sev_sib > 0.0 and sib_hz >= 5500:
            sev_sib += 2.5
    else:
        sev_sib = (air_pct - 22.5) * 2.0 + (5.0 if sib_hz >= 6500 else 0.0) if air_pct > 23.0 else -10.0
    modules.append((sev_sib, {
        "module_id": "M04_SIBILANCE",
        "category": (
            f"🐍 심벌·신스 고역 스파이크({sib_hz}Hz) 정밀 디에싱"
            if is_instrumental
            else f"🐍 보컬·심벌 치찰음({sib_hz}Hz) 정밀 디에싱"
        ),
        "status": "warning",
        "delta_badge": f"고역 피크 {sib_hz}Hz · 고역 Air {air_pct}% (권장 6~22%)",
        "expected_gain": "+4.1%p",
        "ar_summary": (
            f"스마트폰 스피커 환경에서 하이햇·신스 고역({sib_hz}Hz)이 날카롭게 튀면 AI/디지털 특유의 거친 질감이 도드라집니다. 초고역 피크만 정돈해도 훨씬 고급스러운 마스터링이 됩니다."
            if is_instrumental
            else f"스마트폰 스피커 환경에서 ㅅ·ㅈ·ㅊ 발음({sib_hz}Hz)이 날카롭게 튀면 믹스 완성도가 떨어져 보입니다. 치찰음만 매끄럽게 정돈해도 상업 발매급 보컬 퀄리티로 격상됩니다."
        ),
        "text": (
            f"하이햇 및 신스 배음이 겹치는 {sib_hz}Hz 대역에서 순간적인 고역 스파이크가 감지되었습니다."
            if is_instrumental
            else f"보컬 및 하이햇이 겹치는 {sib_hz}Hz 대역에서 순간적인 고역 스파이크가 감지되었습니다."
        ),
        "pro_prescription": {
            "step1": f"Split-Band 디에싱: {'신스/하이햇 버스' if is_instrumental else '보컬 트랙'} {sib_hz}Hz(5.5~9kHz 밴드)에 Threshold를 맞춰 최대 -3.8dB 감쇄",
            "step2": f"심벌 고역 제어: 오버헤드·하이햇 버스 {sib_hz}Hz 대역을 다이나믹 EQ로 -2.0dB 부드럽게 제어",
            "step3": "리버브 프리필터: 리버브 Send 앞단에 6.5kHz 로우패스 필터를 걸어 고역 거칠음이 공간에 번지는 현상 차단"
        }
    }))

    # [M05] 스테레오 공간감 협소 (narrow_stereo) - 장르별 센터 밀도 감안 후 실제 좁을 때만 발동
    narrow_hard_thresh = 16 if genre_lower == "hip-hop" else 19
    narrow_soft_thresh = 19 if genre_lower == "hip-hop" else 22
    if stereo_w < narrow_hard_thresh:
        sev_narrow = (narrow_hard_thresh + 2.0 - stereo_w) * 1.9 + (8.0 if top_defect == "narrow_dry" else 0.0)
    elif stereo_w < narrow_soft_thresh and top_defect == "narrow_dry":
        sev_narrow = (narrow_soft_thresh + 2.0 - stereo_w) * 1.5 + 2.5
    else:
        sev_narrow = -10.0
    modules.append((sev_narrow, {
        "module_id": "M05_NARROW_STEREO",
        "category": f"🌌 와이드 스테레오 스케일 확장 (현재 폭 {stereo_w}%)",
        "status": "warning",
        "delta_badge": f"스테레오 폭 {stereo_w}% (권장 24~58%)",
        "expected_gain": "+4.5%p",
        "ar_summary": "사운드가 가운데로만 몰려 있어 상업 히트곡 특유의 탁 트인 입체감이 부족합니다. 후렴구 좌우 공간감을 넓히면 곡의 체급과 몰입도가 단숨에 커집니다.",
        "text": f"Mid/Side 에너지 분석 결과 Side 채널 비율({stereo_w}%)이 낮아 후렴구 공간 스케일이 좁게 형성되어 있습니다.",
        "pro_prescription": {
            "step1": "Mid/Side EQ: 마스터 Side 채널 8.5kHz 이상을 +2.0dB 하이쉘프 부스트해 좌우 개방감 확보",
            "step2": f"박자 동기화 공간감: {predelay_ms}ms Pre-delay와 {dotted_8th_ms}ms 점8분 딜레이를 코러스 더블링 트랙에 14% 블렌딩",
            "step3": (
                "코러스 와이드닝: 패드·서브 리드 악기를 좌/우 65% 이상 패닝해 센터 멜로디 공간 분리"
                if is_instrumental
                else "코러스 와이드닝: 백업 보컬 및 패드 악기를 좌/우 65% 이상 패닝해 센터 리드 보컬 공간 분리"
            ),
        }
    }))

    # [M06] 드럼 트랜지언트/어택 약화 (weak_transient) - 실제 그루브/펀치가 낮을 때만 CLAP 연동
    sev_trans_dance = (0.58 - dance) * 42.0 + (8.0 if top_defect == "weak_transient" else 0.0) if dance < 0.58 else -10.0
    sev_trans_punch = (9.5 - punch_db) * 2.6 + (5.0 if top_defect == "weak_transient" else 0.0) if punch_db < 9.5 else -10.0
    sev_trans = max(sev_trans_dance, sev_trans_punch)
    modules.append((sev_trans, {
        "module_id": "M06_WEAK_TRANSIENT",
        "category": f"🥁 드럼 어택 타격감 & 숏폼 리듬 그루브 보강 (킥 {kick_hz}Hz · 펀치 {punch_db}dB)",
        "status": "warning",
        "delta_badge": f"트랜지언트 펀치 {punch_db}dB · 내 그루브 {my_dance}% (레퍼런스 {ref_groove}%)",
        "expected_gain": "+5.2%p",
        "ar_summary": f"릴스·틱톡 15초 챌린지에서 리스너의 고개를 끄덕이게 만드는 건 드럼 첫 박의 펀치감입니다. 레퍼런스(그루브 {ref_groove}%) 대비 어택이 무디므로 타격감을 살려야 바이럴 타율이 올라납니다.",
        "text": f"파형 분석에서 드럼 어택 초기 트랜지언트 펀치({punch_db}dB)가 둔화되어 {kick_hz}Hz 킥의 리듬 추진력이 약화되었습니다.",
        "pro_prescription": {
            "step1": "트랜지언트 쉐이퍼: 드럼 버스 Attack을 +3.5dB 강조하고 Sustain을 -1.5dB 조여 선명한 타격감 확보",
            "step2": f"킥 배음 부스트: {kick_hz}Hz 펀치(+2.0dB)와 스마트폰 스피커 가청 대역인 {max(1800, harsh_hz - 600)}Hz 클릭 배음(+1.5dB) 보강",
            "step3": f"사이드체인 정밀화: 베이스 트랙에 {sc_release_ms}ms 릴리즈 사이드체인을 걸어 킥 첫머리 마스킹 제거"
        }
    }))

    # [M07] 리미터 과압축 (over_compressed) - 실제 Crest < 7.2dB 또는 LRA < 2.4 LU일 때만 발동
    if crest_db < 7.2 or lra_lu < 2.4:
        sev_overcomp = max((7.2 - crest_db) * 5.5, (2.4 - lra_lu) * 5.0) + (8.0 if top_defect == "over_compressed" else 0.0)
    else:
        sev_overcomp = -10.0
    modules.append((sev_overcomp, {
        "module_id": "M07_OVER_COMPRESSED",
        "category": f"⚠️ 리미터 과압축(Crest {crest_db}dB) 완화 & 다이내믹 복원",
        "status": "warning",
        "delta_badge": f"Crest Factor {crest_db}dB (권장 7.5~11.5dB)",
        "expected_gain": "+3.9%p",
        "ar_summary": "음압을 키우려다 파형이 과도하게 눌려 곡의 생동감과 그루브가 답답해졌습니다. 스트리밍 플랫폼은 어차피 볼륨을 자동 평준화하므로 압축을 살짝 풀어야 탄력 있는 사운드가 됩니다.",
        "text": f"피크 대비 평균 음압 격차(Crest Factor {crest_db}dB)가 낮아 트랜지언트 펀치와 공간감이 손실되고 있습니다.",
        "pro_prescription": {
            "step1": "리미터 Threshold 완화: 마스터 리미터 Gain Reduction이 최대 -3.0dB를 넘지 않도록 입력 게인 1.5dB 감쇄",
            "step2": f"멀티밴드 익스팬션: {kick_hz}Hz 저역과 스네어 중역대에 Upward Expander(+1.5dB)로 어택 복원",
            "step3": "클리퍼 분담: 리미터 단독 압축 대신 앞단 소프트 클리퍼에서 피크 1.5dB만 정리"
        }
    }))

    # [M08] 마스터링 음압 미달 & 가믹스 헤드룸 (통합 LUFS 및 장르 표준 기준 사용)
    sev_underloud = (
        (-2.0 - loud_vs_target) * 4.5 + (crest_db - 11.2) * 2.5
        if (loud_vs_target < -2.0 and crest_db >= 11.2)
        else -10.0
    )
    modules.append((sev_underloud, {
        "module_id": "M08_UNDER_LOUDNESS",
        "category": f"🎚️ 상업 차트 표준 음압 확보 (내 곡 {lufs_val} LUFS vs 기준 {genre_target_lufs} LUFS)",
        "status": "warning",
        "delta_badge": f"내 음압 {lufs_val} LUFS ({genre_lower.upper()} 기준 대비 {loud_vs_target:+.1f} LU) · Crest {crest_db}dB",
        "expected_gain": "+5.3%p",
        "ar_summary": f"{genre_lower.upper()} 상업 표준({genre_target_lufs} LUFS) 대비 내 곡({lufs_val} LUFS)의 볼륨·체급이 낮아 플레이리스트 연속 재생 시 데모곡처럼 들릴 수 있습니다. 마스터링 밀도를 끌어올려야 차트 경쟁력이 생깁니다.",
        "text": f"장르 표준({genre_target_lufs} LUFS) 대비 통합 음압이 {abs(loud_vs_target):.1f} LU 낮고 Crest Factor({crest_db}dB)가 커서 가믹스(Rough Mix) 단계의 헤드룸이 남아 있습니다.",
        "pro_prescription": {
            "step1": f"클리퍼+리미터 2단 체인: 소프트 클리퍼로 튀는 피크 2.0dB 정리 후 리미터에서 +{round(min(5.5, abs(loud_vs_target)*0.8), 1)}dB 게인 확보",
            "step2": f"버스 글루 컴프레션: 마스터 버스에 Ratio 2:1, Attack 30ms, Release {sc_release_ms}ms로 2.0dB 글루 압축",
            "step3": f"타겟 정렬: True Peak -1.0dBTP 실링 유지하며 {genre_target_lufs} LUFS 부근까지 음압 확보"
        }
    }))

    # [M09] 출력 Ceiling 게인 저하 (Crest < 11.2dB로 압축은 되었으나 볼륨만 낮을 때 발동, 유튜브 노멀라이제이션된 76점+ 마스터는 제외)
    sev_normdrop = (
        (-2.0 - loud_vs_target) * 4.2
        if (loud_vs_target < -2.0 and crest_db < 11.2 and final_score < 76.0)
        else -12.0
    )
    modules.append((sev_normdrop, {
        "module_id": "M09_GAIN_CEILING",
        "category": f"🔊 마스터 출력 Ceiling 복원 ({lufs_val} LUFS · 압축밀도 양호)",
        "status": "warning",
        "delta_badge": f"음압 {loud_vs_target:+.1f} LU · 파형 밀도 Crest {crest_db}dB (상업 기준 부합)",
        "expected_gain": "+3.6%p",
        "ar_summary": "믹스 밸런스와 압축 밀도는 이미 상업 수준에 근접했으나 최종 추출 볼륨(Ceiling)만 낮게 뽑혔습니다. 리미터 게인만 복원하면 음질 손상 없이 즉시 차트 표준 음압에 도달합니다.",
        "text": f"파형 압축률(Crest {crest_db}dB)은 상업 마스터 수준이나 통합 음압({lufs_val} LUFS)이 장르 표준 대비 {loud_vs_target:+.1f} LU 낮습니다.",
        "pro_prescription": {
            "step1": f"출력 게인 복원: 추가 압축 없이 마스터 리미터 Output/Gain을 +{round(min(4.5, abs(loud_vs_target)*0.85), 1)}dB 부스트",
            "step2": f"저역 헤드룸 확보: {mud_hz}Hz(-1.5dB)만 미세 정리해 게인 상승 시 왜곡 방지",
            "step3": f"최종 레벨링: {genre_target_lufs} LUFS 타겟과 A/B 청취하며 True Peak -1.0dBTP 정렬"
        }
    }))

    # [M10] 후렴구(Chorus) 다이내믹 폭발력 평탄화 (전 구간 고에너지 업템포 곡은 오진 방지를 위해 제외)
    sev_flat = (8.0 - drop_jump) * 1.6 + (1.0 - db_jump) * 3.0 if (drop_jump < 6 and chorus_e < 74 and energy < 0.72) else -10.0
    modules.append((sev_flat, {
        "module_id": "M10_FLAT_CHORUS",
        "category": f"📈 후렴구(Chorus) 킬링파트 폭발력 & 기승전결 낙차 설계 ({db_jump:+.1f}dB)",
        "status": "warning",
        "delta_badge": f"Verse({verse_db}dB) → Chorus({chorus_db}dB) 상승폭 {db_jump:+.1f}dB",
        "expected_gain": "+5.6%p",
        "ar_summary": (
            "벌스와 후렴의 에너지 차이가 작아 리스너가 '여기가 하이라이트다!'라고 느낄 카타르시스가 부족합니다. 드롭 직전 반 박자 정적(Silence)과 좌우 와이드 신스·퍼커션 레이어를 투입해 15초 숏폼 구간을 터뜨려야 합니다."
            if is_instrumental
            else "벌스와 후렴의 에너지 차이가 작아 리스너가 '여기가 하이라이트다!'라고 느낄 카타르시스가 부족합니다. 후렴 직전 반 박자 정적(Silence)과 좌우 더블링 보컬을 투입해 15초 숏폼 구간을 터뜨려야 합니다."
        ),
        "text": f"Verse({verse_e}%)에서 Chorus({chorus_e}%)로의 에너지 점프(+{drop_jump}%p, {db_jump:+.1f}dB)가 차트 상위권 기준(+1.5~3.0dB)보다 평탄합니다.",
        "pro_prescription": {
            "step1": f"벌스 다이어트: Verse에서 하이햇·서브 패드를 덜어내고 스테레오 폭을 {max(18, stereo_w - 12)}%로 좁혀 후렴 마진 확보",
            "step2": f"드롭 직전 정적(Silence Gap): 후렴 진입 직전 반 박자({sc_release_ms * 2}ms) 동안 리버브 테일과 드럼 일제 뮤트",
            "step3": (
                f"코러스 풀투입: 후렴 첫 박에 {kick_hz}Hz 서브드롭 + 메인 리드 레이어(+2.0dB) + Side 채널 +1.5dB 확장"
                if is_instrumental
                else f"코러스 풀투입: 후렴 첫 박에 {kick_hz}Hz 서브드롭 + 좌우 더블링 보컬(+2.0dB) + Side 채널 +1.5dB 확장"
            ),
        }
    }))

    # [M11] 리듬 바운스 & 템포 그루브 정체 (weak_groove)
    sev_groove = (-groove_vs_ref - 6.0) * 1.6 if groove_vs_ref < -8 else -6.0
    modules.append((sev_groove, {
        "module_id": "M11_WEAK_GROOVE",
        "category": f"🕺 {int(tempo)} BPM 리듬 포켓 & 당김음 바운스 강화 (그루브 {my_dance}%)",
        "status": "warning",
        "delta_badge": f"내 곡 {int(tempo)}BPM · 그루브 {my_dance}% (레퍼런스 {ref_groove}%)",
        "expected_gain": "+4.3%p",
        "ar_summary": f"상업 차트 기준(그루브 {ref_groove}%) 대비 리듬이 정박에 정직하게 머물러 있습니다. 미세한 스윙과 고스트 노트를 더하면 몸이 먼저 반응하는 트렌디한 바운스가 완성됩니다.",
        "text": f"{int(tempo)} BPM 템포에서 퍼커션 아티큘레이션({my_dance}%)이 레퍼런스({ref_groove}%) 대비 {abs(groove_vs_ref)}%p 낮게 측정되었습니다.",
        "pro_prescription": {
            "step1": "벨로시티 그루브: 16분음표 하이햇·셰이커에 강약 편차(70~118)와 6~10% 스윙(Swing) 적용",
            "step2": f"고스트 노트 배치: 메인 스네어 직전 1/16 박자({sc_release_ms}ms 앞)에 고스트 림샷을 넣어 당김음 강화",
            "step3": "베이스 포켓 조정: 베이스 노트를 드럼 킥보다 5~8ms 뒤에 배치(Lay-back)해 쫀득한 포켓감 형성"
        }
    }))

    # [M12] 초저역(Sub-bass) 과다 점유 (sub_bass_excess) - 장르별 허용치 적용
    sev_sub = (sub_pct - genre_sub_max) * 2.2 if sub_pct > genre_sub_max else -10.0
    modules.append((sev_sub, {
        "module_id": "M12_SUB_EXCESS",
        "category": f"🔊 808/서브베이스 초저역({kick_hz}Hz 이하 {sub_pct}%) 헤드룸 제어",
        "status": "warning",
        "delta_badge": f"초저역(20~90Hz) 비중 {sub_pct}% (권장 14~25%)",
        "expected_gain": "+4.0%p",
        "ar_summary": (
            "초저역 에너지가 리미터의 헤드룸을 독식하고 있어 정작 메인 리드와 중역대 타격감이 손해를 보고 있습니다. 보이지 않는 초저역 군살만 정리해도 단단하고 큰 음압을 얻을 수 있습니다."
            if is_instrumental
            else "초저역 에너지가 리미터의 헤드룸을 독식하고 있어 정작 보컬과 중역대 음압이 손해를 보고 있습니다. 보이지 않는 초저역 군살만 정리해도 단단하고 큰 음압을 얻을 수 있습니다."
        ),
        "text": f"20~90Hz 서브 대역이 전체 에너지의 {sub_pct}%를 차지해 마스터 리미터가 조기 작동(Pumping)하고 있습니다.",
        "pro_prescription": {
            "step1": f"서브 타이트닝: 32Hz 이하 초저역을 24dB/oct 하이패스 필터로 컷하고 {kick_hz}Hz 서스테인 길이를 {sc_release_ms * 2}ms 이내로 단축",
            "step2": "배음 새추레이션: 50Hz 원음 레벨을 -2.0dB 줄이는 대신 110~180Hz 2·3차 배음을 살려 모바일 가청성 확보",
            "step3": "모노 호환성: 120Hz 이하 저역은 스테레오 이미지 플러그인으로 100% Mono 고정"
        }
    }))

    # [M13] 고역 공기감(Air) 부족 및 고음역 답답함 (air_deficiency) - 핑크노이즈 6-14kHz Corridor 우선(MP3 16kHz 컷오프 방어)
    air_band = tb.get("air_6000_14000")
    if air_band is not None:
        if air_band.get("status") == "LOW" and float(air_band.get("delta_db", 0.0)) < -0.5:
            sev_air = abs(float(air_band["delta_db"])) * 2.8
        else:
            sev_air = -8.0
    elif true_air_pct is not None:
        true_air_min = max(1.2, genre_air_min * 0.45)
        if (float(true_air_pct) < 0.8) or (float(true_air_pct) < true_air_min and air_pct < genre_air_min + 2.5):
            sev_air = max((true_air_min - float(true_air_pct)) * 4.8, (genre_air_min + 1.5 - air_pct) * 2.5)
        elif air_pct < genre_air_min:
            sev_air = (genre_air_min - air_pct) * 3.0
        else:
            sev_air = -8.0
    else:
        sev_air = (genre_air_min - air_pct) * 3.0 if (air_pct < genre_air_min and acoust < 0.72) else -8.0
    modules.append((sev_air, {
        "module_id": "M13_AIR_DEFICIENCY",
        "category": f"✨ 초고역 공기감(10kHz+ Air {air_pct}%) & 윤기 보강",
        "status": "warning",
        "delta_badge": f"고역 Air 비중 {air_pct}% (권장 6.0~14%)",
        "expected_gain": "+3.8%p",
        "ar_summary": (
            "심벌·하이햇과 리드 신스의 반짝이는 고역 윤기(Air)가 부족해 막이 한 겹 씌워진 듯 들립니다. 10kHz 이상 공기감을 살짝 열어주면 메이저 스튜디오 특유의 개방감이 살아납니다."
            if is_instrumental
            else "보컬 숨소리와 심벌의 반짝이는 고역 윤기(Air)가 부족해 막이 한 겹 씌워진 듯 들립니다. 10kHz 이상 공기감을 살짝 열어주면 메이저 스튜디오 특유의 개방감이 살아납니다."
        ),
        "text": (
            f"4.8kHz 이상 고역 에너지 비율이 {air_pct}%로 낮아 리드 악기와 공간계 배음이 어둡게 감쇄되어 있습니다."
            if is_instrumental
            else f"4.8kHz 이상 고역 에너지 비율이 {air_pct}%로 낮아 보컬 브레스와 공간계 배음이 어둡게 감쇄되어 있습니다."
        ),
        "pro_prescription": {
            "step1": f"엑사이터/하이쉘프: {'리드 버스 및 ' if is_instrumental else '보컬 및 '}마스터 Side 채널 11kHz 대역을 Pultec 스타일 EQ로 +2.0dB 부스트",
            "step2": f"고역 마스킹 해제: {mud_hz}Hz 중저역 공명을 -1.8dB 감쇄해 고역 배음이 자연스럽게 들리도록 유도",
            "step3": f"쉬머 레이어링: 후렴 리드/공간계에 {predelay_ms}ms 프리딜레이의 밝은 Plate 리버브를 8% 블렌딩"
        }
    }))

    # [M14] 초반 인트로(Intro) 이탈 주의 (intro_drag)
    sev_intro = (46.0 - intro_e) * 1.5 if (intro_e < 44 and verse_e < 58) else -8.0
    modules.append((sev_intro, {
        "module_id": "M14_INTRO_HOOK",
        "category": f"⏱️ 첫 5초 인트로 스킵 방지 & 시그니처 훅 배치 (Intro {intro_e}%)",
        "status": "warning",
        "delta_badge": f"Intro 에너지 {intro_e}% → Chorus {chorus_e}%",
        "expected_gain": "+4.4%p",
        "ar_summary": (
            f"스트리밍 리스너의 40%는 첫 7초 안에 스킵 여부를 결정합니다. 현재 인트로({intro_e}%)가 다소 차분하게 시작되므로, 초반 3초 안에 시그니처 리프나 임팩트 사운드를 던져주는 편곡이 유리합니다."
            if is_instrumental
            else f"스트리밍 리스너의 40%는 첫 7초 안에 스킵 여부를 결정합니다. 현재 인트로({intro_e}%)가 다소 차분하게 시작되므로, 초반 3초 안에 시그니처 사운드나 보컬 훅을 던져주는 편곡이 유리합니다."
        ),
        "text": f"도입부(Intro) 평균 에너지가 {intro_e}%로 낮아 플레이리스트 첫 재생 시 초반 주목도가 떨어질 수 있습니다.",
        "pro_prescription": {
            "step1": (
                "티저 훅(Teaser Hook) 배치: 메인 드롭 리프 1마디를 필터링해 0:00~0:04 인트로 최전방에 배치"
                if is_instrumental
                else "티저 훅(Teaser Hook) 배치: 후렴 킬링파트 보컬 1마디를 필터링해 0:00~0:04 인트로 최전방에 배치"
            ),
            "step2": f"라이저/임팩트 연출: Verse 진입 직전 {dotted_8th_ms}ms 리버스 리버브 테일로 긴장감 유도",
            "step3": (
                "인트로 길이 단축: 전주가 14초를 넘기지 않도록 4마디 이내에서 메인 리듬/테마 진입 권장"
                if is_instrumental
                else "인트로 길이 단축: 전주가 14초를 넘기지 않도록 4마디 이내에서 메인 보컬 진입 권장"
            ),
        }
    }))

    # [M16] True Peak 인터샘플 클리핑 위험 (포맷 인식: WAV는 엄격, MP3/AAC는 코덱 오버슈트 감안)
    if eff_lossy:
        if tp_db > 2.6:
            sev_tp = 3.0 + (tp_db - 2.6) * 4.5
        elif lufs_val < -10.0 and tp_db > 0.8:
            sev_tp = 3.0 + (tp_db - 0.8) * 4.0
        else:
            sev_tp = -10.0
    else:
        sev_tp = (4.0 + tp_db * 6.5) if tp_db > -0.1 else -10.0
    modules.append((sev_tp, {
        "module_id": "M16_TRUE_PEAK_CLIP",
        "category": (
            f"⚡ 출력 피크({tp_db:+.1f}dBTP) · 최종 WAV 마스터 -1.0dBTP 정렬 권장"
            if eff_lossy
            else f"⚡ True Peak({tp_db:+.1f}dBTP) 인터샘플 클리핑 방지 & 스트리밍 헤드룸 확보"
        ),
        "status": "warning",
        "delta_badge": f"True Peak {tp_db:+.2f}dBTP (권장 -1.0dBTP 이하) · 통합 {lufs_val} LUFS",
        "expected_gain": "+3.7%p",
        "ar_summary": (
            f"MP3 변환 오버슈트를 포함해 최대 피크가 {tp_db:+.2f}dBTP로 높게 잡혔습니다. 유통 납품용 24-bit WAV 마스터는 리미터 실링을 -1.0dBTP로 맞춰야 스트리밍 코덱 왜곡이 없습니다."
            if eff_lossy
            else f"현재 최대 피크가 {tp_db:+.2f}dBTP로 0dBTP를 초과해 스포티파이·유튜브 AAC/Opus 인코딩 변환 시 고역이 찢어지거나 거친 디지털 왜곡(AI/리미터 클리핑)이 발생할 수 있습니다."
        ),
        "text": (
            f"4x 오버샘플링 계측 결과 True Peak가 {tp_db:+.2f}dBTP로 측정되었습니다. (MP3 변환 오버슈트 포함 · 최종 WAV 기준 -1.0dBTP 권장)"
            if eff_lossy
            else f"4x 오버샘플링 계측 결과 True Peak가 {tp_db:+.2f}dBTP로 스트리밍 안전 실링(-1.0dBTP)을 초과했습니다."
        ),
        "pro_prescription": {
            "step1": "리미터 실링(Ceiling) 재설정: 마스터 리미터 Out Ceiling을 -1.0dBTP로 고정하고 Oversampling(4x) 활성화",
            "step2": f"순간 피크 정리: 스네어·하이햇 버스 피크만 소프트 클리퍼로 1.2dB 눌러 통합 음압({lufs_val} LUFS) 손실 없이 피크 제어",
            "step3": "코덱 모니터링: -1.0dBTP 출력 후 AAC/MP3 프리뷰로 고역 왜곡 여부 최종 점검"
        }
    }))

    # [M17] 120Hz 이하 저역 스테레오 위상 번짐 / 모노 호환성 저하 (pro_dsp 연동)
    sev_lphase = max(
        (low_120_side - 15.0) * 1.4,
        (0.70 - low_120_corr) * 35.0,
        (0.25 - phase_corr) * 40.0,
    )
    if low_120_side <= 15.0 and low_120_corr >= 0.70 and phase_corr >= 0.25:
        sev_lphase = -10.0
    modules.append((sev_lphase, {
        "module_id": "M17_LOW_MONO_PHASE",
        "category": f"🧭 120Hz 이하 저역 위상 정리 & 모노 호환성 보강 (Side {low_120_side}%)",
        "status": "warning",
        "delta_badge": f"저역 Side 비중 {low_120_side}% · 저역 상관계수 {low_120_corr:.2f} (권장 ≥0.75)",
        "expected_gain": "+4.2%p",
        "ar_summary": "120Hz 이하 저역이 좌우로 퍼져 있어 클럽 PA나 스마트폰 모노 스피커에서 재생할 때 킥과 베이스 힘이 얇아지거나 위상 상쇄가 일어날 수 있습니다.",
        "text": f"120Hz 이하 저역 Side 에너지({low_120_side}%) 및 위상 상관계수({low_120_corr:.2f})가 불안정해 저역 펀치가 분산되고 있습니다.",
        "pro_prescription": {
            "step1": "Bass Mono 고정: 마스터 M/S EQ 또는 Imager로 110~120Hz 이하 Side 성분을 100% Mono(컷) 처리",
            "step2": f"저역 코러스/리버브 제거: 베이스·킥({kick_hz}Hz)에 걸린 스테레오 코러스·리버브의 150Hz 이하를 하이패스 컷",
            "step3": f"위상 정렬: 전체 M/S 상관계수({phase_corr:.2f})를 0.45~0.85 범위로 안정화해 모노 재생 시 펀치 유지"
        }
    }))

    # [M15] 상업 차트 스펙트럼 & 기승전결 밸런스 우수 (최종 등급 final_score와 1:1 동기화)
    if final_score >= 76.0:
        sev_good_spec = 99.0
    elif final_score >= 54.0:
        sev_good_spec = 4.5
    else:
        sev_good_spec = -10.0

    modules.append((sev_good_spec, {
        "module_id": "M15_CHART_READY_STRENGTH",
        "category": (
            f"✅ 인스트루멘탈 마스터 스펙 & {key_name} 사운드 밸런스 양호"
            if is_instrumental
            else f"✅ 상업 차트 표준 스펙트럼 & {key_name} 마스터 완성도 양호"
        ),
        "status": "good",
        "delta_badge": (
            f"저역 {low_sum}% · 리드 대역 {presence_pct}% · Crest {crest_db}dB"
            if is_instrumental
            else f"저역 {low_sum}% · 보컬 존재감 {presence_pct}% · Crest {crest_db}dB"
        ),
        "expected_gain": "최상 유지 (+2.0%p 디테일 여지)",
        "ar_summary": (
            f"보컬이 없는 인스트루멘탈 트랙 기준, 반주 밀도·주파수 밸런스·{int(tempo)}BPM 그루브가 상업 트랙 수준에 안정적으로 들어와 있습니다."
            if is_instrumental
            else f"사운드 밀도, 주파수 밸런스, {int(tempo)}BPM 그루브가 상업 차트 기준선에 안정적으로 들어와 있습니다. 15초 숏폼 구간을 중심으로 즉시 프로모션이 가능한 체급입니다."
        ),
        "text": "물리 스펙과 48kHz 청취 분석 결과, 전체 주파수 밸런스와 음압 정합도가 상업 발매 기준에 부합합니다.",
        "pro_prescription": {
            "step1": f"후렴 공간 디테일: 킬링파트 진입 시 {predelay_ms}ms 프리딜레이 리버브와 Side +1.0dB 오토메이션으로 입체감 극대화",
            "step2": f"저역 위상 최종 점검: {kick_hz}Hz 이하 서브 대역 모노 호환성 및 True Peak -1.0dBTP 안전 마진 유지",
            "step3": f"모바일 전달력 보존: {max(1800, harsh_hz - 500)}Hz 배음을 유지해 스마트폰 스피커에서도 {my_dance}% 그루브가 선명히 들리도록 고정"
        }
    }))

    # [M18] 인스트루멘탈(보컬 미검출) 전용 탑라인/포켓 & 마스터링 안내
    pocket_open = c_foc_db is None or float(c_foc_db) <= 8.5
    modules.append((-20.0, {
        "module_id": "M18_INSTRUMENTAL_POCKET",
        "category": (
            f"🎹 인스트루멘탈(보컬 미검출) · {'보컬 탑라인 진입 공간 양호' if pocket_open else '센터 1.2~4.2kHz 포켓 정리 권장'} ({lufs_val} LUFS)"
        ),
        "status": "tip",
        "delta_badge": f"포켓 대비 저역 {v_mud_db:+.1f}dB · True Peak {tp_db:+.1f}dBTP · {lufs_val} LUFS",
        "expected_gain": "인스트루멘탈 진단",
        "ar_summary": (
            f"보컬이 감지되지 않은 인스트루멘탈/비트 트랙입니다. {'센터 중역 포켓 여유가 있어 추후 보컬/랩을 얹기 좋은 구조입니다.' if pocket_open else '리드 악기가 센터 1.2~4.2kHz를 강하게 점유 중이라, 보컬을 추가할 경우 2~3dB 덕킹 공간 확보가 필요합니다.'}"
        ),
        "text": f"인스트루멘탈 기준 계측: 통합 음압 {lufs_val} LUFS, True Peak {tp_db:+.2f}dBTP, 120Hz 이하 Side {low_120_side}%.",
        "pro_prescription": {
            "step1": (
                f"보컬 추가 시: 1.2~4.2kHz 센터 대역에서 리드 신스/기타를 -1.8dB ~ -2.5dB 다이나믹 덕킹해 탑라인 자리 확보"
                if not pocket_open
                else f"보컬 추가 시: 현재 센터 포켓 여유가 양호하므로 리드 멜로디와 {boxy_hz}Hz 대역만 살짝 겹치지 않게 정리"
            ),
            "step2": f"단독 BGM/인스트 발매 시: {ref_loud}dB 기준 대비 음압({lufs_val} LUFS)과 True Peak({tp_db:+.2f}dBTP → -1.0dBTP) 정렬",
            "step3": f"저역·공간 점검: 120Hz 이하 Side({low_120_side}%) 모노 유지 및 15초 하이라이트 구간 전환 임팩트 강조"
        }
    }))

    # 심각도(severity) 순으로 정렬: 결함(sev >= 2.5)은 디테일 튜닝 이상으로 포착하고, 억지 경고 채우기는 방지
    modules.sort(key=lambda x: x[0], reverse=True)
    selected = []
    for sev, item in modules:
        if len(selected) >= 3:
            break
        if item["status"] == "good" and sev > 0.0:
            selected.append((sev, item))
        elif item["status"] != "good" and sev >= 2.5:
            selected.append((sev, item))

    if is_instrumental:
        non_good_count = sum(1 for _, it in selected if it.get("status") != "good")
        if non_good_count == 0:
            inst_item = next((it for _, it in modules if it.get("module_id") == "M18_INSTRUMENTAL_POCKET"), None)
            if inst_item is not None:
                if len(selected) >= 3:
                    selected = selected[:2] + [(3.2, inst_item)]
                else:
                    selected.append((3.2, inst_item))

    if not selected:
        selected.append(modules[0])

    feedback_list = []
    for rank_idx, (sev, item) in enumerate(selected[:3], start=1):
        if item["status"] == "good":
            prio = "합격 · CHART READY"
        elif item.get("module_id") == "M18_INSTRUMENTAL_POCKET":
            prio = "🎹 인스트루멘탈 · TOP-LINE GUIDE"
            item["status"] = "tip"
        elif final_score >= 76.0:
            # 76점 이상 상위권 트랙은 CRITICAL 빨간불 대신 디테일 튜닝으로 부드럽게 제안
            prio = "💡 디테일 튜닝 · 선택 제안"
            item["status"] = "tip"
        elif rank_idx == 1 and (sev >= 15.0 or (final_score < 54.0 and sev >= 9.5)):
            prio = "우선순위 1 · CRITICAL"
            item["status"] = "critical"
        elif sev >= 8.5 or (final_score < 54.0 and rank_idx == 1):
            prio = f"우선순위 {rank_idx} · HIGH"
            item["status"] = "warning"
        else:
            prio = "💡 디테일 튜닝 · 선택 제안"
            item["status"] = "tip"
        item["priority"] = prio
        item["ref_track"] = ref_title
        item["ref_delta_summary"] = ref_delta_str
        feedback_list.append(item)

    return feedback_list


class _SafeFormatDict(dict):
    def __missing__(self, key):
        return f"{{{key}}}"


def build_doctor_qa_context(
    audio_feats: dict,
    detected_genre: str,
    chart_target: dict,
    feedback_list: list,
    similar_tracks: list,
    engine_a_score: float,
    engine_b_score: float,
    viral_hook: dict | None = None,
) -> dict:
    """DOCTOR_KB 기반 O(1) 선택지형 챗봇 컨텍스트(doctor_qa_context) 조립."""
    kb_benchmarks = DOCTOR_KB.get("genre_benchmarks", {})
    kb_defects = DOCTOR_KB.get("defect_modules", {})
    kb_playbooks = DOCTOR_KB.get("ar_playbooks", {})
    kb_tree = DOCTOR_KB.get("decision_tree", {})

    genre_key = (detected_genre or "default").lower()
    bench = kb_benchmarks.get(genre_key) or kb_benchmarks.get("default") or {}
    spec = audio_feats.get("spectral_profile", {})

    tempo = max(60.0, float(audio_feats.get("tempo", 120.0)))
    sm_ctx = audio_feats.get("studio_metering") or {}
    ls_ctx = sm_ctx.get("loudness_standard") or {}
    loudness = float(ls_ctx.get("integrated_lufs", audio_feats.get("loudness", -8.5)))
    target_lufs = float(GENRE_LUFS_TARGETS.get(genre_key, bench.get("target_lufs", chart_target.get("loudness", -8.5))))
    lufs_delta = round(loudness - target_lufs, 1)
    gain_needed = round(max(0.5, target_lufs - loudness), 1)

    peak_freq = int(spec.get("mud_peak_hz", 235))
    harsh_hz = int(spec.get("harsh_peak_hz", 3350))
    sib_hz = int(spec.get("sibilance_peak_hz", 6800))
    kick_hz = int(spec.get("kick_fund_hz", 62))
    crest_db = round(float(spec.get("crest_factor_db", 9.5)), 1)
    stereo_w = int(spec.get("stereo_width_pct", 32))

    sc_release_ms = int(round((60000.0 / tempo) / 4.0))
    predelay_ms = int(round((60000.0 / tempo) / 8.0))
    dotted_8th_ms = int(round((60000.0 / tempo) * 0.75))

    top_ref = similar_tracks[0] if similar_tracks else None
    ref_song = f"{top_ref['title']} ({top_ref['artist']})" if top_ref else f"{genre_key.upper()} 차트 1위권 평균"
    top_fb = feedback_list[0] if feedback_list else {}
    top_issue_title = top_fb.get("category") or "사운드 밸런스 최적화"
    viral_label = (viral_hook or {}).get("label", "하이라이트 15초")

    variables = {
        "top_issue": top_issue_title,
        "peak_freq": peak_freq,
        "ref_song": ref_song,
        "ref_title": ref_song,
        "engine_a_score": round(float(engine_a_score), 1),
        "engine_b_score": round(float(engine_b_score), 1),
        "lufs_delta": lufs_delta,
        "stereo_width": stereo_w,
        "stereo_w": stereo_w,
        "genre_upper": genre_key.upper(),
        "sc_release_ms": sc_release_ms,
        "predelay_ms": predelay_ms,
        "dotted_8th_ms": dotted_8th_ms,
        "target_lufs": target_lufs,
        "current_lufs": round(loudness, 1),
        "gain_needed": gain_needed,
        "harsh_hz": harsh_hz,
        "sib_hz": sib_hz,
        "kick_hz": kick_hz,
        "crest_db": crest_db,
        "viral_label": viral_label,
        "tempo": int(round(tempo)),
        "energy": int(round(float(audio_feats.get("energy", 0.65)) * 100)),
        "groove": int(round(float(audio_feats.get("danceability", 0.65)) * 100)),
    }
    fmt_vars = _SafeFormatDict(variables)

    spotlight_issue = {
        "module_id": top_fb.get("module_id", "M15_CHART_READY_STRENGTH"),
        "title": top_issue_title,
        "one_line_summary": top_fb.get("ar_summary") or top_fb.get("text") or "상업 차트 기준에 맞춘 마스터링 밸런스 점검 결과입니다.",
        "expected_gain": top_fb.get("expected_gain", "+4.5%p"),
    }

    matched_defects = []
    for item in (feedback_list or [])[:3]:
        mod_id = item.get("module_id")
        mod_data = kb_defects.get(mod_id)
        if not mod_data:
            continue
        raw_presets = mod_data.get("daw_presets", {})
        formatted_presets = {
            daw_key: str(tmpl).format_map(fmt_vars)
            for daw_key, tmpl in raw_presets.items()
        }
        matched_defects.append({
            "module_id": mod_id,
            "title": mod_data.get("title", item.get("category", "")),
            "root_cause": str(mod_data.get("root_cause", "")).format_map(fmt_vars),
            "listening_impact": str(mod_data.get("listening_impact", "")).format_map(fmt_vars),
            "expected_gain": mod_data.get("expected_gain", item.get("expected_gain", "+4.0%p")),
            "daw_presets": formatted_presets,
        })

    if engine_a_score >= 72.0 and engine_b_score >= 72.0:
        pb_key = "both_high"
    elif engine_a_score - engine_b_score >= 8.0:
        pb_key = "high_a_low_b"
    elif engine_b_score - engine_a_score >= 8.0:
        pb_key = "low_a_high_b"
    else:
        pb_key = "both_low"

    raw_pb = kb_playbooks.get(pb_key, {})
    ar_strategy = {
        "playbook_id": pb_key,
        "title": raw_pb.get("title", ""),
        "diagnosis": str(raw_pb.get("diagnosis", "")).format_map(fmt_vars),
        "action_plan": [str(step).format_map(fmt_vars) for step in raw_pb.get("action_plan", [])],
        "promotion_tip": str(raw_pb.get("promotion_tip", "")).format_map(fmt_vars),
    }

    return {
        "spotlight_issue": spotlight_issue,
        "urgent_summary": spotlight_issue["one_line_summary"],
        "variables": variables,
        "matched_defects": matched_defects,
        "ar_strategy": ar_strategy,
        "decision_tree": kb_tree,
    }
