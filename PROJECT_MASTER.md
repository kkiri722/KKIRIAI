# KKIRI AI Sound Producer — 마스터 아키텍처 & 코드베이스 통합 문서

> **최종 통합 기준일:** 2026-12-06 (`v1.5.0 vc7` — 5대 스튜디오 · AI 마스터링 · Deep Coach · Play Billing · 24h 모니터링 · 프로덕션 심사 제출)  
> **목적:** 기존에 흩어져 있던 기획서·진화 회고록·코드 의존성 맵·라임체커 정리 문서 6종 및 `v1.4 → v1.5` 상용화/트러블슈팅 이력을 하나로 통합한 **단일 공식 기준 문서**입니다.

---

## 1. 서비스 개요 및 현재 아키텍처 (`v1.5`)

**KKIRI AI Sound Producer**는 73,975곡 차트 빅데이터 ML(`CatBoostRegressor`)과 48kHz 오디오 딥러닝(`LAION-CLAP`), 방송·스트리밍 표준 CPU 음향 계측(`pro_dsp`), 실시간 AI 마스터링(`mastering_engine`), 1:1 청음 코칭(`deep_coach`), 한·영 음운 라임 엔진(`rhyme_engine`), 15,824곡 차트 커버 빅데이터를 결합한 **올인원 모바일 사운드 프로듀싱 & A&R 스튜디오**입니다.

```text
[Client / Mobile App]
  React 19 + Vite 8 (sourcemap: false) + WaveSurfer.js v8 + Offscreen HTML5 Canvas
  ├─ Web / PWA : Netlify (https://kkiri-ai.netlify.app)
  └─ Android TWA : com.kkiriai.app (Digital Goods API + Play Billing v1.5.0 / vc7)
          │
          ▼  HTTPS REST API (ALLOWED_ORIGINS CORS 제한 · 2-Lane Concurrency Shield)
[AI Backend Server — Hugging Face Spaces / Docker (Port 7860)]
  FastAPI + Uvicorn (runtime.py + routers/billing|studio|cover.py + sound_doctor.py)
  ├─ GET/HEAD /                     : 24시간 UptimeRobot Keep-Alive & 헬스체크 (200 OK)
  ├─ POST /api/predict              : [Fast Lane] 45s RMS Highlight DSP + CatBoost + Studio Engine B v2
  ├─ POST /api/deep-coach           : 36s Highlight MP3 + Gemini Flash 쉬운 말 & 6-DAW 노브 처방 (🐚 3)
  ├─ POST /api/master-preview|full  : [Fast/Heavy Lane] 30s 고속 A/B & -1.0 dBTP MP3(🐚 3)/WAV(🐚 5)
  ├─ POST /api/verify|consume-title-shells : 다중 비교 타이틀곡 선정 서버 검증·차감 (🐚 5)
  ├─ POST /api/generate-cover       : 15,824곡 TF-IDF 컬러 + Gemini Art Director 3종 커버 (🐚 15)
  ├─ POST /api/analyze-rhyme        : 16마디 한·영 G2P + 32D 임베딩 + CatBoost 라임 맵
  ├─ POST /api/analysis-reward      : 가입 웰컴(4) + 첫 1곡 분석 런칭(+6) + 일일 분석(+1) 리워드
  ├─ GET  /api/chart-trends         : 월간 KR/Global YouTube Music 차트 & DNA 타겟
  ├─ GET  /api/cover-trends-stats   : 21개국 9개 장르 커버 시그니처 컬러 통계
  └─ /api/billing/*                 : Google Play 영수증 검증·소비·내역·부정 환불 동기화
          │
          ▼
[Auth / Ledger / Static & Monthly-Delta DB]
  ├─ Supabase : Auth (Email / Google GSI Nonce), user_wallets, attendance_logs,
  │             analysis_history, shell_purchases, shell_usage_logs, launch_bonus_claims
  └─ Static/Monthly DB : musicdata.csv (73,975곡), cover_trends.csv (15,824곡),
     best_catboost_regressor.cbm, dual_score_benchmarks.json, monthly_chart_benchmark.json,
     doctor_qa_kb.json (44.8KB), rhyme_models/ (4종 약 2.5MB)
```

### 5대 스튜디오 탭 (`frontend/src/App.jsx`)
| 탭 | 컴포넌트 | 핵심 기능 |
| :---: | :--- | :--- |
| **1. 1곡 분석** | `SingleAnalyzer.jsx` | Studio Pro Metering (`LUFS`, `LRA`, `4× True Peak dBTP`, `M/S 위상`, `보컬 포켓`), 무료 `AI 사운드 닥터`(21모듈), 유료 `Deep Coach`(🐚 3 · 쉬운 말 처방 + 6종 DAW 즉시 전환), 20곡 성장 트래킹(`historyGrowth.js`), 동적 Canvas+QR 리포트 PNG 저장 |
| **2. 마스터링** | `MasteringStudio.jsx` | 톤(밸런스·펀치·선명) × 음압(부드럽게·표준·강하게) 조합, 분석 직후 자동 30초 프리워밍 + 12곡/15분 캐싱 실시간 A/B 비교, `-1.0 dBTP` 풀버전 MP3(🐚 3)/WAV(🐚 5) 다운로드 |
| **3. 타이틀** | `TitleSelector.jsx` | 최대 10곡 순차 분석 큐(OOM 방지), 4대 전략(종합·숏폼 바이럴·글로벌·사운드 완성도) 실시간 랭킹 전환, 6대 선정 근거 및 트랙 역할 배정(🐚 5) |
| **4. 커버** | `AlbumCoverStudio.jsx` | KR 국내 K-차트 vs GLOBAL 21개국 4단계 커버 제작, Stage-1 Gemini 아트 디렉터 3종 동시 생성(🐚 15), 실시간 Result Finishing Studio(3000px 타이포그래피·256×256 타일 필름 그레인·`Parental Advisory`) & `3000×3000` / `1080×1920 (9:16)` PNG 저장 |
| **5. 라임** | `RhymeChecker.jsx` | 최대 16마디 한·영 교차 모음 운율 맵, `?` 빈칸 라임 단어 추천, 조사 보존 스마트 치환·인라인 편집, 1탭 복사 & 지우기 |
| *(마이페이지)* | `TrendAnalyzer.jsx` | 마이페이지 `KKIRI TREND LAB` 서브뷰 — 장르별 최신 차트 설계도, TOP 5 사운드 해부, BPM 맞춤 DAW(ms) 계산기 |

---

## 2. AI 엔진 & 모델 진화 요약 (Phase 1 → v1.4)

### 2-1. 히트 스코어링 & 오디오 계측 진화
1. **데이터 정제 (114,000곡 → 73,975곡):** `track_id` 중복 누수·인기도 10 미만·팟캐스트(`speechiness >= 0.66`)·비정상 길이를 제거하고, 불균형 분류(Accuracy 68% / Precision 20% 착시)에서 `CatBoostRegressor + Optuna` 백분위 캘리브레이션으로 전환(**히트 정밀도 71.3%, 장르 상위 15% 정확도 78.0%**).
2. **v2.0 Source Bias 감사 & 폐기:** `v2_workspace/`의 20만 곡(FMA/Jamendo 혼합) 스태킹 실험(`97.3%`)이 출처 편향으로 데모곡 점수 인플레이션(`+27~29점`)을 일으킴을 `verify_overfitting.py`로 입증하여, 스코어링은 순수 73,975곡 v1.0을 유지하고 **1위 레퍼런스 1:1 델타 & 동적 Sound Doctor**만 채택.
3. **실전 음원 튜닝 & v3.0 2단 엔진 분리:** 48kHz 단일 디코딩 통합(초기 1회 후 `2.6~3.0s`), `99.9%` 퍼센타일 Crest 보정, 한국어 어쿠스틱/R&B 물리 보정 적용. `RMS=0.18` 정규화 + 4kHz 대역폭 엔트로피 기반 구조 평가와 원본 파형 음질 평가를 분리하고 `6kHz LPF + -6.5dB` 31곡(62건) 블라인드 검증 통과(히트 평균 구조 `80.0점`, 훼손 오차 `-1.3점`).
4. **Studio Engine B v2 (`pro_dsp.py`) & Deep Coach (`deep_coach.py`):**
   - `ITU-R BS.1770 LUFS`, `LRA`, `4× ISP dBTP`, `120Hz` 이하 모노 위상, 보컬 포켓 선명도를 실측하고 인스트루멘탈(`is_instrumental`)을 자동 분기.
   - Deep Coach는 실측 수치 팩트 + 36초 하이라이트 오디오를 Gemini Flash에 함께 입력해 할루시네이션 없이 초 단위 노트 및 **6대 DAW(범용 DSP·Logic Pro·Ableton Live·FL Studio·Cubase·무료 플러그인)** 동시 노브 처방(`daw_plugins`) 생성.
5. **AI 마스터링 엔진 (`mastering_engine.py`, v1.4):** 30초 구간 고속 탐색 디코딩·클립 캐싱·단일 패스 `4×` 리미터 최적화로 대기 시간을 단축하고 `-1.0 dBTP` 클리핑 안전 리미팅 제공.

### 2-2. 한·영 AI 라임 & 플로우 체커 (`rhyme_engine.py`, `rhyme_models/`)
* **데이터 & 보안 격리:** 한·미 힙합 `7,127곡` 정제 가사(`82,737` 벌스 윈도우)로 학습하되 원시 가사는 배포 서버에서 완전 배제하고 익명화·압축 모델 4종(`~2.5MB`)만 탑재.
* **4단 하이브리드 파이프라인:**
  1. 한국어 7대 음운 변동(연음·구개음화·거센소리·7대표음·비음화·유음화·경음화) + 영어 `cmudict` 기반 **56개 공통 음소 공간 G2P** + 한·영 1박 이중모음/파열음 종성 교차(`cross_single_beat`, `_PLOSIVE_CODAS`).
  2. 어미 반복 가짜 라임(`~했어/~됐어`) 차단 **Stem-First 규칙** + `EojeolToken` 온전 어절·복합 처소 분리(`_COMPOUND_LOCATIVE_SUFFIXES`)·무갭 각운·앞/끝 모자이크 라임(`_is_head_tail_mosaic_rhyme`).
  3. 165,561 쌍 공출현 PPMI + SVD **32차원 음운 임베딩 (`phoneme_embeddings_32d.json`)**.
  4. 길이 누수(`n_lines`) 제거 16피처 **CatBoost GPU** 모델 (`Holdout R²=0.9958`, `5-Fold Artist-Disjoint CV R²=0.9950`, `KR→US Zero-Shot R²=0.9959`, 미학습 30벌스 인간 블라인드 순위 **Spearman $\rho = 0.8407$**).

### 2-3. AI 앨범 커버 스튜디오 (`build_cover_trends.py`, `cover_trends.csv`)
* **15,824곡 (21개국 9개 장르)** 차트 커버 양자화 DB에서 TF-IDF Lift($(\frac{p_g}{p_{\text{all}}})^{0.65} \times p_g^{0.35}$)로 장르별 시그니처 컬러 3종을 추출하고, 매월 `refresh_cover_trends_delta()`로 최신 차트 자켓을 증분 갱신.
* **`v1.5` 4단 품질 고도화 (`routers/cover.py`, `AlbumCoverStudio.jsx`):** Stage-1 Gemini Flash 아트 디렉터(한글 입력 보존 + 전 시안 스타일 반영 + No-Text 가드) · `aspectRatio: "1:1"` 400 재시도 폴백 · JPEG `quality=94, subsampling=0` + 실시간 `Result Finishing Studio`(Playfair Display / Noto Serif KR 타이포그래피, `256×256` 타일 필름 그레인, `Parental Advisory`, `3000×3000` & `9:16` PNG 동기화).

### 2-4. `v1.4 → v1.5.0` 상용화 고도화 및 실전 트러블슈팅 (`2026-12-03 ~ 2026-12-06`)
1. **백엔드 모듈화 & 2-라인 오디오 동시성 보호막 (`runtime.py`, `sound_doctor.py`, `routers/`, `e703341`, `f9a0547`):** 거대 단일 `main.py`를 역할별 모듈·라우터로 분리하고, 무료 CPU 서버(`2 vCPU / 16GB RAM`) 다중 접속 OOM을 막기 위해 `fast`(동시 3건/대기 35s) · `heavy`(동시 2건/대기 45s) 세마포어 + 초과 시 HTTP `503` 안전 방어를 적용.
2. **AI 마스터링 고속화 & 캐시 프리뷰 `500` 장애 복구 (`514c86c`, `2fdb4f8`, `c66a2f6`):** 30초 고속 탐색 디코딩·12곡/15분 클립 캐싱·단일 패스 `4×` 리미터·중복 HPSS 제거로 응답 속도를 대폭 단축하고 분석 직후 순차 프리워밍을 연동. 캐시된 마스터 프리뷰(`render_master_preview_from_cache`) 경로의 `NameError` **500 에러**를 즉시 수정하고 회귀 테스트를 추가.
3. **Deep Coach 쉬운 말 처방 & `4+6` 런칭 보너스 SQL/어뷰징 패치 (`cb2a674`, `b5ea52e`, `4a4b711`):** 전문 DSP 용어를 직관적 한국어 처방으로 순화하고 동적 리포트 카드에 연동. Supabase `sync_studio_wallet` / `reward_daily_analysis_shell`의 KST 날짜(`attend_date = v_today`) `DATE` 타입 캐스팅 오류를 교정(`b5ea52e`)하고, `launch_bonus_claims`(기기 영구 1회 · IP 24h 2회) 어뷰징 차단 및 첫 가입 환영 모달 적용.
4. **Google Play `v1.5.0 (vc7)` 정식 프로덕션 빌드 · 약관 동기화 · 24h 모니터링 `HEAD 405` 해결 (`91bb017`, `28dd4f7`, `20906c4`):**
   - `twa_build/build_aab.js` 하드코딩 경로 수정 후 서명 `.aab`(`4,269,037 bytes`) 빌드, 데이터 보안·로그인 세부정보(`testgoogle@naver.com`)·177개국 프로덕션 심사 제출(`2026-12-05`).
   - `WhatsNewModal` `GRAND OPEN · v1.5` 3카드·스튜디오 정보란 개편(`91bb017`), `terms.html` 웰컴 `4+6=10개` 문구 동기화(`20906c4`), `supabase_billing_schema.sql` 멱등성 재적용 완료.
   - **UptimeRobot 감시 함정 적발 및 패치 (`28dd4f7`):** 기존 `huggingface.co/spaces/...` 허브 페이지 모니터링으로 실제 백엔드 컨테이너 상태를 감지하지 못하던 문제와 `.hf.space/` 전환 시 FastAPI `@app.get("/")`의 `HEAD 405` 거부 문제를 검증(`GET 200 / HEAD 405`)으로 규명하고 `@app.head("/", include_in_schema=False)` 추가 후 라이브 `GET/HEAD 200 OK` 확인 완료.

---

## 3. 코드베이스 맵 & 의존성 주의 구역

### 3-1. Backend (`backend/`)
| 파일 | 핵심 역할 |
| :--- | :--- |
| `main.py` | FastAPI 메인 서버, CORS(`ALLOWED_ORIGINS`), `GET/HEAD /` 헬스체크, `/api/predict`, `/api/chart-trends`, Startup JIT/CLAP 예열 |
| `runtime.py` | 공용 설정, 조개 비용/제한 상수, 2-라인 동시성 세마포어(`fast`/`heavy`), IP/디바이스 해시, `SupabaseShellGuard` 인스턴스 |
| `sound_doctor.py` | 1위 레퍼런스 1:1 델타 비교 및 21모듈 동적 AI Sound Doctor 진단/처방 생성 |
| `routers/studio.py` | `/api/deep-coach`, `/api/master-preview`, `/api/master-full`, `/api/analyze-rhyme`, `/api/analysis-reward` 엔드포인트 |
| `routers/cover.py` | `/api/cover-trends-stats`, `/api/generate-cover` — 15,824곡 TF-IDF 컬러 + Stage-1 Gemini Art Director & `aspectRatio` 400 폴백 |
| `routers/billing.py` | `/api/billing/*` — Google Play 카탈로그, 영수증 검증/적립, 타이틀 🐚 차감, 구매 내역, 무효 결제 동기화 |
| `pro_dsp.py` | CPU 스튜디오 물리 계측(`LUFS`, `LRA`, `4× dBTP`, `M/S`, `120Hz` 모노, 보컬 포켓) |
| `deep_coach.py` | `ffmpeg` 자동 탐색, 36초 하이라이트 인코딩, Gemini 청음 JSON + 6종 DAW 처방, Supabase JWT/RPC 차감 |
| `mastering_engine.py` | AI 마스터링 DSP (30초 고속 탐색 + 12곡/15분 LRU 클립 캐시 & 풀버전 단일 패스 `4×` `-1.0 dBTP` 리미팅) |
| `rhyme_engine.py` | 한·영 통합 G2P, 16마디 라임 그룹 맵, `?` 단어 추천, 1줄 `subtle_hint` |
| `billing.py` | Google Play SKU 카탈로그(`kkiri_shells_10/30/100/300`), `androidpublisher v3` 영수증 검증·소비·환불 동기화, `service_role` RPC 적립 |
| `build_cover_trends.py` / `update_monthly_chart_db.py` | 월간 차트(`monthly_chart_benchmark.json`) 및 차트 커버(`cover_trends.csv`) 증분 갱신 |
| `test_billing.py` / `test_cover.py` | Google Play 인앱결제·동시성·캐시 프리뷰 & 앨범 커버 아트 디렉터 단위 테스트 (18/18 통과) |
| `dev_cover_server.py` / `dev_rhyme_server.py` | 로컬 경량 단독 테스트 서버 (`7861`, `7862`) |

### 3-2. Frontend (`frontend/src/` & `frontend/public/`)
* **`App.jsx` / `App.css`:** non-destructive 탭 마운트(`display` 토글), Supabase Auth/지갑/20곡 히스토리 동기화, 부팅 스플래시, 단일 가드(`kkiriGuard`) 스마트 뒤로가기 & 퇴근 모달, 마이페이지(내 곡·FAQ·가이드·트렌드·문의·계정삭제/약관).
* **`utils/`:** `historyGrowth.js`(20곡 아카이브 & 버전 골격 매칭), `predictCache.js`(`kkiri_predict_cache_v5_2`), `i18n.js`(`kkiri_lang`), `localizeCoachingEn.js`, `playBilling.js`(TWA Digital Goods API + PaymentRequest + 미소비 결제 복구).
* **`components/`:** `SingleAnalyzer.jsx`(`API_BASE_URL` export 공유 — **삭제/이름변경 금지**), `MasteringStudio.jsx`, `TitleSelector.jsx`, `AlbumCoverStudio.jsx`, `RhymeChecker.jsx`, `TrendAnalyzer.jsx`, `AuthModal.jsx`(SHA-256 Nonce GSI), `WhatsNewModal.jsx`, `ShellConfirmModal.jsx`, `ShellShopModal.jsx`.
* **`public/` 필수 TWA/정책 파일:** `.well-known/assetlinks.json` (`com.kkiriai.app` 4종 SHA-256 + `app.netlify.kkiri_ai.twa`), `_headers` (`application/json` & 보안 헤더), `manifest.json`, `sw.js`, `privacy.html`, `terms.html`, `delete-account.html`.

### 3-3. 절대 깨지면 안 되는 연동 포인트
1. **`POST /api/predict` 응답 키:** `dual_scores`, `dual_brain`, `extracted_features`, `studio_metering`, `timeline`, `viral_hook`, `similar_tracks`, `vocal_match`, `feedback` 구조 하위 호환 필수.
2. **`SingleAnalyzer.jsx`의 `export const API_BASE_URL`:** `TitleSelector.jsx`, `TrendAnalyzer.jsx` 등이 직접 참조.
3. **프로덕션 빌드 전 `frontend/.env.local` 부재 확인:** `VITE_COVER_API_URL=http://localhost:...`가 실빌드에 섞이지 않도록 유지.
4. **미발매 음원 Zero-Retention 보안:** 업로드된 모든 오디오 임시 파일은 `finally` 블록에서 즉시 삭제(`os.remove`), 외부 학습·보관 없음.

---

## 4. 배포 · DB · 브랜치 운영 규칙

* **프론트엔드 (Netlify):** `kkiri-ai.netlify.app` (`netlify.toml`, `build.sourcemap: false`)
* **백엔드 (Hugging Face Spaces):** `KKIRI722/kkiri722-hit-backend` (`https://kkiri722-kkiri722-hit-backend.hf.space`) — `.github/workflows/sync-hf.yml`이 **`main` 브랜치의 `backend/**` 변경 푸시 시에만** `HfApi.upload_folder`로 자동 동기화 (`backend/.env` 제외).
* **24시간 Keep-Alive 모니터링 (UptimeRobot):** `https://kkiri722-kkiri722-hit-backend.hf.space/`(`GET`/`HEAD` `200 OK`) 및 `https://kkiri-ai.netlify.app/` 5분 주기 감시 및 이메일 알림 연동.
* **브랜치 운영 원칙 (`main` 고정):** 정식 출시(`v1.5.0`) 이후 주 작업 브랜치를 **`main`으로 고정**하고 `dev`도 동일 커밋으로 동기화 유지합니다. DB 스키마(`supabase_billing_schema.sql`)는 멱등(`IF NOT EXISTS` / `CREATE OR REPLACE`)으로 작성되어 재실행이 안전하며, HF Spaces Secrets(`GOOGLE_PLAY_SERVICE_ACCOUNT_JSON`, `SUPABASE_SERVICE_ROLE_KEY`, `BILLING_ADMIN_SECRET`, `GEMINI_API_KEY`)를 관리합니다.
* **로컬 보안 파일 관리:** `signing.keystore`, `signing-key-info.txt`, `KKIRI AI - Google Play package/kkiri-billing-*.json`, `backend/.env`는 `.gitignore` 및 `.dockerignore`로 Git/Docker 업로드를 전면 차단합니다.

---

## 5. 사업자 · 통신판매 · 세무/정산 운영 매뉴얼 *(집/사무실 공용 영구 기준)*

> **주의:** 이 문서는 어느 PC에서 `git pull`하더라도 세무·신고 일정을 바로 안내할 수 있도록 정리한 공용 운영 가이드입니다. *(주민등록번호·사업자등록번호 원본·휴대폰번호·자택 상세주소 등 민감 개인정보는 공개 저장소 보안상 기록하지 않습니다.)*

### 5-1. 사업자 기본 프로필
* **상호명:** `바끼리연구소`
* **과세유형:** **개인사업자 · 일반과세자** *(업종코드 `722000` 응용 소프트웨어 개발 및 공급업 기준)*
* **업종 구성:**
  * 주업종: `722000` (응용 소프트웨어 개발 및 공급업)
  * 부업종: `525101` (전자상거래 소매업 — 정부24 통신판매업 신고용)
* **연동 브랜드 / 사이버몰:** `KKIRI AI` (`https://kkiri-ai.netlify.app`) · `com.kkiriai.app`

### 5-2. 개업 직후 필수 완료 체크리스트 (1회성)
1. **[홈택스] 사업자등록증 발급 확인 및 주소 정정 점검**
   * 전입신고 직후 구 주소로 접수된 경우, 발급 직후 **홈택스 → 사업자등록 정정신고**로 현 거주지(또는 사업장) 주소로 먼저 변경한 뒤 다음 단계 진행.
2. **[홈택스] 사업용 계좌 & 사업용 신용카드 등록**
   * 자주 쓰는 대표자 명의 통장 1개 + 카드 1개를 홈택스에 등록해 서버·API·장비 매입세액 공제 증빙 자동 수집.
3. **[정부24] 통신판매업 신고** *(사업자등록증 확정 후 진행)*
   * **KKIRI AI 인앱 조개**는 실물 배송이 없는 무형 디지털 재화이므로 은행 에스크로 대신 **'구매안전서비스 비적용 대상(확인서)'**으로 신고.
   * 관할 시·군·구청 승인 후 **등록면허세(연 약 40,500원) 납부** → **통신판매업 신고번호** 발급 완료.
4. **[스토어 & 앱 약관] 사업자 정보 등록**
   * **Google Play Console** → 개발자/결제 프로필 한국 추가 정보에 **사업자등록번호 + 통신판매업 신고번호 + 발급 기관명(구청/시청)**을 등록증과 오타·띄어쓰기 없이 동일하게 입력.
   * 우리 앱 [frontend/public/terms.html](frontend/public/terms.html) 하단 사업자 정보란에도 동일 내용 반영.

### 5-3. 매년 놓치면 안 되는 정기 세무 신고 일정 (일반과세자)

| 시기 | 세목 | 대상 기간 | 핵심 처리 요약 |
| :--- | :--- | :--- | :--- |
| **매년 1월 1일 ~ 1월 25일** | **부가가치세 2기 확정신고** | 직전 해 7/1 ~ 12/31 | 매출 없으면 홈택스 **1분 무실적 신고** / 매출 있으면 **총결제액 기준** 국내분(10%) + 해외분(영세율 0%) 분리 신고 + 매입세액 공제 |
| **매년 4월 1일 ~ 4월 25일** | 부가세 1기 예정고지/신고 | 당해 1/1 ~ 3/31 | 고지서 나오면 납부(초기·무실적 시 보통 미발생, 고지 여부만 홈택스 확인) |
| **매년 5월 1일 ~ 5월 31일** | **종합소득세 확정신고** | 직전 해 1/1 ~ 12/31 | 사업소득(인앱결제 매출 - 구글 수수료 - 서버/API/장비 필요경비) + 기존 근로/기타소득 합산 신고 |
| **매년 7월 1일 ~ 7월 25일** | **부가가치세 1기 확정신고** | 당해 1/1 ~ 6/30 | 매출 없으면 **무실적 신고** / 매출 있으면 국내(10%) + 해외(영세율 0%) 분리 신고 + 매입세액 공제 |
| **매년 10월 1일 ~ 10월 25일** | 부가세 2기 예정고지/신고 | 당해 7/1 ~ 9/30 | 고지서 발행 여부만 홈택스 확인 |

### 5-4. Google Play 인앱결제 부가세·종소세 실무 원칙
* **매출 기준액:** 통장에 입금된 순정산액이 아니라 **소비자 총 결제액(수수료 차감 전)**을 매출로 잡고, Google Play 수수료는 경비(매입/수수료)로 처리.
* **국내 vs 해외 구분:** Play Console 정산 리포트(국가별 매출) 기준으로 **대한민국(KR) 결제분은 부가세 10% 과세**, **해외 국가 결제분은 영세율(0%)**로 분리 신고. *(반드시 월별 정산 리포트 CSV/PDF 보관)*
* **매출 0원이라도 기한 내 '무실적 신고' 필수:** 기한을 넘기면 무신고 가산세(또는 매입공제 불이익)가 발생할 수 있으므로 1월·7월·5월 마감일 전 반드시 홈택스 확인.
