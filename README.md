# KKIRI AI Sound Producer — AI 사운드 스튜디오 & A&R 앱 (KKIRIAI)

> **73,975곡 차트 빅데이터 ML + 48kHz 오디오 딥러닝 + 방송·스트리밍 표준 음향 계측 + AI 마스터링 + 1:1 청음 코칭 + 한·영 라임 엔진을 한 앱에 모은 모바일 사운드 프로듀싱 & A&R 스튜디오**
>
> - 🌐 웹: **https://kkiri-ai.netlify.app/**
> - 📦 레포: `kkiri722/KKIRIAI` (private, JavaScript)
> - 🤖 Android: TWA `com.kkiriai.app` — v1.5.0 (vc7) Google Play 프로덕션 심사 제출 (2026-12-05, 문서상)
> - 👤 개발: 대윤 (kkiri722, 1인 개발)
> - 📝 작성 기준: 2026-12-11, 최신 커밋 `caacdc4` (2026-12-10 15:51 KST) 기준. 2026-12-11 개발 노트북 4종('개발 노트북' 절), 라임 엔진 검증 리포트(⑤ 라임 체커 절), Dual_Brain 근거·백엔드 테스트 로그(① 1곡 분석 절) 반영해 갱신했다.

---

## 한눈에 보기

**KKIRI AI Sound Producer**는 인디 뮤지션·래퍼·프로듀서가 "내 곡이 차트에서 통할까, 믹싱은 어디가 문제일까"를 숫자로 확인하고, 바로 고쳐서 발매 규격까지 만드는 앱이다.

| 스튜디오 | 한 줄 설명 |
|---|---|
| ① 1곡 분석 | 차트 경쟁력 점수, LUFS·True Peak 미터링, Sound Doctor 진단, Deep Coach DAW 처방, 리포트 PNG |
| ② AI 마스터링 | 톤 3종 × 음압 3단계, 30초 A/B 미리듣기, -1.0 dBTP, MP3/WAV 저장 |
| ③ 타이틀 선정 | 최대 10곡 비교, 4대 전략 랭킹으로 타이틀곡 선정 |
| ④ 앨범 커버 | 15,824곡 커버 DB 기반, Gemini 아트 디렉터 3종 시안, 3000×3000 + 9:16 |
| ⑤ 라임 체커 | 한·영 라임 분석, 최대 16마디, 빈칸 라임 단어 추천 (무료) |
| 마이페이지 Trend Lab | 분석 기록·20곡 성장 트래킹, 트렌드 분석 |

- **타깃:** 인디 뮤지션, 래퍼, 프로듀서, 싱어송라이터, AI 음악 메이커 (Suno·Udio 등)
- **핵심 약속:** 미발매 음원은 분석·마스터링 처리 직후 서버에서 즉시 삭제한다 (Zero-Retention, 코드 확인).
- **현재 상태:** v1.5.0 (vc7) Google Play 프로덕션 심사 중 (2026-12-05 제출, 2026-12-07 ~13:00 KST 재제출 — LAUNCH_CHECKLIST 기준). 심사 기간 동안 이 레포는 동결되고, 신규 개발은 통합 웹서비스 [total_kkiri](../total_kkiri/README.md)에서 진행 중이다.

---

## 발전 과정 타임라인

총 **80개 커밋, 2026-11-18 ~ 2026-12-10, 단독 개발자 kkiri722**. 11월 30개, 12월 50개로, 12월 들어 속도가 붙었다.

- **2026-11-18 23:03** `aba0c25` — **첫 커밋** — KKIRI AI 시작. 백엔드 파일 추가, HF Space 동기화 GitHub Actions 워크플로
- **2026-11-21** `8c65498` `5ae8531` `e9f4bb6` — **v1.1** — 20곡 성장 트래킹·히스토리 아카이브, 네이티브 뒤로가기·스플래시 UX, TWA `com.kkiriai.app` Play App Signing SHA-256 등록
- **2026-11-24~25** `38acc31` 외 8개 — **v1.2** — AI 라임 체커 v3.3, 4탭 스튜디오 레이아웃. 라임 정밀화 연속 커밋 (어절 단위·모음 청사진·coda 대칭·plosive·cross-lingual 등)
- **2026-11-26~28** `fc5e19a` `941f81e` 외 — 커버 장르 셀렉터 간소화, 조개 경제 업데이트 (웰컴 2+1, 앨범 3, 커버 10), Android 파일 피커 수정, EN 현지화, v1.2.0 런칭 모달 정리
- **2026-12-02 11:59** `17e6ddc` — **v1.3** — Pro DSP Engine B v2, Deep Coach DAW 처방, 16마디 라임 체커, 서버 측 조개 보안
- **2026-12-02 23:15** `f55d36f` — **v1.4** — AI 마스터링 스튜디오 출시, Deep Coach UX 개선, 5탭 대개편
- **2026-12-02~03** `cf3bb48` 외 7개 — Play TWA 인앱결제 스캐폴드, 과금 4티어 문구·환불 정책, 마스터링 MP3/WAV 티어, 30초 프리워밍, 4x 리미터 고속화 (main↔dev 머지 4회)
- **2026-12-03** `0052562` — 문서를 `PROJECT_MASTER.md`로 통합, store_assets 정리, `.gitignore` 강화
- **2026-12-04** `234d2f0` `670a3fd` — 마스코트 로딩 WebP, 단일 HIT SCORE 표시, FAQ·스펙 정리, 과금·법적 안전장치 강화
- **2026-12-05 00:03~07:21** `e703341` `f9a0547` `e634c93` — 백엔드 모듈화 (main.py → runtime·sound_doctor·routers), **2-라인 오디오 동시성 보호막**, **4+6 런칭 보너스 + 어뷰징 가드**, **Google Play 과금 릴리스**
- **2026-12-05 13:33~14:08** `c66a2f6` `4a4b711` `b5ea52e` `c14a16f` — 캐시 마스터 미리듣기 500 오류 복구, 웰컴 4+6 조개 지급 수정, KST 날짜 캐스팅 수정, **앨범 커버 스튜디오 업그레이드 (AI 아트 디렉터, 캔버스 타이포, 필름 피니싱)**. 같은 날 **v1.5.0 프로덕션 심사 제출** (문서상)
- **2026-12-06** `91bb017` `28dd4f7` `20906c4` `c074e65` `948436c` — **v1.5** — 새소식 모달 개편, HEAD 헬스체크 지원, 약관 4+6 문구 동기화, `PROJECT_MASTER.md` v1.5.0 정리, 보안 강화 (5회 실패 로그인 잠금, HSTS/XFO, 과금 rate limit)
- **2026-12-07** `44cddb6` `4748f91` 외 — 보수적 장르 셀렉터, 24-bit WAV 출력, 앱 내 계정 삭제, Play Billing UI 플랫폼 분기, JWT 자동 갱신, 미소비 결제 자동 정리. 같은 날 ~13:00 KST **프로덕션 재제출** (LAUNCH_CHECKLIST 기준)
- **2026-12-08** `41cc09c` — 개인사업자·세무 신고 매뉴얼을 `PROJECT_MASTER.md`에 추가
- **2026-12-09** `2ce9096`~`201870b` — 마스코트 로딩 WebP 교체, **AI 커버 15조개·6분 제한**, 믹스 수정 체크리스트, MS Store/Edge에서 Play 과금 UI 숨김
- **2026-12-10 15:51** `caacdc4` — **최신 커밋** — 싱글 마스터 커버 생성, 클라이언트 에디션, AI XMP 메타데이터, 문구 수정

### 개발 노트북 — 모델의 출발점 (2026-11-11 ~ 11-18)

커밋이 시작되기 전, 대윤이 Colab에서 직접 돌린 모델 개발 노트북 4종. Drive 히트송판별기/자료들에 보관돼 있다. README의 성능 수치 중 아래 것들은 이 노트북들의 **실행 결과**로 확인된 값이다.

- **음악분석ver2.ipynb** (2026-11-11) — `musicdata.csv`(114,000곡) + `120mmusicdata.csv` 병합, 컬럼명 통일, 중복 제거·정밀 전처리. 실행 결과: 중복·결측 제거 후 89,741곡 → 최종 정예 **73,975곡**.
- **음악분석머신러닝_고대윤.ipynb** (2026-11-12) — Kaggle Spotify Tracks Dataset으로 시작. 4등급 분류(45점 미만/45~59/60~79/80점 이상), 14개 피처, 로지스틱 회귀·랜덤포레스트·XGBoost 비교 후 3등급(40점 이하/41~64/65점 이상)으로 재설계, LightGBM·XGBoost·로지스틱 회귀 비교. **XGBoost 우승 (F1 0.552, 정확도 63.46%)**. 클래스 불균형(0등급 68%, 메가히트 0.7%) 때문에 정확도가 아닌 F1으로 평가한 과정이 그대로 남아 있다. 최종 모델을 `best_hit_model.pkl`·`music_scaler.pkl`·`model_columns.pkl`로 저장.
- **히트곡ver3.ipynb** (2026-11-13) — 분류에서 회귀로 전환. **CatBoostRegressor + Optuna 튜닝** (최적 파라미터 `learning_rate 0.1074, depth 8, l2_leaf_reg 9.87`, Best RMSE 10.757, 테스트 R² 0.5897·RMSE 10.75). 실행 결과 비교표: 기존 Classifier v2.0(정확도 75.00%, 정밀도 57.0%, 재현율 48.0%) vs 신규 Regressor(글로벌 3등급 기준 정확도 72.47%, **히트곡 정밀도 71.3%**, 재현율 26.1%; 장르별 상위 15% 기준 정확도 **77.99%**). `dual_score_benchmarks.json` 생성(장르별·글로벌 백분위 테이블).
- **KKIRI_Dual_Brain_ML_DL_Pipeline.ipynb** (2026-11-18) — Dual-Brain 아키텍처 전체를 정리한 기술 문서 겸 재현 코드. 엔진 A(CatBoost, 19개 피처, 5대 파생변수) + 엔진 B(LAION-CLAP + 5-Band 물리 스펙트럼) + 최종 결합 + 스마트 원석 게이트(엔진 A ≥75·엔진 B <70이면 종합 65.0~74.5점 '다이아몬드 원석') + 31곡/62건 블라인드 검증 결과까지 수록.

### 출시 전 검증 (문서 기준)

- **비공개 테스트 (v1.4 기준, `PRODUCTION_ACCESS_ANSWERS.md`):** 14일간 테스터 12명 이상 (작곡가, 힙합/팝 인디 아티스트, 믹싱 엔지니어, 일반 리스너, 지인 및 음악 작업 커뮤니티 모집), 실기기 Android 설치, 미발매 데모·가사 업로드 테스트. 14일간 크래시·ANR 0건, Zero-Retention 및 assetlinks.json 검증 완료. `.aab` 3차례 업데이트 (vc3→vc4→vc5).
- **인앱결제 검증 (LAUNCH_CHECKLIST 기준):** SKU 4종 등록·활성화 및 실기기 내부 테스트 통과. 결제 → 서버 영수증 검증 → 조개 즉시 적립 → 소비 → 미지급 결제 자동 복구까지 검증 완료.
- **출시 체크리스트 (2026-12-09 기준):** 백엔드 HEAD / 보안 하드닝 / 보수적 장르 마스터링(24-bit WAV) / 믹스 체크리스트 & 6분 제한 검증 완료. Supabase 결제·보너스 스키마 최종 재실행 검증 (2026-12-06).

---

## 아키텍처

```
┌──────────────────────────────────────────────────────────────────┐
│  KKIRI AI (https://kkiri-ai.netlify.app)                         │
│  React 19 + Vite — PWA, Android TWA (com.kkiriai.app)           │
├──────────────────────┬───────────────────────────────────────────┤
│  프론트엔드           │  백엔드 (Hugging Face Spaces)             │
│  Netlify             │  FastAPI + Uvicorn (포트 7860)            │
│  5개 스튜디오 컴포넌트 │  CatBoost + LAION-CLAP + librosa DSP     │
│  wavesurfer.js 파형   │  Gemini (Deep Coach·커버) · Play 과금 검증  │
├──────────────────────┴───────────────────────────────────────────┤
│  Supabase — Auth, user_wallets, shell_purchases,                 │
│  shell_usage_logs, launch_bonus_claims, analysis_history         │
└──────────────────────────────────────────────────────────────────┘
```

- **배포:** 프론트 Netlify (`netlify.toml`: `npm --prefix frontend run build`, `frontend/dist` 게시, SPA fallback). 백엔드 Hugging Face Spaces `KKIRI722/kkiri722-hit-backend` (`https://kkiri722-kkiri722-hit-backend.hf.space`, 2 vCPU/16GB RAM — 문서상). `.github/workflows/sync-hf.yml`이 `main` 브랜치 `backend/**` 변경 시 자동 동기화한다.
- **모니터링:** UptimeRobot 5분 주기 감시 (문서상). 헬스체크 `GET/HEAD /`는 코드 확인됨 (`backend/main.py`).
- **CORS 허용 Origin:** `https://kkiri-ai.netlify.app`, localhost:5173/5174 (코드 확인).

### 기술 스택 (파일에서 확인된 것만)

| 영역 | 스택 |
|---|---|
| 프론트 | React 19.3.1 + React DOM, Vite 8.3.6, @vitejs/plugin-react 6.1.2, ESLint 10.14.0 |
| 프론트 라이브러리 | @supabase/supabase-js ^2.119.0, wavesurfer.js ^8.0.5, html2canvas, jspdf, qrcode |
| PWA/TWA | manifest.json (standalone, portrait, #09090b), sw.js (네트워크 우선, 실패 시 캐시 폴백), `.well-known/assetlinks.json` (`com.kkiriai.app` SHA-256 지문 4개), Google GSI |
| 백엔드 | Python 3.10-slim (Docker, ffmpeg 포함, EXPOSE 7860), FastAPI + Uvicorn |
| 백엔드 의존성 | librosa, soundfile, numpy, scipy, pandas, scikit-learn, catboost, torch, transformers, ytmusicapi, Pillow, cmudict, google-auth, joblib (버전 미지정, unpinned) |
| ML/오디오 | CatBoostRegressor (`best_catboost_regressor.cbm`, 4.76MB), LAION-CLAP `laion/clap-htsat-unfused` (transformers ClapModel/ClapProcessor), librosa 48kHz |
| 외부 AI API | Gemini (Deep Coach·커버), Google Play androidpublisher v3 (과금 검증) |
| Auth/DB | Supabase (Auth, Postgres RPC/RLS) |
| 정적 데이터 | `musicdata.csv` (20.1MB, 73,975곡 — 파일 존재·코드 로드 확인, 행 수는 미대조), `cover_trends.csv` (15,824곡), `doctor_qa_kb.json` (45KB), `rhyme_models/` 4종 (약 2.5MB) |
| 연구용 폴더 | `v2_workspace/` (v2 CatBoost, 200k 데이터셋 parquet 47MB), `v3_workspace/` (V3 엔진 A/B, 데이터셋 parquet 46MB) — 프로덕션 `main.py`는 v1.0 CatBoost를 로드하며, v2/v3 엔진이 라이브에 쓰이는 흔적은 확인되지 않음 |

### 디렉토리 구조 (2단계)

```
KKIRIAI/
├── PROJECT_MASTER.md (21KB) — 단일 공식 기준 문서, 기준일 2026-12-06, v1.5.0 vc7
├── .github/workflows/sync-hf.yml
├── netlify.toml / docker-compose.yml (백엔드 8000, 프론트 5173:80)
├── supabase_billing_schema.sql / supabase_security_rls_and_rpc.sql
├── frontend/
│   ├── package.json / vite.config.js (sourcemap: false) / eslint.config.js
│   ├── public/ — manifest.json, sw.js, _headers, .well-known/assetlinks.json,
│   │   icon-192/512/maskable-512, kkiri-loading.webp, privacy/terms/delete-account.html
│   └── src/ — App.jsx (95KB), App.css, main.jsx, supabaseClient.js,
│       changelogConfig.js, components/ (10개), utils/ (6개)
│       components: SingleAnalyzer.jsx (155KB), AlbumCoverStudio.jsx (92KB),
│         TitleSelector.jsx (70KB), RhymeChecker.jsx (64KB), MasteringStudio.jsx (49KB),
│         TrendAnalyzer.jsx (40KB), AuthModal, ShellShopModal, ShellConfirmModal, WhatsNewModal
│       utils: historyGrowth.js, localizeCoachingEn.js, playBilling.js,
│         audioValidation.js, predictCache.js, i18n.js
├── backend/
│   ├── main.py (64KB), runtime.py, sound_doctor.py, deep_coach.py, pro_dsp.py,
│   │   mastering_engine.py, rhyme_engine.py (3,126행), billing.py,
│   │   build_cover_trends.py, build_doctor_kb.py, update_monthly_chart_db.py
│   ├── routers/ — auth.py, billing.py, cover.py (43KB), studio.py
│   ├── rhyme_models/ — phoneme_embeddings_32d.json, rapper_style_profiles.json,
│   │   rhyme_lexicon_anonymized.json, rhyme_tightness_catboost.cbm
│   ├── requirements.txt / Dockerfile
│   ├── best_catboost_regressor.cbm, model_columns.pkl, musicdata.csv,
│   │   cover_trends.csv, dual_score_benchmarks.json, monthly_chart_benchmark.json,
│   │   doctor_qa_kb.json
│   └── test_*.py — test_audio_limits, test_billing, test_cover, test_mastering, test_security
├── store_assets/ — icon-512.png, feature-graphic-1024x500.png,
│   └── store_listing_copy.md (v1.4 기준), screenshots/ (6장)
├── v2_workspace/ / v3_workspace/ — 연구용 모델·데이터셋 (프로덕션 미적용으로 보임)
```

---

## 기능별 구현 방식

### ① 1곡 분석 — `frontend/src/components/SingleAnalyzer.jsx`, `backend/main.py` (`POST /api/predict`)

- **듀얼 스코어 (코드 확인):** 엔진 A(구조) 55% + 엔진 B(사운드) 45% (`scoring_weights.single`, `main.py`). 엔진 B 내부 = 스튜디오 물리 계측 78% + CLAP 22% − 위생 결함 감점. **가중치 변경 이력:** 처음에는 75:25(ML 히트 확률 : DL 분석)였다가 개발 과정에서 55:45로 바꿨다 — 좌뇌(히트 확률)보다 우뇌(사운드 분석) 쪽으로 방향을 잡은 것 (대윤 확인, 2026-12-11). 75:25 설계는 `KKIRI_Dual_Brain_ML_DL_Pipeline.ipynb`(2026-11-18)에 문서화돼 있다. 응답 키: `dual_scores`, `dual_brain`, `extracted_features`, `studio_metering`, `timeline`, `viral_hook`, `similar_tracks`, `vocal_match`, `feedback`, `ai_sound_doctor`, `highlight_offset`, `master_preview_id`.
- **미터링 (`backend/pro_dsp.py`):** ITU-R BS.1770-4 / EBU R128 Integrated LUFS, LRA(P95–P10), 4x polyphase oversampled True Peak (dBTP), M/S 위상, sub-120Hz 모노 호환, 보컬 포켓(1.2–4.2kHz Mid vs Side, 저중역 먹먹함). 45초 하이라이트 구간 자동 탐색, 15초 바이럴 훅 추출.
- **오디오 DNA:** Librosa 45초 하이라이트 @22,050Hz — tempo, loudness, energy, danceability, acousticness, speechiness, instrumentalness, key/mode, valence, liveness. 5밴드 스펙트럼 (Sub 20–68Hz / Low·Mud 68–280Hz / Mid Body 280–1200Hz / Presence 1200–4800Hz / Air 4800–11000Hz), Crest Factor, Mid/Side 스테레오 폭 (계산식 정리 PDF v4.2 기준).
- **Sound Doctor (`backend/sound_doctor.py`):** 코드상 모듈 M01~M18 총 **18개** (예: M01_MUD_LOW, M02_VOCAL_BURIED, M08_UNDER_LOUDNESS, M16_TRUE_PEAK_CLIP, M17_LOW_MONO_PHASE, M18_INSTRUMENTAL_POCKET) + `doctor_qa_kb.json` 지식뱅크. ⚠️ PROJECT_MASTER.md의 "21모듈"과는 불일치하므로 README에는 코드 확인값 18개를 쓴다.
- **Deep Coach (`backend/deep_coach.py`, `POST /api/deep-coach`):** 36초 하이라이트를 24kHz 스테레오 96kbps MP3로 슬라이스해 Gemini 오디오 API에 전송한다. 모델 기본값 `gemini-3.5-flash`, 폴백 `gemini-3.8-flash` (환경변수 `GEMINI_AUDIO_MODEL`로 변경 가능). 6종 DAW 처방 (범용 DSP·Logic Pro·Ableton Live·FL Studio·Cubase·무료 플러그인). 비용 🐚3.
- **리포트 PNG:** `html2canvas` + `jspdf` + `qrcode` (QR은 `https://kkiri-ai.netlify.app`을 가리킴). 20곡 성장 트래킹 (`MAX_HISTORY_ITEMS = 20`, `historyGrowth.js`).
- **제한:** 프론트 `audioValidation.js` — 최대 25MB, 최대 360초(6분), MP3/WAV/M4A/FLAC. 백엔드 `runtime.py` 기본값은 50MB·360초로, 프론트/백엔드 용량 기본값이 다르다 (25MB vs 50MB).
- **성능 수치 (개발 노트북 실행 결과로 확인):** 데이터 정제 114,000곡 → 73,975곡(음악분석ver2.ipynb 실행 결과), 히트 정밀도 **71.3%**, 장르별 상위 15% 정확도 **77.99%**(히트곡ver3.ipynb 실행 결과 비교표), 테스트 R² 0.5897·RMSE 10.75·Optuna 최적 파라미터(동일 노트북). **R² 0.6868·Spearman ρ 0.8289·Precision 85.7%는 v1.0 Anchor(73,975곡) 모델의 스케일**로, 통합 전 문서(커밋 `3c103e2~1`의 `PROJECT_CONTEXT.md`·`PROJECT_EVOLUTION_MASTER.md`)에 기록돼 있다 — 히트곡ver3 노트북의 테스트 R² 0.5897은 노트북 자체 테스트 실행값이라 다른 측정이라 충돌이 아니다. **v3.0 2단 엔진 블라인드 평가(`v3_evaluation_report.json`):** 엔진 A 전체 블라인드 셋(30,597건) R² 0.7892·Spearman 0.8828·정밀도 94.8%·Top15 97.5%, Anchor 단독(11,097건) R² 0.9803, 130k 신규 추출 단독 R² 0.6506, 엔진 B R² 0.8487·Spearman 0.9247. 단, 130k 합성 데이터는 폐기하고 순수 Anchor v1.0 스케일을 보존하는 정공법으로 선회했다(`PROJECT_EVOLUTION_MASTER.md`).
- **블라인드 검증 (노트북 문서 기록):** 31곡 원본 vs 훼손본(6kHz LPF + -6.5dB + 노이즈) = 62건. 엔진 A는 훼손본에서도 -1.3점 이내로 방어, 엔진 B만 -24.9점 정직하게 감점 (Dual_Brain 노트북 7번 셀, `PROJECT_EVOLUTION_MASTER.md` 기록 인용).

### ② AI 마스터링 — `frontend/src/components/MasteringStudio.jsx`, `backend/routers/studio.py`, `backend/mastering_engine.py`

- 톤 3종(밸런스·펀치·선명) × 음압 3단계(부드럽게·표준·강하게), 30초 하이라이트 A/B 프리뷰, `-1.0 dBTP` 리미팅.
- 풀버전 MP3 320kbps (🐚3) / WAV 24-bit·48kHz (🐚5, `subtype="PCM_24"`). 30초 구간 고속 탐색 디코딩·단일 패스 4x 리미터는 코드 주석·함수명으로 확인. "12곡/15분 클립 캐시"는 PROJECT_MASTER.md 주장으로 코드에서 확인되지 않았다.
- 엔드포인트: `POST /api/master-preview`, `POST /api/master-full`.

### ③ 타이틀 선정 — `frontend/src/components/TitleSelector.jsx`

- 한 번에 최대 10곡 비교·선정 (`merged.slice(0, 10)`). 4대 전략 (문서상: 종합·숏폼 바이럴·글로벌·사운드 완성도 — 전략명의 코드상 열거는 미대조). 듀얼 가중치는 타이틀용 75/25 (`scoring_weights.title_selector`). 비용 🐚5.
- 과금 검증: `POST /api/verify-title-shells` → 분석 → `POST /api/consume-title-shells` (`routers/billing.py`).

### ④ 앨범 커버 — `frontend/src/components/AlbumCoverStudio.jsx`, `backend/routers/cover.py`

- `cover_trends.csv` 15,824곡 기반 TF-IDF Lift 장르 시그니처 컬러 (코드 기본값 `{"total_rows": 15824, "kr_rows": 890, "countries": 21}` 확인).
- Gemini 아트 디렉터 모델 후보 `gemini-2.5-flash` → `gemini-2.5-flash-lite` → `gemini-2.0-flash` (환경변수 `GEMINI_ART_DIRECTOR_MODEL` 우선), 이미지 생성 모델 기본값 `gemini-2.5-flash-image` (`GEMINI_IMAGE_MODEL`), `aspectRatio: "1:1"`, 400 재시도 폴백.
- 내보내기: 3000×3000 PNG (`album_cover_<id>_3000x3000.png`) 및 1080×1920 (9:16) PNG, AI XMP 메타데이터 임베드 (최신 커밋 `caacdc4` 관련). 비용 🐚15 (`runtime.py`). 4단계 제작·256×256 필름 그레인·Parental Advisory는 문서상 주장이다.

### ⑤ 라임 체커 — `frontend/src/components/RhymeChecker.jsx` (`MAX_BARS = 16`), `backend/rhyme_engine.py` (3,126행)

- 한·영 G2P + 32차원 음운 임베딩 + CatBoost 타이트함 모델 (`CatBoostRegressor`가 `rhyme_tightness_catboost.cbm` 로드). `?` 빈칸 라임 단어 추천, 어절 단위 매칭, 인라인 편집·복사. 무료 (조개 비용 없음 — changelog 기준).
- 모델 파일 (`backend/rhyme_models/`, 약 2.5MB): `phoneme_embeddings_32d.json`, `rapper_style_profiles.json`, `rhyme_lexicon_anonymized.json`, `rhyme_tightness_catboost.cbm`.
- **성능 수치 (검증 리포트 기준 — 2026-11-24, 로컬 `rhyme_workspace`의 학습 스크립트 + JSON 검증 리포트):** 7,127곡·82,737 벌스(학습 70,335건 + Holdout 12,402건), CatBoost GPU 학습, 피처 16개(길이 누수 피처 제거). Holdout **R² 0.9958, Spearman 0.9889, RMSE 1.7547, MAE 1.2255**. 과적합 감사: Train R² 0.9957 vs Holdout 0.9958 (gap 0.0001), 5-Fold 아티스트 분리 CV 평균 **R² 0.9950 (±0.0005)**, ROC-AUC 0.9995. KR→US Zero-Shot: **R² 0.9959**, Spearman 0.9897, ROC-AUC 0.9998, F1 0.9633. 3등급 분류 정확도 0.9808·Macro F1 0.9774, 가짜 라임·산문·자기반복 네거티브 차단율 ~100%. **인간 블라인드 순위 상관:** 45벌스 수정 후 Spearman **0.8397**(수정 전 0.7143), 미학습 30벌스 **0.8407** — README에 쓰던 'R²=0.9958/0.9950/0.9959, Spearman 0.8407'은 각각 Holdout·CV 평균·Zero-Shot·인간 블라인드 값이다. 피처 중요도 1위 `end_stem_rhyme_density` 30.19%.

### 마이페이지 Trend Lab — `App.jsx`, `components/TrendAnalyzer.jsx`

- 분석 기록·20곡 성장 트래킹, 트렌드 분석 (`GET {AI_BASE}/api/chart-trends`, 실패 시 내장 DB로 폴백).

---

## 조개 경제 — v1.5 (출시 당시, 코드 확인)

출처: `backend/runtime.py` (비용 상수), `supabase_billing_schema.sql`, `backend/billing.py`, `changelogConfig.js`·`App.jsx` FAQ·`PROJECT_MASTER.md` (일치 확인).

| 항목 | 내용 |
|---|---|
| 웰컴 보너스 | 신규 가입 +4개, 첫 1곡 분석 완료 +6개 = **총 10개** (기기 영구 1회·IP 24시간 2회 중복 수령 방지) |
| 매일 리워드 | 매일 첫 1곡 분석 완료 시 +1개 |
| Deep Coach | 🐚3 |
| AI 마스터링 | 30초 A/B 미리듣기 무료, 풀버전 MP3 🐚3 / WAV 🐚5 |
| 타이틀 선정 | 🐚5 |
| 앨범 커버 | 🐚15 (v1.4 문서의 🐚10에서 v1.5에 15로 변경됨 — 커밋 `201870b` 관련) |
| 라임 체커 | 무료 |
| 1곡 분석 기본 | 무료 |
| 인앱결제 SKU | `kkiri_shells_10/30/100/300` = 조개 10/30/100/300개. 폴백 가격 ₩3,300 / ₩8,800 / ₩24,900 / ₩50,000 (USD $2.49/$6.99/$18.99/$36.99) — 코드상 폴백 가격이라 실제 Play Console 등록 가격과 다를 수 있음 |

- **결제 검증:** Google Play androidpublisher v3 (`https://androidpublisher.googleapis.com/androidpublisher/v3`), 패키지명 기본값 `com.kkiriai.app`. 프론트 `playBilling.js`: Digital Goods API + PaymentRequest, 미소비 결제 복구·소비(consume/acknowledge). 엔드포인트: `/api/billing/catalog`, `/api/billing/google-play/verify`, `/api/billing/history`, `/api/billing/google-play/sync-voided`, `/api/analysis-reward`.
- **사용 원장:** `shell_usage_logs` — 기능명·차감 개수·차감 후 잔액·상세 옵션(JSON)을 불변 원장으로 기록 ("내 조개 어디 갔냐" CS 대응용). `shell_purchases` 결제 원장 (약관 동의 버전·시각, 탈퇴 후에도 5년 보존), `user_wallets.billing_blocked` (악의적 환불 계정 자동 이용 제한), `launch_bonus_claims`.
- **동시성 보호막:** 빠른 라인(1곡 분석·30초 미리듣기) 동시 3건·대기 35초 / 무거운 라인(전곡 마스터링) 동시 2건·대기 45초, 초과 시 HTTP 503 (`runtime.py`).
- **환불 기준 (LAUNCH_CHECKLIST 기준):** 전액 미사용 + 7일 이내 Play Console 환불, 1개라도 사용 시 청약철회 제한 (terms.html 제7조).

> **이후 방향:** Play 심사 이후 통합 서비스 [total_kkiri](../total_kkiri/README.md)에서는 인앱결제를 걷어내고 출석·미션 기반 무료 크레딧으로 전환했다 (조개 상한 20개, 30일 FIFO 만료, 데일리 패스 KST 자정 만료, `BILLING_ENABLED=false`). 이 전환은 2026-12-10 포트폴리오 로드맵에 정리돼 있다. 이 레포의 v1.5 조개 모델은 출시 당시 상태 그대로 기록한다.

---

## 보안 / Zero-Retention

- **Zero-Retention (코드 확인):** `backend/main.py` (`finally: os.remove(temp_path)`), `routers/studio.py` 3곳의 `finally` 정리, `deep_coach.py`·`mastering_engine.py`의 임시파일 정리 ("Zero-Retention temp" 주석). FAQ 문구도 일치: "분석 및 마스터링 처리 직후 서버에서 즉시 영구 삭제". 외부 학습·보관 없음.
- **보안 강화 (커밋 `948436c` 메시지 기준, 로그인 잠금은 테스트 실행으로 확인):** 5회 실패 로그인 잠금(2026-12-11 테스트 `test_login_lockout_after_5_consecutive_failures_for_10_minutes` 통과), HSTS/XFO 헤더, 과금 rate limit, 레거시 RPC 제거.
- **서버 측 조개 보안:** 커밋 `17e6ddc`에서 서버 측 조개 검증 도입. 클라이언트 단독 차감 불가.
- **법적 문서:** `terms.html` (웰컴 4+6 문구 동기화 `20906c4`), `privacy.html`, `delete-account.html`. 운영자 고대윤, 문의 메일 `436dus@gmail.com` (LAUNCH_CHECKLIST 기준).
- **Play Billing 분기:** TWA(Digital Goods API) 안에서만 과금 UI 활성화, 웹·MS Store·Edge에서는 무료 지갑 안내로 분기 (커밋 `f449ab4`, `201870b`).

---

## 링크

- 웹: https://kkiri-ai.netlify.app/
- 백엔드: https://kkiri722-kkiri722-hit-backend.hf.space
- 통합 웹서비스: https://www.kkiriplug.com/ · [total_kkiri README](../total_kkiri/README.md)
- 레포: https://github.com/kkiri722/KKIRIAI (private)
- 스토어 문구: `store_assets/store_listing_copy.md` (v1.4 기준)

---

## 로컬 실행 방법

`docker-compose.yml`과 `netlify.toml` 기준. 백엔드 `.env`는 레포에 포함돼 있지 않으므로 (`.gitignore`), Gemini 키·Supabase 키 등을 별도로 준비해야 한다.

```bash
git clone https://github.com/kkiri722/KKIRIAI.git
cd KKIRIAI

# Docker로 한 번에 (백엔드 8000, 프론트 5173:80)
docker-compose up

# 또는 프론트만 (백엔드는 HF Space 기본값 사용)
cd frontend
npm install
npm run build   # Netlify는 npm --prefix frontend run build 후 frontend/dist 게시
```

---

## 로드맵 / 다음 단계

- **v1.5 심사 결과 대기 (2026-12-12 14:37 KST = 제출 7일 지점):** 심사 통과 시 스토어 자산 유지 + 무료·출석제 운영, 리젝 시 인앱결제 완전 제거 및 웹 중심 전환 (로드맵 기준). 심사 중에는 이 레포를 동결한다.
- **통합 서비스로 이관:** 신규 개발은 [total_kkiri](../total_kkiri/README.md)에서 진행. 6번째 스튜디오(유통 준비), 홈 대시보드, 커뮤니티, 출석제 조개가 그곳에 있다.
- **v2.0 검토 (kkiri_ai.md, 2026-12-11 — 계획 문서, 완료된 사실 아님):** WebAudio 스트리밍 음압 페널티·재생환경 시뮬레이터, 15초 9:16 쇼츠 비디오 추출기, 조개 경제 개편안 (무료 지급 축소·보유 상한 6개·WAV 6개·커버 12개·₩3,900 스타터팩 등 — 제안 단계).
- **v2/v3 연구:** `v2_workspace/`·`v3_workspace/`의 스태킹 모델 실험은 연구용 격리 폴더로, 프로덕션 적용 여부는 미확인이다. 단, v3 블라인드 평가(`v3_evaluation_report.json`) 결과 130k 합성 데이터는 폐기하고 순수 Anchor v1.0 스케일 보존으로 선회한 결정은 문서에 남아 있다.

---

## 미확인 사항

- Play Console 제출 상세 (2026-12-05 14:37 제출·번들 7·178개국·"검토 중")는 레포 내 근거가 없고 PROJECT_MASTER.md·LAUNCH_CHECKLIST 서술만 있다. 출시 국가 수는 문서 간에도 충돌한다 (177개국 vs 178개국 — Play Console 화면 기준 178개국으로 기록함).
- 성능 수치 중 라임 관련은 2026-12-11 대윤이 제공한 `rhyme_workspace` 검증 리포트(2026-11-24)로, Dual_Brain R² 0.6868·Spearman 0.8289는 통합 전 커밋 문서(`3c103e2~1`)와 v3 블라인드 평가 리포트로 확인 처리했다 (위 ① 1곡 분석 절 참조). R² 0.6868은 v1.0 Anchor 모델 스케일, 0.5897은 히트곡ver3 노트북 자체 테스트값으로 서로 다른 측정이다.
- "Sound Doctor 21모듈"은 코드와 불일치한다 (코드는 M01~M18, 18개 모듈).
- "12곡/15분 마스터링 클립 캐시" 수치는 문서상 주장으로 코드 미대조다. "5회 실패·10분 로그인 잠금"은 2026-12-11 테스트 실행(`test_login_lockout_after_5_consecutive_failures_for_10_minutes` 통과)으로 확인 처리했다.
- 조개 보유 한도 20개·30일 만료는 이 레포에서 근거가 없다 (total_kkiri 쪽 정책이다).
- SKU 실제 판매가는 코드상 폴백 가격뿐이다.
- 월간 사용자 수·다운로드 수·매출 등은 레포에 없다.
- 테스트: 2026-12-11 실행 로그로 **35/35 통과** 확인 (`python -m unittest backend/test_billing.py backend/test_cover.py backend/test_security.py backend/test_audio_limits.py backend/test_mastering.py`, 9.387초, OK) — 과금 13건·커버 6건·보안 8건·오디오 제한 4건·마스터링 4건. 기존 "18/18 통과" 주장은 이 35건에 포함된다.
- Microsoft Store 출시 여부는 Deep Research 브리프(2026-12-09)에만 기재돼 있고 다른 문서에서 교차 확인되지 않았다.
