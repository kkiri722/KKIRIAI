"""
AI Sound Doctor 사전 지식 뱅크 생성기 (build_doctor_kb.py)
- 외부 API 호출 0% · O(1) 정적 JSON (backend/doctor_qa_kb.json) 생성
- 4대 지식 축:
  1) genre_benchmarks: 10개 장르별 권장 LUFS, Crest Factor, 5-Band 주파수 비율
  2) defect_modules: M01~M15 + CLAP 6종 결함 모듈 (root_cause, listening_impact, expected_gain, daw_presets 5종)
  3) ar_playbooks: 엔진 A(곡 뼈대) vs 엔진 B(사운드) 점수 격차별 A&R 실전 전략
  4) decision_tree: 루트 질문 4개 + 각 질문당 3개의 꼬리물기 하위 질문 계층 트리
"""

import json
from pathlib import Path
from datetime import datetime, timezone


def build_genre_benchmarks() -> dict:
    return {
        "k-pop": {
            "label": "K-Pop",
            "target_lufs": -6.5,
            "lufs_range": "-7.5 ~ -5.5 LUFS",
            "crest_factor_db": 7.8,
            "bpm_range": "120 ~ 136 BPM",
            "stereo_width_pct": 38,
            "spectral_targets": {
                "sub_pct": 16.0,
                "low_mud_pct": 19.0,
                "mid_body_pct": 25.0,
                "presence_pct": 27.0,
                "air_pct": 13.0,
            },
            "mastering_note": "초반 34초 내 1st Hook 진입, 단단한 Sub-Bass와 선명한 보컬 Presence(2.5~4.5kHz), -1.0dBTP 트루피크 방어가 필수입니다.",
        },
        "pop": {
            "label": "Pop",
            "target_lufs": -7.2,
            "lufs_range": "-8.5 ~ -6.5 LUFS",
            "crest_factor_db": 8.5,
            "bpm_range": "104 ~ 124 BPM",
            "stereo_width_pct": 35,
            "spectral_targets": {
                "sub_pct": 15.0,
                "low_mud_pct": 20.0,
                "mid_body_pct": 26.0,
                "presence_pct": 26.0,
                "air_pct": 13.0,
            },
            "mastering_note": "이지리스닝 리듬 바운스와 보컬 멜로디 각인이 핵심이며, 중저역(200Hz) 마스킹을 억제해 깔끔한 보컬 포켓을 확보해야 합니다.",
        },
        "hip-hop": {
            "label": "Hip-Hop / Rap",
            "target_lufs": -7.0,
            "lufs_range": "-8.5 ~ -6.0 LUFS",
            "crest_factor_db": 8.2,
            "bpm_range": "85 ~ 110 BPM",
            "stereo_width_pct": 30,
            "spectral_targets": {
                "sub_pct": 23.0,
                "low_mud_pct": 21.0,
                "mid_body_pct": 22.0,
                "presence_pct": 23.0,
                "air_pct": 11.0,
            },
            "mastering_note": "808 Sub-Bass(40~60Hz)와 Kick(60~80Hz)의 위상 정렬 및 사이드체인 덕킹, 랩 딜리버리를 살리는 2~4kHz 어택감이 관건입니다.",
        },
        "r-n-b": {
            "label": "R&B / Soul",
            "target_lufs": -8.4,
            "lufs_range": "-9.5 ~ -7.2 LUFS",
            "crest_factor_db": 9.4,
            "bpm_range": "78 ~ 105 BPM",
            "stereo_width_pct": 34,
            "spectral_targets": {
                "sub_pct": 18.0,
                "low_mud_pct": 22.0,
                "mid_body_pct": 27.0,
                "presence_pct": 22.0,
                "air_pct": 11.0,
            },
            "mastering_note": "레이백(Lay-back) 그루브와 따뜻한 중저역(250~500Hz) 질감, 보컬 하모니의 입체적 리버브 공간감을 보존해야 합니다.",
        },
        "rock": {
            "label": "Rock / Band",
            "target_lufs": -6.8,
            "lufs_range": "-8.0 ~ -5.8 LUFS",
            "crest_factor_db": 8.0,
            "bpm_range": "112 ~ 145 BPM",
            "stereo_width_pct": 36,
            "spectral_targets": {
                "sub_pct": 12.0,
                "low_mud_pct": 21.0,
                "mid_body_pct": 29.0,
                "presence_pct": 27.0,
                "air_pct": 11.0,
            },
            "mastering_note": "일렉기타(1~3kHz)와 보컬(2.5~4kHz)의 대역 충돌을 다이나믹 EQ로 분리하고, 코러스 폭발력(Verse→Chorus +15%p 이상)을 확보해야 합니다.",
        },
        "edm": {
            "label": "EDM / Dance",
            "target_lufs": -5.8,
            "lufs_range": "-6.8 ~ -4.8 LUFS",
            "crest_factor_db": 7.0,
            "bpm_range": "122 ~ 134 BPM",
            "stereo_width_pct": 42,
            "spectral_targets": {
                "sub_pct": 20.0,
                "low_mud_pct": 17.0,
                "mid_body_pct": 23.0,
                "presence_pct": 26.0,
                "air_pct": 14.0,
            },
            "mastering_note": "강력한 Drop 에너지와 1/16박자 사이드체인 펌핑, Side 채널 100Hz 이하 모노화 및 -1.0dBTP 클리핑 방어가 중요합니다.",
        },
        "indie": {
            "label": "Indie Pop / Folk",
            "target_lufs": -9.2,
            "lufs_range": "-10.5 ~ -8.0 LUFS",
            "crest_factor_db": 10.2,
            "bpm_range": "92 ~ 122 BPM",
            "stereo_width_pct": 33,
            "spectral_targets": {
                "sub_pct": 13.0,
                "low_mud_pct": 22.0,
                "mid_body_pct": 28.0,
                "presence_pct": 25.0,
                "air_pct": 12.0,
            },
            "mastering_note": "과도한 브릭월 리미팅을 피하고 자연스러운 다이내믹과 어쿠스틱 배음(Air 10kHz+)을 살리는 투명한 마스터링이 적합합니다.",
        },
        "acoustic": {
            "label": "Acoustic / Ballad",
            "target_lufs": -11.0,
            "lufs_range": "-12.5 ~ -9.5 LUFS",
            "crest_factor_db": 11.5,
            "bpm_range": "72 ~ 108 BPM",
            "stereo_width_pct": 30,
            "spectral_targets": {
                "sub_pct": 10.0,
                "low_mud_pct": 23.0,
                "mid_body_pct": 31.0,
                "presence_pct": 24.0,
                "air_pct": 12.0,
            },
            "mastering_note": "보컬 숨소리와 통기타·피아노 바디 울림(180~300Hz)이 뭉치지 않게 미세 컷하고 넓은 다이나믹 레인지를 유지하세요.",
        },
        "jazz": {
            "label": "Jazz / Groove",
            "target_lufs": -12.5,
            "lufs_range": "-14.0 ~ -10.5 LUFS",
            "crest_factor_db": 12.8,
            "bpm_range": "85 ~ 120 BPM",
            "stereo_width_pct": 32,
            "spectral_targets": {
                "sub_pct": 11.0,
                "low_mud_pct": 22.0,
                "mid_body_pct": 32.0,
                "presence_pct": 23.0,
                "air_pct": 12.0,
            },
            "mastering_note": "업라이트 베이스의 자연스러운 배음과 브러시 스네어/심벌의 공간 잔향을 해치지 않도록 컴프레션 GR을 -1.5dB 이내로 제한하세요.",
        },
        "default": {
            "label": "Commercial Standard",
            "target_lufs": -7.5,
            "lufs_range": "-8.5 ~ -6.5 LUFS",
            "crest_factor_db": 8.8,
            "bpm_range": "100 ~ 128 BPM",
            "stereo_width_pct": 35,
            "spectral_targets": {
                "sub_pct": 15.0,
                "low_mud_pct": 20.0,
                "mid_body_pct": 26.0,
                "presence_pct": 26.0,
                "air_pct": 13.0,
            },
            "mastering_note": "스트리밍 플랫폼 라우드니스 노멀라이제이션(-14 LUFS) 환경에서도 펀치감이 무너지지 않도록 -7.5 LUFS 내외와 -1.0dBTP 마진을 권장합니다.",
        },
    }


def _make_module(
    module_id: str,
    title: str,
    severity_category: str,
    root_cause: str,
    listening_impact: str,
    expected_gain: str,
    logic: str,
    cubase: str,
    ableton: str,
    fl: str,
    free: str,
) -> dict:
    return {
        "module_id": module_id,
        "title": title,
        "severity_category": severity_category,
        "root_cause": root_cause,
        "listening_impact": listening_impact,
        "expected_gain": expected_gain,
        "daw_presets": {
            "logic": logic,
            "cubase": cubase,
            "ableton": ableton,
            "fl": fl,
            "free": free,
        },
    }


def build_defect_modules() -> dict:
    modules = {}

    # M01 ~ M15 (main.py 15종 모듈 1:1 매핑)
    modules["M01_MUD_LOW"] = _make_module(
        "M01_MUD_LOW",
        "중저역 부밍 및 Low-Mud 마스킹",
        "Frequency / Low-Mid",
        "{peak_freq}Hz 부근에 베이스·패드·보컬 바디의 배음이 과도하게 중첩되어 저역 에너지가 과밀해졌습니다.",
        "이어폰·스마트폰 스피커에서 소리가 답답하고 멍하게 들리며 보컬과 스네어의 명료도가 떨어집니다.",
        "+5.2%p",
        logic="Channel EQ: {peak_freq}Hz Bell -2.8dB (Q 2.0) + 32Hz HPF 24dB/oct | Multipressor: 80~250Hz Band Threshold -18dB, Ratio 2.5:1",
        cubase="Frequency 2 (Dynamic EQ): {peak_freq}Hz Dynamic -3.0dB (Q 2.2) + Side 90Hz Low-Cut | MultibandCompressor: Low-Mid GR -2.5dB",
        ableton="EQ Eight (M/S Mode): Mid {peak_freq}Hz -2.5dB, Side 95Hz HPF 4x | Multiband Dynamics: Low Band Downward Comp -2dB",
        fl="Fruity Parametric EQ 2: {peak_freq}Hz Dip -3.0dB + 30Hz Steep 8 Cut | Maximus: Low Band Mid/Side 분리 후 180~280Hz 억제",
        free="TDR Nova (무료): Band II {peak_freq}Hz Dynamic EQ ON, Threshold 조정으로 피크 시 -3.0dB 컷 + HPF 32Hz 활성화",
    )

    modules["M02_VOCAL_BURIED"] = _make_module(
        "M02_VOCAL_BURIED",
        "보컬 매몰 및 Presence 존재감 부족",
        "Vocal / Presence",
        "반주 신스/기타의 1.5~4kHz 대역이 보컬 포켓을 침범하여 메인 보컬의 전면 투과력이 약해졌습니다.",
        "리스너가 첫 5초 안에 가사와 멜로디를 인지하기 어려워 스트리밍 이탈률이 높아집니다.",
        "+5.8%p",
        logic="Channel EQ: 반주 버스 2.8kHz -2.0dB 포켓 컷, 보컬 트랙 3.2kHz +2.2dB (Q 1.4) | Compressor (Studio FET): 보컬 Ratio 4:1, Attack 10ms, Release 50ms",
        cubase="Frequency 2: 보컬 사이드체인으로 반주 그룹 2.5~3.5kHz Dynamic -2.2dB 덕킹 | VintageCompressor: 보컬 펀치 +3dB GR",
        ableton="EQ Eight: 보컬 3.2kHz +2.0dB, 반주 3.0kHz -1.8dB | Glue Compressor: 보컬 병렬 컴프 Wet 30%로 전면 배치",
        fl="Fruity Parametric EQ 2: 반주 버스 2.8kHz -2.2dB, 보컬 3.4kHz +2.2dB | Fruity Limiter: 보컬 컴프 Ratio 4:1, Ahead 2ms",
        free="TDR Nova (무료): 반주 버스에 보컬 External Sidechain 연결 후 2.8kHz -2.5dB 자동 덕킹 + MJUC jr. 보컬 밀도 보강",
    )

    modules["M03_HARSH_HIGH"] = _make_module(
        "M03_HARSH_HIGH",
        "중고역 하쉬니스(Harshness) 피크",
        "Frequency / High-Mid",
        "{harsh_hz}Hz 대역의 날카로운 공진 피크가 과도하게 돌출되어 고음역 밸런스가 경직되었습니다.",
        "볼륨을 키웠을 때 귀가 금방 피로해지고 날카롭게 쏘는 질감 때문에 반복 재생이 어렵습니다.",
        "+4.4%p",
        logic="Channel EQ / Linear Phase EQ: {harsh_hz}Hz Narrow Bell -2.8dB (Q 3.5) | Multipressor: 2.5~5kHz Band Ratio 2.2:1, Fast Attack 4ms",
        cubase="Frequency 2 (Dynamic): {harsh_hz}Hz Dynamic Band Threshold -22dB, Max -3.5dB 컷 | DeEsser: Broadband High-Mid 완화",
        ableton="EQ Eight: {harsh_hz}Hz -2.5dB (Q 3.2) | Multiband Dynamics: High Band Soft Knee로 거친 피크만 2dB 억제",
        fl="Fruity Parametric EQ 2: {harsh_hz}Hz Bell -2.8dB (Narrow Q) | Maximus: High Band 2.5~5kHz 피크 컴프레션 적용",
        free="TDR Nova (무료): {harsh_hz}Hz Dynamic Band Threshold 하향, Attack 5ms / Release 45ms로 쏘는 순간만 -3dB 제어",
    )

    modules["M04_SIBILANCE"] = _make_module(
        "M04_SIBILANCE",
        "고역 치찰음(Sibilance) 과다",
        "Vocal / High",
        "{sib_hz}Hz 부근의 'ㅅ/ㅆ/ㅊ' 자음 에너지가 지나치게 날카롭게 솟아올라 있습니다.",
        "보컬이 거칠고 아마추어 데모처럼 들리며 고역 마스터 리미팅 시 왜곡을 유발합니다.",
        "+3.6%p",
        logic="DeEsser 2: Target Frequency {sib_hz}Hz, Max Reduction -4.5dB, Split Band 모드 권장",
        cubase="DeEsser: Center {sib_hz}Hz, Reduction -4.0dB, Auto Threshold 활성화",
        ableton="Compressor (Sidechain EQ): EQ {sib_hz}Hz Bandpass 필터로 치찰음만 감지해 Ratio 6:1, Attack 1ms 제어",
        fl="Maximus (De-esser Preset): {sib_hz}Hz 대역 High Band Threshold 조절로 -4dB 감쇄",
        free="Techivation T-De-Esser (무료): {sib_hz}Hz Focus, Processing 35~45%, Sharpness Soft로 자연스럽게 제어",
    )

    modules["M05_NARROW_STEREO"] = _make_module(
        "M05_NARROW_STEREO",
        "스테레오 공간감 및 좌우 폭 협소",
        "Stereo / Space",
        "현재 스테레오 폭({stereo_w}%)이 좁아 악기와 코러스가 중앙(Center)에 몰려 있습니다.",
        "상업 음원 특유의 입체적이고 감싸는 사운드 스테이지가 부족해 평면적으로 들립니다.",
        "+4.8%p",
        logic="Direction Mixer: 150Hz 이상 Spread 1.18~1.25 | ChromaVerb: Pre-delay {predelay_ms}ms, Decay 1.3s, Wet 14% | Sample Delay(L/R 12ms 미세 오프셋)",
        cubase="StereoEnhancer: Width 125%, Low-Mono 110Hz ON | REVerence: Pre-delay {predelay_ms}ms, High-Cut 6.5kHz",
        ableton="Utility: Width 122%, Bass Mono 110Hz ON | Hybrid Reverb: Shimmer/Hall Blend 14%, Stereo 120%",
        fl="Fruity Stereo Shaper: Mid/Side 분리 후 Side +2.5dB 부스트 | Fruity Reeverb 2: Stereo Sep +25%, Pre-delay {predelay_ms}ms",
        free="Ozone Imager 2 (무료): Band별 Stereoize 18~25% (120Hz 이하 모노 유지) + Valhalla Supermassive Mix 12%",
    )

    modules["M06_WEAK_TRANSIENT"] = _make_module(
        "M06_WEAK_TRANSIENT",
        "드럼 트랜지언트(어택·펀치감) 약화",
        "Dynamics / Groove",
        "Kick({kick_hz}Hz)과 Snare의 초기 어택(Transient)이 뭉개져 리듬 추진력이 떨어집니다.",
        "비트 타격감이 무뎌 댄스·숏폼 챌린지나 운동/드라이브 플레이리스트에서 힘이 빠집니다.",
        "+5.0%p",
        logic="Enveloper: Drum Bus Attack +22%, Release -10% | Compressor (VCA): Attack 25~30ms로 어택 통과 후 바디만 GR -3dB",
        cubase="Envelope Shaper: Attack +3.0dB, Length -1.5dB | Magneto II: Tape Saturation 12%로 배음 보강",
        ableton="Drum Buss: Crunch 15%, Transients +0.25, Boom {kick_hz}Hz 미세 추가 | Glue Comp Attack 30ms",
        fl="Transient Processor: Attack +28%, Release -12% | Soundgoodizer (A) 15% 이하 미세 적용",
        free="Kilohearts Transient Shaper (무료): Attack +25%, Pump 10% + TDR Kotelnikov Attack 25ms로 펀치 유지",
    )

    modules["M07_OVER_COMPRESSED"] = _make_module(
        "M07_OVER_COMPRESSED",
        "리미터 과압축 및 다이내믹 손실",
        "Mastering / Dynamics",
        "Crest Factor가 {crest_db}dB로 지나치게 낮아 파형이 일자(Brickwall)로 눌려 펌핑과 왜곡이 발생합니다.",
        "음압은 크지만 숨 쉴 틈이 없어 답답하고, 스트리밍 플랫폼의 -14 LUFS 노멀라이제이션 후 오히려 작고 납작하게 들립니다.",
        "+4.2%p",
        logic="Adaptive Limiter: Input Gain -2.5dB 하향하여 Crest Factor 7.5dB 이상 회복, Out Ceiling -1.0dBTP, True Peak Detection ON",
        cubase="Maximizer: Optimize -2.5dB 완화, Recover 속도 빠르게 조정, Output -1.0dBTP",
        ableton="Limiter: Gain -2.5dB 낮추고 Lookahead 3ms로 피크 클리핑 해소, Ceiling -1.0dB",
        fl="Maximus: Master Band Saturation Threshold 상향 및 Post Gain -2.5dB 조정해 다이내믹 복원",
        free="LoudMax (무료): Threshold를 +2.5dB 올려 과압축 해제, Output -1.0dB, ISP(Inter-Sample Peak) ON",
    )

    modules["M08_UNDER_LOUDNESS"] = _make_module(
        "M08_UNDER_LOUDNESS",
        "상업 차트 표준 음압 미달 (가믹스 단계)",
        "Mastering / Loudness",
        "현재 음압({current_lufs} dBFS)이 타겟 장르 기준({target_lufs} dBFS)보다 {gain_needed}dB 낮아 마스터링 체급이 부족합니다.",
        "플레이리스트에서 앞뒤 상업 곡들과 이어 들었을 때 볼륨이 현저히 작고 힘이 없어 보입니다.",
        "+6.5%p",
        logic="2단 마스터 체인: Compressor (Opto/VCA) GR -2.0dB → Adaptive Limiter Gain +{gain_needed}dB (Ceiling -1.0dBTP, 목표 {target_lufs} LUFS)",
        cubase="VintageCompressor (GR -2dB) → Maximizer (Modern Mode, Optimize +{gain_needed}dB, Output -1.0dBTP)",
        ableton="Glue Compressor (Soft Clip ON, GR -2.5dB) → Limiter (Gain +{gain_needed}dB, Ceiling -1.0dB)",
        fl="Fruity Soft Clipper → Maximus Master Band (Pre-Gain +{gain_needed}dB, Ceiling -1.0dB)",
        free="Klanghelm MJUC jr. (GR -2dB) → LoudMax (무료, Threshold 하향으로 +{gain_needed}dB 부스트, Output -1.0dB, ISP ON)",
    )

    modules["M09_GAIN_CEILING"] = _make_module(
        "M09_GAIN_CEILING",
        "출력 Ceiling 게인 저하 (헤드룸 낭비)",
        "Mastering / Gain",
        "다이내믹 압축은 충분하지만 최종 마스터 출력 피크가 낮게 바운스되어 전체 음량이 손해 보고 있습니다.",
        "곡의 완성도는 높지만 단순 출력 마진 때문에 타 곡 대비 펀치감이 약하게 체감됩니다.",
        "+3.8%p",
        logic="Adaptive Limiter / Gain: Output Ceiling -1.0dBTP 고정 후 Input Gain +{gain_needed}dB 상승 (피크 클리핑 주의)",
        cubase="Maximizer: Output -1.0dBTP 설정 후 Optimize 게인을 올려 타겟 {target_lufs} LUFS 매칭",
        ableton="Limiter: Ceiling -1.0dB, Gain +{gain_needed}dB 상승하여 스트리밍 표준 음압 확보",
        fl="Maximus: Master Post Gain 조절해 최종 피크 -1.0dBTP, 음압 {target_lufs} LUFS 정렬",
        free="Youlean Loudness Meter 2 (무료)로 Integrated LUFS 확인 후 LoudMax Ceiling -1.0dB, Threshold 조정",
    )

    modules["M10_FLAT_CHORUS"] = _make_module(
        "M10_FLAT_CHORUS",
        "후렴구(Chorus) 폭발력 및 기승전결 낙차 부족",
        "Arrangement / Dynamics",
        "Verse와 Chorus 간의 에너지 및 음압 상승폭이 작아 클라이맥스의 카타르시스가 약합니다.",
        "곡이 처음부터 끝까지 비슷하게 흘러가 15초 숏폼 하이라이트 구간이 명확히 꽂히지 않습니다.",
        "+5.5%p",
        logic="Automation: Verse 마스터 볼륨 -1.2dB / 스테레오 폭 90% → Pre-Chorus 끝 1박자 뮤트 → Chorus 볼륨 0dB / 폭 120% 개방",
        cubase="Volume & StereoEnhancer 오토메이션: Chorus 진입 시 1.2dB 부스트 + 더블링/패드 트랙 20% 확장",
        ableton="Utility Automation: Verse Gain -1.2dB, Width 92% → Drop/Chorus 진입 시 Gain +0.3dB, Width 120%",
        fl="Fruity Balance & Stereo Shaper 오토메이션으로 벌스→코러스 낙차(+15%p 이상 에너지 점프) 설계",
        free="Blue Cat's Gain (무료) 오토메이션으로 Verse -1.2dB 다운, Chorus 진입 시 심벌 리버스 + 코러스 레이어 오픈",
    )

    modules["M11_WEAK_GROOVE"] = _make_module(
        "M11_WEAK_GROOVE",
        "리듬 바운스 및 템포 그루브 정체",
        "Rhythm / Groove",
        "킥-베이스 사이드체인과 하이햇/퍼커션의 미세 스윙·벨로시티 강약이 부족해 그루브감이 평탄합니다.",
        "몸이 절로 움직이는 리듬 바운스가 약해 숏폼 댄스나 반복 청취 몰입도가 떨어집니다.",
        "+4.6%p",
        logic="Compressor (Sidechain from Kick): Bass 트랙 GR -3.5dB, Attack 3ms, Release {sc_release_ms}ms | Quantize Swing 54~58%",
        cubase="Compressor (Sidechain): Bass/Pad에 Kick 사이드체인 Release {sc_release_ms}ms | Groove Quantize 1/16 스윙 적용",
        ableton="Compressor (Sidechain): Release {sc_release_ms}ms + Groove Pool (MPC 16th Swing 55%) 하이햇/퍼커션 적용",
        fl="Fruity Limiter (Sidechain): Kick→Bass 덕킹 Release {sc_release_ms}ms | Channel Rack Swing 노브 18~25% 부여",
        free="TAL-Filter-2 또는 Duck (사이드체인 볼륨 쉐이퍼)로 1/4박자({sc_release_ms}ms) 펌핑 그루브 생성",
    )

    modules["M12_SUB_EXCESS"] = _make_module(
        "M12_SUB_EXCESS",
        "초저역(Sub-Bass) 과다 점유",
        "Frequency / Sub",
        "20~65Hz 초저역 에너지가 과도하게 높아 마스터 리미터의 헤드룸을 조기에 소진시키고 있습니다.",
        "클럽/대형 우퍼에서는 소리가 퍼지고, 일반 이어폰에서는 전체 음압이 눌려 답답하게 들립니다.",
        "+4.0%p",
        logic="Linear Phase EQ: 30Hz HPF 24dB/oct + 45~65Hz Wide Bell -2.0dB | Side 채널 100Hz 이하 완전 모노화",
        cubase="Frequency 2: 30Hz Cut + M/S 모드에서 Side 100Hz Low-Cut + Mid 55Hz -2.0dB 다이나믹 제어",
        ableton="EQ Eight (M/S): Side 110Hz HPF x4, Mid 50Hz -2.0dB | Utility Bass Mono 100Hz ON",
        fl="Fruity Parametric EQ 2: 30Hz Steep 8 컷 + Maximus Low Band 100% Mono Merge",
        free="TDR Nova (무료): 30Hz HPF 24dB/oct + 55Hz Dynamic -2.2dB 컷으로 헤드룸 즉시 확보",
    )

    modules["M13_AIR_DEFICIENCY"] = _make_module(
        "M13_AIR_DEFICIENCY",
        "고역 공기감(Air) 및 광택감 부족",
        "Frequency / Air",
        "5kHz 이상 초고역 배음 비율이 낮아 현대 상업 마스터 특유의 화사하고 트인 개방감이 부족합니다.",
        "최신 차트 곡들 사이에서 믹스가 다소 어둡고 오래된 녹음(Lo-Fi)처럼 들릴 수 있습니다.",
        "+3.9%p",
        logic="Channel EQ / Pultec Tube EQ: 10~12kHz High Shelf +1.8dB | Exciter: 8kHz 이상 Harmonics 10% 미세 추가",
        cubase="Frequency 2: 11kHz High Shelf +2.0dB (Side 채널 +2.5dB로 공간감 확장) | Magneto Tape Air 보강",
        ableton="EQ Eight (M/S): Side 10kHz High Shelf +2.0dB, Mid 12kHz +1.2dB | Saturator Soft Sine 5%",
        fl="Fruity Parametric EQ 2: Band 7 (11kHz) High Shelf +2.0dB | Maximus High Band 미세 부스트",
        free="Fresh Air (Slate Digital 무료): Mid Air 8%, High Air 12%로 투명하고 비단결 같은 고역 광택감 추가",
    )

    modules["M14_INTRO_HOOK"] = _make_module(
        "M14_INTRO_HOOK",
        "초반 인트로(Intro) 훅 진입 지연 및 이탈 주의",
        "Structure / A&R",
        "곡 초반 15초 구간의 에너지와 시그니처 사운드 밀도가 낮아 숏폼/스트리밍 30초 스킵 위험이 있습니다.",
        "리스너가 후렴까지 기다리지 않고 10초 내에 다음 곡으로 넘길 가능성이 높아집니다.",
        "+4.5%p",
        logic="편곡/에디팅: 인트로 길이를 4~8마디로 압축하고, 1마디부터 시그니처 보컬 찹/신스 리프 또는 1/8박자({dotted_8th_ms}ms) 딜레이 훅 배치",
        cubase="Arranger Track: 인트로 구간 절반 단축 + 첫 마디에 메인 멜로디 모티프 필터 스윕으로 예고 배치",
        ableton="Arrangement View: 0:00~0:10 구간에 보컬 리드 프리뷰(Reverse Reverb + Auto Filter Open) 삽입",
        fl="Playlist: 인트로 패턴 4마디로 슬림화 + 첫 비트에 임팩트 라이저/보컬 찹 배치로 즉시 몰입 유도",
        free="Valhalla Supermassive (무료) 1/8 점음표({dotted_8th_ms}ms) 딜레이를 인트로 시그니처 악기에 걸어 공간적 흡입력 강화",
    )

    modules["M15_CHART_READY_STRENGTH"] = _make_module(
        "M15_CHART_READY_STRENGTH",
        "상업 차트 스펙트럼 & 마스터 완성도 우수",
        "Strength / Release Ready",
        "5-Band 주파수 밸런스, 음압({current_lufs} dBFS), 트랜지언트 및 기승전결 낙차가 타겟 차트 상위권 기준에 부합합니다.",
        "대형 시스템과 모바일 스피커 모두에서 균형 잡힌 사운드를 들려주어 즉시 유통 가능한 체급입니다.",
        "최상위 밸런스 유지",
        logic="최종 점검: Direction Mixer Side 90Hz 이하 모노화 확인 + Adaptive Limiter Out Ceiling -1.0dBTP 최종 바운스",
        cubase="최종 점검: Control Room LUFS 미터링 확인 + Maximizer Output -1.0dBTP 24bit/48kHz WAV 마스터 추출",
        ableton="최종 점검: Utility Bass Mono 95Hz ON + Limiter Ceiling -1.0dBTP(Dither Triangular) 마스터 익스포트",
        fl="최종 점검: Maximus Master Ceiling -1.0dBTP 고정 + 32-point Sinc 리샘플링으로 무손실 WAV 렌더링",
        free="최종 점검: Youlean Loudness Meter 2 (무료)로 True Peak -1.0dBTP 이하 검증 후 음원 유통사 납품",
    )

    # CLAP 6종 결함 키 직접 매핑 (O(1) 조회 호환성 보장)
    clap_aliases = {
        "mud_low": "M01_MUD_LOW",
        "vocal_buried": "M02_VOCAL_BURIED",
        "harsh_high": "M03_HARSH_HIGH",
        "narrow_dry": "M05_NARROW_STEREO",
        "weak_transient": "M06_WEAK_TRANSIENT",
        "over_compressed": "M07_OVER_COMPRESSED",
    }
    for clap_key, target_id in clap_aliases.items():
        copied = dict(modules[target_id])
        copied["clap_key"] = clap_key
        modules[clap_key] = copied

    return modules


def build_ar_playbooks() -> dict:
    return {
        "high_a_low_b": {
            "id": "high_a_low_b",
            "title": "💎 원석 발굴형 (엔진 A 곡 뼈대 높음 · 엔진 B 사운드 보완 필요)",
            "condition": "engine_a - engine_b >= 8",
            "diagnosis": "멜로디, 템포, 리듬 그루브 등 흥행 뼈대(좌뇌)는 상업 차트 수준이지만, 믹싱·마스터링 질감(우뇌)이 데모 단계에 머물러 점수가 깎이고 있습니다.",
            "action_plan": [
                "1) 편곡을 갈아엎기보다 믹싱/마스터링 보강만으로 +6~12%p 즉각 점수 상승이 가능합니다.",
                "2) 먼저 32Hz HPF와 {peak_freq}Hz Low-Mud 컷으로 헤드룸을 확보한 뒤, 타겟 음압({target_lufs} LUFS)까지 리미터로 끌어올리세요.",
                "3) 전문 마스터링 엔지니어 의뢰 또는 AI Sound Doctor의 DAW 프리셋을 그대로 적용한 뒤 재분석을 권장합니다.",
            ],
            "promotion_tip": "마스터 음압과 보컬 선명도만 보강되면 즉시 숏폼 티징 및 플레이리스트 피칭을 진행할 수 있는 잠재력 높은 트랙입니다.",
        },
        "low_a_high_b": {
            "id": "low_a_high_b",
            "title": "🎛️ 사운드 완성 · 훅/편곡 보강형 (엔진 B 높음 · 엔진 A 낮음)",
            "condition": "engine_b - engine_a >= 8",
            "diagnosis": "음질, 공간감, 마스터링 질감(우뇌)은 훌륭하지만, 타겟 장르의 흥행 템포/그루브/기승전결 낙차(좌뇌)가 차트 표준과 거리가 있습니다.",
            "action_plan": [
                "1) 믹싱 퀄리티는 이미 좋으므로, 편곡의 '15초 숏폼 훅'과 'Verse→Chorus 대비'를 강화하는 데 집중하세요.",
                "2) 인트로를 4~8마디로 압축해 첫 15초 안에 가장 중독적인 보컬/신스 리프가 나오도록 에디팅하세요.",
                "3) 타겟 장르 권장 BPM과 그루브에 맞춰 킥-베이스 사이드체인({sc_release_ms}ms) 및 퍼커션 스윙을 보강하면 차트 적합도가 크게 오릅니다.",
            ],
            "promotion_tip": "음향 퀄리티가 탄탄하므로 매니아층 타겟 큐레이션, 무드 플레이리스트, 혹은 리믹스(Speed-up/Club Mix) 버전 병행 발매가 효과적입니다.",
        },
        "both_high": {
            "id": "both_high",
            "title": "🔥 차트인 유력 · 즉시 유통 & 바이럴 집중형 (엔진 A & B 모두 상위권)",
            "condition": "engine_a >= 72 and engine_b >= 72",
            "diagnosis": "곡의 상업적 흥행 뼈대(좌뇌)와 48kHz 마스터 사운드 완성도(우뇌)가 모두 최신 차트 상위권 기준에 도달했습니다.",
            "action_plan": [
                "1) 추가적인 대규모 수정은 오히려 밸런스를 해칠 수 있습니다. -1.0dBTP True Peak 마진만 최종 점검하세요.",
                "2) AI가 추출한 15초 바이럴 훅({viral_label})을 중심으로 릴스/틱톡/쇼츠 선공개 티저를 제작하세요.",
                "3) 가장 근접한 히트곡({ref_title})의 팬덤 및 스포티파이/멜론 에디토리얼 플레이리스트 카테고리를 타겟으로 피칭하세요.",
            ],
            "promotion_tip": "발매 D-7부터 15초 훅 구간을 활용한 챌린지/비하인드 숏폼을 집중 배포해 발매 첫 주 초동 스트리밍을 극대화하세요.",
        },
        "both_low": {
            "id": "both_low",
            "title": "🛠️ 리빌딩 로드맵형 (엔진 A & B 동시 보강 권장)",
            "condition": "engine_a < 60 and engine_b < 60",
            "diagnosis": "현재 데모 스케치 단계로, 믹싱 사운드 밸런스와 곡의 리듬·에너지 구조 모두 상업 차트 기준선까지 끌어올릴 여지가 큽니다.",
            "action_plan": [
                "1) 1단계(사운드): Low-Mud({peak_freq}Hz) 정리 및 보컬 Presence(3.2kHz) 확보 후 마스터 음압을 {target_lufs} LUFS 근처로 맞추세요.",
                "2) 2단계(구조): 벌스와 후렴의 에너지 차이가 +15%p 이상 나도록 후렴 직전 드럼 브레이크와 코러스 레이어링을 추가하세요.",
                "3) 3단계(검증): 수정 후 재업로드하여 좌뇌·우뇌 점수 상승폭(+%p)을 확인하세요.",
            ],
            "promotion_tip": "정식 음원 유통 전, 사운드클라우드/유튜브 비공개 데모 테스트로 훅 반응이 가장 좋은 구간을 먼저 검증하는 것을 추천합니다.",
        },
    }


def build_decision_tree() -> dict:
    return {
        "root": {
            "id": "root",
            "greeting_template": "안녕하세요! KKIRI AI 프로듀서입니다. 종합 {final_score}점(좌뇌 {engine_a} / 우뇌 {engine_b}) 분석 결과를 바탕으로 1:1 맞춤 코칭을 시작할게요.",
            "options": [
                {
                    "id": "q1_weakness",
                    "label": "🎚️ 지금 가장 시급한 음압·밸런스 처방은?",
                    "next_options": ["q1_a_low_mud", "q1_b_vocal_pres", "q1_c_loudness"],
                },
                {
                    "id": "q2_daw_fix",
                    "label": "🎛️ 내 DAW 맞춤 플러그인·노브 세팅 보기",
                    "next_options": ["q2_a_eq_chain", "q2_b_comp_glue", "q2_c_limiter_tp"],
                },
                {
                    "id": "q3_ref_diff",
                    "label": "🎵 가장 근접한 히트곡과 결정적 차이점은?",
                    "next_options": ["q3_a_delta_fix", "q3_b_vocal_tone", "q3_c_viral_hook"],
                },
                {
                    "id": "q4_dual_gap",
                    "label": "🧠 좌뇌(뼈대) vs 우뇌(사운드) 점수 격차 전략",
                    "next_options": ["q4_a_ar_playbook", "q4_b_chorus_drop", "q4_c_release_check"],
                },
            ],
        },
        "nodes": {
            "q1_weakness": {
                "question": "지금 가장 시급한 음압·밸런스 처방은 무엇인가요?",
                "answer_template": "TOP 1 결함인 [{top_defect_title}] 해결 시 약 {expected_gain} 상승이 기대됩니다. {root_cause}",
                "next_options": ["q1_a_low_mud", "q1_b_vocal_pres", "q1_c_loudness"],
            },
            "q1_a_low_mud": {
                "question": "Sub 및 Low-Mud 저역대 뭉침은 어떻게 정리하나요?",
                "module_ref": "M01_MUD_LOW",
                "answer_template": "현재 Sub {sub_pct}% + Low-Mud {low_mud_pct}% 상태입니다. 32Hz 이하 초저역을 하이패스 컷하고 {peak_freq}Hz 부근을 다이나믹 EQ로 -2.8dB 눌러주세요.",
                "next_options": ["q1_b_vocal_pres", "q2_a_eq_chain", "q1_c_loudness"],
            },
            "q1_b_vocal_pres": {
                "question": "보컬과 메인 악기의 Presence 선명도를 살리려면?",
                "module_ref": "M02_VOCAL_BURIED",
                "answer_template": "현재 Presence 대역은 {presence_pct}%입니다. 반주 버스 2.8kHz를 -2dB 포켓 컷하고 보컬 트랙 3.2kHz를 +2dB 부스트하면 스마트폰에서도 가사가 또렷해집니다.",
                "next_options": ["q3_b_vocal_tone", "q2_b_comp_glue", "q1_c_loudness"],
            },
            "q1_c_loudness": {
                "question": "타겟 장르 기준 음압({target_lufs} LUFS)까지 키우는 법은?",
                "module_ref": "M08_UNDER_LOUDNESS",
                "answer_template": "현재 음압은 {current_lufs} dBFS로 기준({target_lufs} dBFS) 대비 {gain_needed}dB 여유가 있습니다. 버스 컴프레서(-2dB GR) 후 리미터 게인을 올려 -1.0dBTP 마진으로 마무리하세요.",
                "next_options": ["q2_c_limiter_tp", "q1_a_low_mud", "q4_c_release_check"],
            },
            "q2_daw_fix": {
                "question": "내 DAW 환경에 맞춘 실전 플러그인·노브 세팅을 알려줘!",
                "answer_template": "선택하신 {daw_name} 기본/추천 플러그인 체인입니다. EQ → Comp → Limiter → Space 순서로 현재 곡 스펙({tempo} BPM, {current_lufs}dB)에 맞춰 세팅하세요.",
                "next_options": ["q2_a_eq_chain", "q2_b_comp_glue", "q2_c_limiter_tp"],
            },
            "q2_a_eq_chain": {
                "question": "DAW별 EQ 컷/부스트 정확한 주파수와 Q값 세팅은?",
                "module_ref": "M01_MUD_LOW",
                "answer_template": "저역 32Hz HPF(24dB/oct) → {peak_freq}Hz -2.5dB(Q 2.0) → 3.2kHz +1.8dB(Q 1.4) 순서로 적용하면 가장 안전하게 밸런스가 잡힙니다.",
                "next_options": ["q2_b_comp_glue", "q2_c_limiter_tp", "q1_b_vocal_pres"],
            },
            "q2_b_comp_glue": {
                "question": "그루브를 살리는 버스 컴프레서 & 사이드체인 Release 수치는?",
                "module_ref": "M11_WEAK_GROOVE",
                "answer_template": "현재 곡 템포({tempo} BPM) 기준 1/16박자 사이드체인 Release는 {sc_release_ms}ms가 최적입니다. 마스터 버스 컴프는 Ratio 3:1, Attack 12~15ms로 펀치를 통과시키세요.",
                "next_options": ["q2_c_limiter_tp", "q4_b_chorus_drop", "q3_c_viral_hook"],
            },
            "q2_c_limiter_tp": {
                "question": "스트리밍 코덱 왜곡을 막는 마스터 리미터 세팅은?",
                "module_ref": "M09_GAIN_CEILING",
                "answer_template": "스포티파이/애플뮤직/유튜브 AAC 변환 시 인터샘플 피크 클리핑을 막으려면 True Peak Detection을 켜고 Output Ceiling을 반드시 -1.0dBTP로 고정하세요.",
                "next_options": ["q1_c_loudness", "q4_c_release_check", "q3_a_delta_fix"],
            },
            "q3_ref_diff": {
                "question": "여러분의 곡과 가장 근접한 히트곡({ref_title})과의 차이점은?",
                "answer_template": "가장 근접한 히트곡 [{ref_title}]의 경우 대비 {ref_delta_str}입니다. 음압과 코러스 스테레오 폭을 기준선에 맞추면 차트 적합도가 즉시 상승합니다.",
                "next_options": ["q3_a_delta_fix", "q3_b_vocal_tone", "q3_c_viral_hook"],
            },
            "q3_a_delta_fix": {
                "question": "레퍼런스 대비 부족한 스펙을 가장 빠르게 메꾸는 순서는?",
                "answer_template": "1) 저역({peak_freq}Hz) 정리로 헤드룸 확보 → 2) 음압 {target_lufs} LUFS 맞추기 → 3) 스테레오 폭 120% 확장 순으로 작업하는 것이 가장 효율적입니다.",
                "next_options": ["q1_a_low_mud", "q1_c_loudness", "q2_daw_fix"],
            },
            "q3_b_vocal_tone": {
                "question": "이 트랙에 가장 잘 어울리는 보컬 톤과 공간감 세팅은?",
                "module_ref": "M05_NARROW_STEREO",
                "answer_template": "추천 보컬 톤은 [{vocal_tone}]입니다. 리버브 Pre-delay를 {predelay_ms}ms(1/32박자)로 설정해 보컬 자음이 리버브에 묻히지 않게 분리하세요.",
                "next_options": ["q1_b_vocal_pres", "q3_c_viral_hook", "q2_a_eq_chain"],
            },
            "q3_c_viral_hook": {
                "question": "15초 바이럴 훅({viral_label}) 임팩트 극대화 팁은?",
                "module_ref": "M14_INTRO_HOOK",
                "answer_template": "숏폼 타율({viral_score}%)을 높이려면 {viral_label} 진입 직전 0.5박자 드럼 뮤트(Silence Drop)를 걸고 코러스 진입 순간 스테레오 폭을 125%로 넓혀주세요.",
                "next_options": ["q4_b_chorus_drop", "q2_b_comp_glue", "q4_c_release_check"],
            },
            "q4_dual_gap": {
                "question": "좌뇌(엔진 A) vs 우뇌(엔진 B) 점수 격차 맞춤 전략은?",
                "answer_template": "현재 좌뇌(차트 스펙) {engine_a}점 vs 우뇌(48kHz 청각 AI) {engine_b}점입니다. 두 엔진의 밸런스에 맞춘 A&R 플레이북을 확인해 보세요.",
                "next_options": ["q4_a_ar_playbook", "q4_b_chorus_drop", "q4_c_release_check"],
            },
            "q4_a_ar_playbook": {
                "question": "내 곡의 점수 유형에 맞는 핵심 A&R 액션 플랜은?",
                "answer_template": "{playbook_title}: {playbook_diagnosis}",
                "next_options": ["q1_weakness", "q3_c_viral_hook", "q4_c_release_check"],
            },
            "q4_b_chorus_drop": {
                "question": "벌스→후렴구 기승전결 낙차(+15%p)를 만드는 편곡/믹싱 팁은?",
                "module_ref": "M10_FLAT_CHORUS",
                "answer_template": "Verse 마스터 게인을 -1.2dB, 스테레오 폭을 92%로 살짝 좁혔다가 Chorus 첫 박자에 0dB / 120%로 열어주면 극적인 카타르시스가 살아납니다.",
                "next_options": ["q3_c_viral_hook", "q2_b_comp_glue", "q1_c_loudness"],
            },
            "q4_c_release_check": {
                "question": "음원 유통사 납품 전 최종 마스터 체크리스트는?",
                "module_ref": "M15_CHART_READY_STRENGTH",
                "answer_template": "1) 24bit/48kHz 무손실 WAV, 2) True Peak -1.0dBTP 이하, 3) Side 90Hz 이하 모노 호환성 확인, 4) 15초 숏폼 하이라이트 타임스탬프({viral_label}) 지정 완료!",
                "next_options": ["q2_c_limiter_tp", "q3_c_viral_hook", "q4_a_ar_playbook"],
            },
        },
    }


def main():
    kb = {
        "version": "1.0.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "description": "KKIRI AI Sound Doctor O(1) Static Knowledge Base (20-year Mastering Engineer & A&R Producer Specs)",
        "genre_benchmarks": build_genre_benchmarks(),
        "defect_modules": build_defect_modules(),
        "ar_playbooks": build_ar_playbooks(),
        "decision_tree": build_decision_tree(),
    }

    out_path = Path(__file__).resolve().parent / "doctor_qa_kb.json"
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(kb, f, ensure_ascii=False, indent=2)

    size_kb = out_path.stat().st_size / 1024.0
    print(f"[OK] Generated {out_path} ({size_kb:.1f} KB)")
    print(f"  - genre_benchmarks: {len(kb['genre_benchmarks'])} genres")
    print(f"  - defect_modules: {len(kb['defect_modules'])} modules")
    print(f"  - ar_playbooks: {len(kb['ar_playbooks'])} playbooks")
    print(f"  - decision_tree: {len(kb['decision_tree']['root']['options'])} root + {len(kb['decision_tree']['nodes'])} nodes")


if __name__ == "__main__":
    main()
