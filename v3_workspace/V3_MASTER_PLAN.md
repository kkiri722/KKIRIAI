# KKIRI AI v3.0 마스터 아키텍처 & 실행 계획서 (`V3_MASTER_PLAN.md`)
> **목표:** 어제 완성한 프로젝트 전체 구조(4탭 스튜디오, 🐚 조개 토큰, 15종 동적 AI Sound Doctor, 5-Band FFT 스펙트럼)를 **100% 보존**하면서, v2.0에서 발견된 Source Bias(출처 편향) 및 데모곡 점수 인플레이션 과적합을 완전히 해결한 **서버 추가 부담 0% · 2단 분리 랭킹 엔진(Two-Stage YetiRank) & X-Ray 시각화**를 구축한다.
> **격리 원칙:** 모든 데이터 수집·특성 추출·모델 학습·검증 작업은 `v3_workspace/` 격리 폴더 내부에서만 수행하며, 검증이 완전히 끝나기 전까지 라이브 `backend/` 및 `frontend/` 파일은 절대 수정하지 않는다.

---

## 1. 핵심 설계 5대 원칙

### ① 서버 부하 0% 원칙 (Zero Extra Server Overhead)
* 무거운 외부 딥러닝 모델(MERT-330M 등)을 추가 로드하지 않는다.
* 현재 `backend/main.py`에 이미 탑재된 **`librosa` (단일 48kHz 디코딩 파이프라인) + `LAION-CLAP (48kHz 핵심 30초)`** 만 그대로 재사용한다.
* 결과적으로 Hugging Face Spaces(CPU) 메모리 점유율과 추론 속도(**첫 곡 5초 → 이후 2.6~3.0초대**)를 100% 동일하게 유지한다.

### ② 3단 피라미드 데이터셋 구축 (~203,975곡)
| 계층 | 데이터 출처 및 구성 | 표본 수 | 가중치 (`sample_weight`) | 역할 |
| :--- | :--- | :---: | :---: | :--- |
| **1층 (Top Hit)** | `ytmusicapi` 기반 KR / US / GLOBAL / JP 최신 차트 히트곡 및 차트 분포 시드 | **~30,000곡** | `2.0` | 최신 상업 차트 트렌드 및 상위권 기준점 형성 |
| **2층 (Mid & Raw)** | 상업 인디/장르 플레이리스트 트랙 및 `FMA Large`, `MTG-Jamendo` 비차트 풀트랙 음원 | **~100,000곡** | `1.5` | 중위권(54~75점) 및 원석/데모(54점 미만) 변별력 확보 |
| **3층 (Base Anchor)** | 기존 `backend/musicdata.csv` (중복 `track_id`, 1분 미만/10분 초과, `speechiness >= 0.66`, 인기도 10 미만 제거본) | **73,975곡** | `0.5` | 10대 핵심 장르의 기본 음악 문법 및 백분위 앵커 유지 |

### ③ 과적합 방지 오디오 증강 (Demo Degradation · Shortcut Learning 차단)
* **v2.0 실패 원인:** 차트 히트곡은 항상 고음압·고음질이고 비차트 곡은 저음압·저음질이다 보니, 단일 모델이 곡의 구조(작곡/편곡)를 보는 대신 **"음압/고역이 좋으면 무조건 차트곡(90점)"**이라는 출처 편향(Source Bias)을 외워버림.
* **v3.0 해결책 (30% Demo Degradation):**
  * 상위권 차트 히트곡(`chart_30k`) 오디오의 **30% (`is_degraded_demo = 1`)** 에 대해 의도적인 음질 열화 증강을 적용한다:
    1. **고음 컷오프:** `6kHz Low-pass Filter` 적용 (`air_pct`, `presence_pct` 감쇄)
    2. **볼륨 감쇄:** `-6.5dB` 게인 축소 및 `crest_factor_db` 확장 (+2.8dB)
    3. **방구석 노이즈 주입:** 미세 룸 노이즈(SNR 38dB 수준) 및 스테레오 폭 축소 (`stereo_width_pct` × 0.65)
  * **이중 타겟 라벨링:** 열화된 샘플은 **"음질 정답(`y_sound`)은 데모 수준(28~48점)으로 낮지만, 곡 구조 정답(`y_structure`)은 원래 히트곡 점수(72~96점)를 그대로 유지"**시켜 모델이 음질과 작곡 구조를 완벽히 분리 학습하게 만든다.

### ④ CatBoost 2단 분리 랭킹 학습 (`YetiRank` Pairwise Ranking)
단일 회귀 모델 대신, 장르(`group_id = track_genre`) 내 상대 서열을 학습하는 **2개의 독립 CatBoost 랭킹 엔진**으로 분리한다.

```text
[입력 오디오] ──► librosa + LAION-CLAP (기존 3초 파이프라인 그대로 사용)
                     │
                     ├──► 🧠 엔진 A: v3_engine_A_structure.cbm (작곡·편곡·구조·트렌드 포텐셜)
                     │      • 입력: CLAP(음질) 및 단순 음압(loudness) 배제!
                     │              순수 librosa 구조 피처 (BPM, danceability, energy, valence,
                     │              drop_jump[벌스→코러스 에너지 낙차], dynamic_range_ratio,
                     │              hook_earworm_index, party_index, emotional_depth, bright_energy 등)
                     │      • 학습: CatBoost YetiRank (group_id = track_genre, target = y_structure)
                     │
                     └──► 🎧 엔진 B: v3_engine_B_sound.cbm (프로덕션·믹싱·마스터링 사운드 완성도)
                            • 입력: LAION-CLAP 32차원 PCA 벡터 (clap_pca_00 ~ 31)
                                    + 5-Band FFT 스펙트럼 비율 (sub_pct, low_mud_pct, mid_body_pct, presence_pct, air_pct)
                                    + crest_factor_db + stereo_width_pct + loudness
                            • 학습: CatBoost YetiRank (group_id = track_genre, target = y_sound)
```

* **2단 결합 및 X-Ray 진단 매트릭스:**
  * **최종 점수 (`final_genre_score`):** 엔진 A(구조 백분위 점수)와 엔진 B(사운드 백분위 점수) 및 월간 트렌드 보너스를 결합하되, **엔진 B(사운드 완성도)가 데모 임계치 미만일 경우 상업 차트 직행 점수에 소프트 캡(Soft Cap) 게이트**를 적용하여 미완성 데모곡의 점수 인플레이션을 원천 차단한다.
  * **X-Ray 4분면 판정:**
    1. **💎 다이아몬드 원석 (고구조 · 저음질):** *"곡의 멜로디·기승전결 구조는 상위권이나, 믹싱·마스터링 보강이 시급합니다."*
    2. **🔥 차트인 마스터피스 (고구조 · 고음질):** *"작곡 구조와 사운드 프로덕션 모두 상업 차트 상위권 경쟁력을 갖췄습니다."*
    3. **🎛️ 사운드 장인형 (저구조 · 고음질):** *"믹싱 해상도와 음압은 훌륭하나, 후렴구 낙차(Hook)와 리듬 변주가 평탄합니다."*
    4. **🛠️ 기초 리빌딩 권장 (저구조 · 저음질):** *"곡의 다이내믹 구조 설계와 기초 음향 밸런스 모두 보강이 필요합니다."*

### ⑤ 프론트엔드 하위 호환성 100% 유지 (Zero Breaking Changes)
* `SingleAnalyzer.jsx`, `TitleSelector.jsx`, `TrendAnalyzer.jsx`, `AlbumCoverStudio.jsx`가 참조하는 모든 기존 JSON 응답 키는 **이름과 타입을 100% 그대로 유지**한다:
  * `dual_scores`: `{ genre_score, global_score, trend_bonus, chart_updated_at }`
  * `dual_brain.left_brain_ml`: `{ score, global_score, weight, role }` (← 엔진 A 구조 점수 매핑)
  * `dual_brain.right_brain_dl`: `{ score, weight, role, comment }` (← 엔진 B 사운드 완성도 점수 매핑)
  * `extracted_features`: 13개 기본 피처 + `spectral_profile` (5-Band FFT + `crest_factor_db` + `stereo_width_pct`)
  * `feedback`: 15종 동적 AI Sound Doctor 리스트
* 추가되는 X-Ray 데이터는 선택적 확장 필드(`v3_xray`)로만 제공하여 기존 UI 컴포넌트가 단 한 줄의 에러도 없이 동작하도록 보장한다.

---

## 2. `v3_workspace/` 단계별 실행 로드맵

1. **`step1_v3_collect_metadata.py`**
   * 3단 피라미드(`anchor_74k` + `chart_30k` + `indie_100k`) 수집 및 노이즈 필터링(`60,000 <= duration_ms <= 600,000`, `speechiness < 0.66`, `popularity >= 10`)
   * `chart_30k`의 30%에 `is_degraded_demo = 1` 플래그 부여 및 오디오 스펙 열화(고역 컷오프·음압 -6.5dB 감쇄) 반영
   * 장르 내 백분위 기반 이중 타겟(`y_structure`, `y_sound`) 산출 후 `v3_workspace/v3_track_list.csv` 저장
2. **`step2_v3_extract_features.py`**
   * 엔진 A용 순수 구조 파생 피처(`drop_jump`, `section_contrast`, `groove_stability` 등) 및 엔진 B용 5-Band 주파수 비율·CLAP 32차원 PCA 벡터 구축 → `v3_workspace/v3_dataset.parquet` 저장
3. **`step3_v3_train_dual_ranking.py`**
   * CatBoost `YetiRank` 기반 엔진 A(`v3_engine_A_structure.cbm`) 및 엔진 B(`v3_engine_B_sound.cbm`) 분리 학습 + 장르별 백분위 캘리브레이션 테이블(`v3_benchmarks.json`) 생성
4. **`step4_v3_verify_all.py`**
   * ① 출처별 분리 검증(Anchor 단독 vs Chart/Indie 단독 vs Degraded Demo 단독)
   * ② 실제 음원(`노래샘플/` 15곡 전체) 블라인드 테스트로 데모곡 인플레이션 차단 및 원석 판별력 검증
