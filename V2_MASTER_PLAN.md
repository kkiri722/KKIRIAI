# KKIRI AI v2.0 — 초경량 통합 스태킹 아키텍처 마스터 플랜 (`V2_MASTER_PLAN.md`)
> **작성 일시:** 2026-11-16
> **핵심 원칙 (Zero-Live-Impact):** 모든 데이터 수집, 피처 추출, 32차원 PCA 압축, CatBoost GPU 스태킹 학습 및 성능 벤치마크는 **`v2_workspace/` 격리 폴더 내부에서만** 수행하며, 성적표 검증 및 사용자 최종 승인 전까지 라이브 `backend/` 및 `frontend/` 파일은 0% 수정 상태를 유지합니다.

---

## 1. 아키텍처 핵심 진화 포인트 (v1.0 ➔ v2.0)

| 구분 | 기존 v1.0 (듀얼 브레인 분리 합산) | 신규 v2.0 (50차원 통합 스태킹 아키텍처) |
| :--- | :--- | :--- |
| **학습 데이터셋** | 스포티파이 정제 DB **73,975곡** 단일 소스 | **정예 20만 곡 하이브리드 DB** (최신 차트 ~3만 + 비차트·인디 ~10만 + 기존 정예 Anchor 73,975곡 가중 결합) |
| **피처 공간** | 좌뇌 물리 스펙 **18개**(기본 13 + 파생 5) + 장르 1개 (총 19개) | **좌뇌 물리 스펙 18개 + 우뇌 CLAP 32차원 소리 질감 벡터 = 총 50개 통합 피처** (+ 장르 범주형) |
| **우뇌(CLAP) 결합 방식** | 추론 시점에만 80:20 단순 선형 가중합 | 512차원 CLAP 오디오 임베딩을 **PCA/SVD 32차원(`pca_32.pkl`)**으로 압축해 CatBoost가 **물리 스펙 × 음향 질감 교차 상호작용**을 직접 학습 |
| **레퍼런스 매칭 DB** | 6개 기초 스펙 유클리드 거리 | 50차원(물리+질감) 벡터 기반 **`float16` 양자화(`ref_vectors_fp16.npz`, ~20MB)** 초고속 코사인/유클리드 매칭 |
| **AI Sound Doctor** | 정적 장르 평균치 대비 고정 템플릿 | **1위 유사 히트곡(`similar_tracks[0]`)과 1:1 델타 비교** + 15종 결함 모듈 중 심각도 TOP 3 동적 선별 & A&R/DAW 이원화 출력 |
| **라이브 추론 속도** | 모델 개별 호출 후 수식 조합 | 사전 빌드된 `.cbm`, `.pkl`, `.npz` 로드만으로 **0.01초 단위 초고속 단일 스태킹 추론** |

---

## 2. 3단계 격리 파이프라인 설계 (`v2_workspace/`)

### STEP 1: 정예 20만 곡 메타데이터 & 가중치 구성 (`v2_workspace/step1_collect_metadata.py`)
1. **데이터 소스 3축 결합:**
   * **최신 차트 히트곡 (~30,000곡, `sample_weight = 2.0`):** `ytmusicapi` 기반 KR / ZZ(Global) / US / JP 차트 및 인기 무드·장르 플레이리스트 트랙 수집 ➔ 순위·조회수·최신성 기반 연속형 타겟($y \in [68, 98]$) 부여.
   * **비차트·인디 음원 (~100,000곡, `sample_weight = 1.5`):** 공개 풀트랙 DB(`FMA Large`, `MTG-Jamendo` 분포 규격) 장르 균형 샘플링 ➔ 실제 시장의 롱테일/원석 분포($y \in [12, 66]$) 반영.
   * **기존 정예 Anchor (73,975곡, `sample_weight = 0.5`):** 검증된 `backend/musicdata.csv`를 버리지 않고 기준점(Anchor)으로 결합.
2. **엄격한 노이즈 필터링:**
   * 1분 미만(`duration_ms < 60,000`) 효과음 및 10분 초과(`duration_ms > 600,000`) 음원 제거
   * 팟캐스트·스피치(`speechiness >= 0.66`) 제거
   * 산출물: `v2_workspace/raw_track_list.csv`

### STEP 2: 백엔드 100% 동일 파이프라인 병렬 추출 (`v2_workspace/step2_extract_features_rtx4060.py`)
1. **도메인 갭(Domain Gap) 0% 보장:**
   * `backend/main.py`의 `extract_full_audio_features` (하이라이트 45초 RMS Peak Window, 13개 기본 피처 + 5대 파생변수 = **18개 물리 스펙**, 5-Band 주파수 에너지 비율, Crest Factor)와 `LAION-CLAP(48kHz)` 512차원 오디오 임베딩 추출 로직을 100% 동일하게 재사용.
2. **RTX 4060 GPU + 멀티코어 CPU 가속 & 체크포인트:**
   * `ffmpeg` 45초 하이라이트 크롭 + CPU 멀티프로세싱 + RTX 4060 GPU(`batch_size=64`, FP16/FP32) 배치 추론
   * 10,000곡 단위 `.parquet` 청크(`v2_workspace/chunks/chunk_*.parquet`) 저장으로 중단 시 이어하기(Resume) 완벽 지원
   * 최종 병합 산출물: `v2_workspace/v2_200k_dataset.parquet`

### STEP 3: 32차원 PCA 압축 · GPU 스태킹 학습 · 벤치마크 보고 (`v2_workspace/step3_train_and_benchmark.py`)
1. **CLAP 512차원 ➔ 32차원 핵심 소리 질감 압축 (`v2_workspace/pca_32.pkl`):**
   * `TruncatedSVD` / `PCA(n_components=32)`로 다중공선성과 과적합을 제거하고 보컬 선명도·공간감·저역 밀도·고역 배음 등 핵심 질감 축 32개(`clap_pca_00` ~ `clap_pca_31`) 추출.
2. **레퍼런스 DB `float16` 초경량 양자화 (`v2_workspace/ref_vectors_fp16.npz`):**
   * 상위 히트 레퍼런스 트랙의 물리+질감 특징 벡터를 `np.float16`으로 압축 저장(~20MB 이하)하여 메모리 점유 최소화.
3. **50개 통합 피처 CatBoost GPU 학습 (`v2_workspace/best_catboost_v2.cbm`):**
   * 좌뇌 물리 스펙 **18개** (`danceability`, `energy`, `loudness`, `speechiness`, `acousticness`, `instrumentalness`, `liveness`, `valence`, `tempo`, `duration_ms`, `key`, `mode`, `explicit` + 5대 파생변수 `party_index`, `emotional_depth`, `bright_energy`, `sound_density`, `vocal_presence`)
   * 우뇌 CLAP PCA **32개** (`clap_pca_00` ~ `clap_pca_31`)
   * 범주형 장르 (`track_genre`) + `sample_weight` 적용 ➔ `CatBoostRegressor(task_type="GPU")` 학습 및 백분위 벤치마크(`v2_workspace/dual_score_benchmarks_v2.json`) 산출.
4. **적용 전 필수 성적표 검증 게이트:**
   * 동일 Hold-out 테스트셋 기준 **기존 v1.0(정밀도 71.3% / 장르 상위 15% 정확도 78.0%) vs 신규 v2.0** 정밀도·정확도·RMSE·$R^2$ 비교표 출력
   * 대표 곡(메가 히트곡 vs 미완성 데모 등) 시뮬레이션 점수 비교 출력 후 **사용자 승인 대기**.

---

## 3. 향후 승인 후 라이브 적용 원칙 (Step 4 예고)
* **외부 API 의존성 0%:** 추론 시 외부 네트워크 호출 없이 로컬에 구워진 `best_catboost_v2.cbm`, `pca_32.pkl`, `ref_vectors_fp16.npz`, `dual_score_benchmarks_v2.json`만으로 0.01초 추론.
* **동적 AI Sound Doctor (15종 모듈 & 1:1 레퍼런스 델타):** 가장 유사한 1위 히트곡(`similar_tracks[0]`)의 실제 스펙과 내 음원을 1:1 대조하고, 15종 음향 결함 모듈 중 심각도 상위 3개를 동적으로 뽑아 **[상단: A&R 대중성·숏폼·차트인 포텐셜(+%p) 브리핑 / 하단: 프로듀서 DAW 실전 수치 처방]** 이원화 구조로 제공.
* **하위 호환성 100% 유지:** `CODEBASE_DEPENDENCY_MAP.md`에 정의된 `/api/predict`의 모든 기존 JSON 응답 키를 그대로 유지하여 1~4번 탭 무결성 보장.
