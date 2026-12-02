# KKIRI 히트곡 판별기 (Dual-Brain A&R Studio v4.0) 프로젝트 컨텍스트

## 1. 현재 시스템 아키텍처 (v1.0 검증 스코어링 + 동적 15모듈 AI Sound Doctor 적용 완료)
- **Backend (`backend/main.py`):** FastAPI 기반 듀얼 브레인 AI 엔진 (`v1.0` 스코어링 + 업그레이드된 동적 Sound Doctor)
  - **좌뇌 (CatBoost ML, 가중치 80%):** `best_catboost_regressor.cbm` + `model_columns.pkl` (73,975곡 정예 DB, 19개 피처: librosa 13개 오디오 스펙 + 장르 + 파생변수 5종, 정밀도 71.3% / 장르 상위 15% 정확도 78.0%).
  - **우뇌 (LAION-CLAP DL, 가중치 20%):** `laion/clap-htsat-unfused` 사전학습 오디오 딥러닝 모델이 하이라이트 45초(48kHz) 파형을 직접 듣고 사운드 질감·보컬 선명도 및 6대 믹싱 결함 평가.
  - **동적 AI Sound Doctor (신규 적용):** 1위 유사 히트곡(`similar_tracks[0]`)과 1:1 델타 비교 + **15종 결함 모듈 중 심각도 TOP 3 동적 선별** + **이원화 출력(상단 `ar_summary`: A&R 대중성·멜로디 각인·숏폼 바이럴 코멘트 / 하단 `pro_prescription`: 프로듀서 DAW 실전 수치)**.
  - *(참고: `v2_workspace/`의 20만 곡 스태킹 실험은 Source Bias 검증 결과 데모곡 점수 인플레이션이 확인되어, 스코어링은 검증된 v1.0을 유지하고 Sound Doctor만 채택함)*
- **Frontend (`frontend/src/`):** React (Vite) + Wavesurfer.js + html2canvas/jsPDF

## 2. 절대 유지해야 하는 핵심 기능 (유실 금지)
1. `SingleAnalyzer.jsx`의 원클릭 샘플 데모 버튼 2종 (`K-Pop 메가 히트곡 샘플`, `믹싱 보강 필요 데모 샘플`)
2. `Wavesurfer.js` 파형 플레이어 + 15초 숏폼 바이럴 킬링파트(`viral_hook`) + 4구간 에너지 타임라인(`timeline`) 클릭 시 구간 점프 기능
3. 표절 오해 방지 사운드 레퍼런스 매칭 UI (`스펙 부합 %` 및 `ref_specs` 표시)
4. PRO 전용 보컬 톤 매칭(`vocal_match`) 및 AI Sound Doctor DAW 처방전(`pro_prescription`)
5. `localStorage` 기반 최근 분석 기록(`anr_studio_history`) 및 탭 이동 시 상태 유지

## 3. 2026-11-15 완료된 신기능 & Google Play 14일 비공개 테스트 중반 배포 대기 항목
- **현재 배포 전략:** Google Play Console 14일 비공개 테스트 기간 중반에 **"테스터 피드백 반영 대규모 기능 업데이트"**로 배포하기 위해, 아래 신기능들은 **로컬 코드에만 반영 완료**하고 Netlify 프로덕션 배포는 보류해 둔 상태임. 사용자가 *"배포해 줘"*라고 지시하면 즉시 Netlify(`siteId: 3e3a73f6-6d78-4888-ba9e-c0ef5dcbab83`) 및 Hugging Face 백엔드에 반영할 것!
- **반영 완료된 로컬 코드 내역:**
  1. **상단 고정 Dual-Brain 80:20 배너 & 4탭 스위처 (`frontend/src/App.jsx`):**
     - `🎧 1곡 정밀 분석 & 코칭` (`SingleAnalyzer.jsx`)
     - `🏆 동시 비교 · 타이틀곡 선정` (`TitleSelector.jsx`) — 2~10곡 다중 드래그 앤 드롭, 1곡씩 순차 분석 큐(실시간 롤링 멘트 & 잠정 1위 선두 중계), 4가지 관점(종합 밸런스 / 숏폼 바이럴 / 글로벌 차트 / 사운드 완성도) 즉시 재선정, 6대 선정 근거, 수록곡 역할 배정 및 추천 트랙리스트 순서, 5곡 샘플 앨범 원클릭 체험.
     - `📈 최신노래 동향분석` (`TrendAnalyzer.jsx`) — 장르×컨셉 작곡 시작 전 AI 설계도(Track Blueprint), 구상 스펙 시뮬레이터 & BPM 연동 DAW 세팅값(사이드체인 릴리즈/프리딜레이/점8분 딜레이 ms) 자동 계산기, 한국(KR)/글로벌(GLOBAL) 차트 TOP 히트곡 사운드 해부 및 원곡 듣기 연동.
     - `🎨 AI 앨범 커버 (PRO)` (`AlbumCoverStudio.jsx`) — 유료 전용 BM2 탭. `anr_studio_history` / `anr_last_active_result` 오디오 DNA 자동 연동, `73,975곡 음원 스펙 × 15,824곡 차트 커버 빅데이터 AI` 배너, 독립 2분할 대형 선택 카드(`STEP 1 · 필수 선택`: 국내 K-차트(`kr`) vs 글로벌 21개국(`global`) 감성 기준 + 실시간 시그니처 컬러 도트 미리보기), KKIRI 아틀리에 라이브 페인팅 5단계 로딩 스테퍼, 시안 A/B/C 3종 동시 생성, 스포티파이/멜론 모바일 플레이어 목업, HTML5 Canvas 기반 유통사 등록용 1:1(3000×3000 PNG) 및 릴스·쇼츠용 9:16(1080×1920 PNG) 원클릭 다운로드.
  2. **백엔드 보안, 월간 차트 & 15,824곡 앨범 커버 빅데이터 자동 갱신 (`backend/main.py`, `backend/build_cover_trends.py`, `backend/cover_trends.csv`, `frontend/vite.config.js`):**
     - `vite.config.js`: `build.sourcemap: false` 적용 완료
     - `backend/main.py`: `ALLOWED_ORIGINS` (`https://kkiri-ai.netlify.app`, `http://localhost:5173`, `http://127.0.0.1:5173`) CORS 제한, 매월(`YYYY-MM` 변경 시) 백그라운드 스레드에서 안전하게 `update_monthly_chart_db.py` 및 `build_cover_trends.refresh_cover_trends_delta()`(월 최대 180곡 신규 차트 자켓 증분 분석) 자동 실행(`ensure_monthly_chart_fresh()`), `GET /api/chart-trends`, `GET /api/cover-trends-stats`, `POST /api/generate-cover` 엔드포인트 추가.
     - **15,824곡 차트 커버 빅데이터(`backend/cover_trends.csv`):** 21개국 9개 장르 차트 커버의 색상·명도·채도 실측 DB. 서버 시작 시 TF-IDF(상대 빈도 Lift Score)로 장르별 고유 시그니처 컬러 3종을 추출해 프롬프트와 프론트 팔레트에 반영.
     - **이미지 생성 프로바이더 & 안전장치:** `IMAGE_API_PROVIDER`(`google` / `replicate` / `openai`) 및 `GEMINI_API_KEY`(기본 모델 `gemini-2.5-flash-image`) 연동 완료. 키 미설정 또는 API 오류 시 고해상도 SVG 샘플 3종(Mock) 자동 대체. 유료 API 남용 방지용 쿼터(`COVER_LIMIT_PER_IP_HOUR=5`, `COVER_LIMIT_PER_DAY=100`) 및 아티스트 실명/선정성 키워드 사전 치환 필터 내장.
     - **로컬 개발용 파일 주의사항:** 로컬 테스트를 위해 `backend/dev_cover_server.py`(포트 7861 경량 테스트 서버)와 `frontend/.env.local`(`VITE_COVER_API_URL=http://localhost:7861`)이 생성되어 있음.
  3. **Google Play 스토어 등록 에셋 (`store_assets/`):**
     - `icon-512.png` (512×512), `feature-graphic-1024x500.png` (1024×500), `screenshots/screenshot_01~06.png` (1080×1920 6장), `store_listing_copy.md` (앱 이름 및 설명 문구), `KKIRI AI - Google Play package/KKIRI AI.aab` 준비 완료.

## 4. 프로덕션 배포 시 필수 체크리스트 (다음에 "배포해 줘" 요청 시 순서대로 수행할 것)
1. **Hugging Face Space 백엔드 업로드 (`kkiri722-kkiri722-hit-backend.hf.space`):**
   - 반영 필수 파일: `backend/main.py`, `backend/requirements.txt`(`Pillow` 추가됨), `backend/best_catboost_regressor.cbm`, `backend/model_columns.pkl`, `backend/dual_score_benchmarks.json`, `backend/musicdata.csv`, `backend/update_monthly_chart_db.py`, `backend/monthly_chart_benchmark.json`, `backend/build_cover_trends.py`, `backend/cover_trends.csv`(15,824곡 DB).
   - **절대 업로드 금지:** `backend/.env` (API 키 유출 방지 — `.gitignore` 및 `.dockerignore`로 차단됨).
   - **Hugging Face Space Secrets 설정 안내:** Space Settings → Variables and secrets에 `IMAGE_API_PROVIDER=google`, `GEMINI_API_KEY=<새로 발급한 키>`(채팅에 노출된 기존 키는 폐기 후 재발급 권장), 필요 시 `COVER_LIMIT_PER_IP_HOUR`, `COVER_LIMIT_PER_DAY` 등록.
2. **Netlify 프론트엔드 빌드 및 배포 (`siteId: 3e3a73f6-6d78-4888-ba9e-c0ef5dcbab83`):**
   - **⚠️ 배포 빌드 전 필수 확인:** `frontend/.env.local`에 로컬 테스트용 `VITE_COVER_API_URL=http://localhost:7861`이 남아 있으면 프로덕션 빌드(`npm run build`) 시 `localhost:7861`이 번들에 포함되므로, **프로덕션 빌드 전에 반드시 `frontend/.env.local`을 삭제하거나 비활성화한 뒤 빌드**할 것!
   - 정식 유료 잠금(Paywall)을 켤 때는 `frontend/.env`의 `VITE_ENABLE_PAYWALL=true`로 설정 후 빌드할 것.

## 5. 산출물 & 백업 현황 (2026-11-24 기준)
- **계산식 정리 문서:** `KKIRI_AI_앨범커버_계산식_정리.pdf`, `KKIRI_AI_계산식_정리.pdf`
- **발표/포트폴리오 마스터 문서:** `PROJECT_EVOLUTION_MASTER.md` (초창기 모델링 실패·개선 스토리 ~ v3.4 라임 스튜디오 상세)
- **Google Drive 최신 백업:** `hitsong_backup_2026-11-24_v3.4.zip` (Drive ID: `1yZR8gzSi82PtYXRT1vcmtixROV7w0zqs`, 149개 파일 · 232.20 MB, 폴더 `히트송판별기/백업` ID `1BLb3fCAtbpkN923PtPYh_yLmrG7HGsuq`, `.venv`·`node_modules`·`.git`·`.env`·`dist` 제외)
- *(이전 백업: `hitsong_backup_2026-11-18_v3.2.zip` · Drive ID `1vezqJgw7N1vWvRDjx7p6nqOU4zo40zGA`)*
## 6. 2026-11-18 v3.0 2단 분리 엔진 & X-Ray 시각화 통합 완료 (`v3_workspace/` → 라이브 통합)
- **핵심 아키텍처 전환 (서버 추가 부담 0%):** 무거운 외부 모델 추가 없이 기존 `librosa` + `LAION-CLAP(48kHz)`만 재사용하여 3초대 추론 속도를 유지하면서, **엔진 A(작곡·편곡 포텐셜)**와 **엔진 B(믹싱·사운드 완성도)**를 물리적으로 분리 평가.
  - **엔진 A (`engine_a_score` · 75%):** `RMS=0.18` 볼륨 정규화 + 4kHz 이내 4-Band 스펙트럼 대역폭 채움률(엔트로피) + `liveness` 변동계수(CV) + 장르 표준 상업 음압 치환을 적용해, 볼륨·고역 손실에 흔들리지 않는 순수 구조 점수를 `best_catboost_regressor.cbm`($R^2=0.6868$, Spearman $\rho=0.8289$, Precision $85.7\%$) 스케일로 산출.
  - **엔진 B (`engine_b_score` · 25%):** 원본 파형 그대로의 5-Band FFT, Crest Factor(99.9% 퍼센타일), Stereo Width, Loudness 및 LAION-CLAP(48kHz) 청취를 결합해 사운드 완성도 평가.
  - **스마트 원석 게이트 & X-Ray 판정 (`xray_verdict`):** `엔진 A >= 75` & `엔진 B < 70`인 미마스터링/데모 트랙은 엔진 A 점수는 높게 유지하되 종합 점수(`genre_score`)는 `65~74.5점`대(`💎 다이아몬드 원석`)로 밸런싱.
- **31곡(원본 vs `6kHz LPF + -6.5dB + 노이즈` 훼손본 = 62건) 블라인드 검증 통과:** 최신 메가히트 13곡 평균 A `80.0점`(훼손 오차 `-1.3점`, B 감점 `-24.9점`), 실제 데모/어쿠스틱(`40~69점대`) 정상 분리 확인.
- **프론트엔드 UI 개편 (`SingleAnalyzer.jsx`):**
  - 상단 카드 `🎼 엔진 A (작곡·편곡 포텐셜)` / `🎛️ 엔진 B (믹싱·사운드 완성도)` 라벨 개편 및 **🔬 X-Ray 진단 뱃지** 추가.
  - **🔬 5-Band 주파수 X-Ray 비교 보드** 게이지 바 추가.
  - 기존 JSON 응답 키(`dual_scores`, `dual_brain.left_brain_ml`, `dual_brain.right_brain_dl`, `extracted_features`, `feedback` 등) 100% 하위 호환 유지 (`npm run lint`, `npm run build`, `FastAPI TestClient` 검증 완료).
## 7. 2026-11-18 v3.2 UI/UX 고도화 · 비음악 게이트 · 글로벌 한/영 로컬라이징 완료
- **디자인 정리:** 4탭 전반의 불필요한 장식 이모지 제거(🐚, 등급 배지, 🏆만 유지) 및 다크 네온 타이포그래피 통일 (`SingleAnalyzer.jsx`, `TitleSelector.jsx`, `TrendAnalyzer.jsx`, `AlbumCoverStudio.jsx`).
- **비음악 감지 게이트 (`backend/main.py`, `SingleAnalyzer.jsx`):** CLAP 대화/통화 프롬프트 + 물리 스펙 게이트(808 힙합/어쿠스틱 보호) 및 `/icon-192.png` 안내 카드 + 원클릭 재선택 연결.
- **마이페이지/고객지원 3단 인모달 뷰 (`App.jsx`, `App.css`):** `[자주 묻는 질문]`(핵심 Q&A 5선 아코디언) + `[이용 가이드]`(4대 스튜디오 단계별 가이드 & 바로가기) + `[1:1 오픈카카오톡 문의하기]`(진단 정보 클립보드 자동 복사).
- **모바일 네이티브(TWA) & 한/영 로컬라이징 (`App.jsx`, `frontend/src/utils/i18n.js`):** 768px 이하 하단 고정 네비게이션 바(`.mobile-bottom-nav`), `pushState`/`popstate` 뒤로가기 방어, `localStorage('kkiri_lang')`·`navigator.language` 기반 자동 한/영 설정 및 `[KR | EN]` 헤더 토글(전 탭 + 챗봇 + PNG 리포트 카드 영문 적용).
- **배포 전 최종 검증 통과:** `npm --prefix frontend run lint` (0 errors) · `npm --prefix frontend run build` (`vite build` 311ms, 0 errors).
- **작업 종료 규칙:** 의미 있는 기술적·아키텍처적·기능적 진전(신규 기능, 모델/알고리즘 개선, UX 구조 개편 등)이 있는 작업이 마무리될 때마다 종료 직전에 `PROJECT_EVOLUTION_MASTER.md`를 갱신할 것 (단순 재배포, 사소한 문구/스타일 수정 등 발전적 의의가 적은 작업은 생략).

## 8. 2026-11-21 사전테스트 1차 업데이트 (UPDATE v1.1) & GitHub 자동 배포 파이프라인 구축 완료
- **GitHub 자동 배포(CI/CD) 연동 (`kkiri722/KKIRIAI` Private):**
  - 프론트엔드(`frontend/`): Netlify(`kkiri-ai`, Base directory `frontend`, Build `npm run build`, Publish `dist`)와 GitHub 저장소를 직접 연동해 `git push` 시 자동 빌드·배포되며, TWA 앱(`.aab` 재업로드 없이)에 즉시 반영됨.
  - 백엔드(`backend/`): `.github/workflows/sync-hf.yml` (`HF_TOKEN` Repository Secret)을 통해 `backend/` 변경 푸시 시 Hugging Face Space(`KKIRI722/kkiri722-hit-backend`)로 `README.md`/`.gitattributes`를 보존한 채 자동 동기화·재빌드됨.
- **히스토리 성장 트래킹 (`frontend/src/utils/historyGrowth.js`, `SingleAnalyzer.jsx`):**
  - 보관 한도를 기존 6곡(동일 파일명 덮어쓰기)에서 **최대 20곡 버전 누적 보존**(`MAX_HISTORY_ITEMS = 20`)으로 확장.
  - 파일명 정규화(`normalizeTrackStem`: `_v1`, `_mix`, `_수정`, `_최종`, `(2)` 등 버전 꼬리표 제거) + 오디오 불변 골격(`BPM ±1.5`, `Key/Mode` 및 나란한조, `Duration ±4.5s`) 하이브리드 자동 매칭(`findBestPreviousMatch`, 시간순 이전 버전 우선 매칭) + 결과 화면 비교 대상 수동 변경 드롭다운 및 `[🔄 수정본 비교]` 대기 모드 구현.
- **마이페이지 내 분석 곡 관리 (`App.jsx` `myPageView === 'tracks'`):**
  - `App.jsx`와 `SingleAnalyzer.jsx` 간 20곡 히스토리 상태를 일원화하고 `localStorage`(`anr_studio_history`) + Supabase `analysis_history`(`cloudId` 동기화)에 동시 반영.
  - 1번 탭 하단은 최신 5곡 + `전체 관리 (N/20) →` 링크로 슬림화하고, 마이페이지 전용 곡 관리 뷰에서 리포트 열기 · 수정본 비교 · 개별 곡 선택 삭제 · 2단계 전체 비우기를 지원함.
- **모바일 네이티브 UX 고도화 & 탈(脫)이모지 업데이트 노트 (`App.jsx`, `WhatsNewModal.jsx`, `changelogConfig.js`, `App.css`):**
  - 세션 1회 부팅 스플래시(`.kkiri-boot-splash`, 백엔드 워밍업 병행 및 스플래시 종료 전 `WhatsNewModal` 자동 노출 보류 `suspendAutoOpen`) 적용.
  - 단일 히스토리 가드(`kkiriGuard`) 기반 단계별 스마트 뒤로가기(모달 서브뷰 → 모달 닫기 → 결과 화면에서 업로드 라운지 복귀 → 타 탭에서 1번 탭 복귀 → 루트에서 KKIRI 퇴근 확인 모달 `.kkiri-exit-card`, 한/영 지원) 구현.
  - `changelogConfig.js` 및 `WhatsNewModal.jsx`를 이모지 없는 모던 3카드(`UPDATE v1.1 · 2026.11`: `01 · 성장 트래킹`, `02 · 마이페이지 · 20곡 확장`, `03 · 모바일 최적화`)로 개편 완료.
- **Android TWA 패키지(`com.kkiriai.app`) 디지털 애셋 링크 & 헤더 정식 연동 (`frontend/public/.well-known/assetlinks.json`, `frontend/public/_headers`, 커밋 `5ae8531`):**
  - Google Play Console 실서비스 패키지명 `com.kkiriai.app`(앱 ID `4972324979843223208`, 버전 코드 `3`)과 Play 앱 서명 키 3종(`3A:FE:...` 현행, `10:91:...` 양자 내성 베타, `7D:E7:...` 이전 서명 키) + 업로드 키(`BC:DA:...`) SHA-256 지문을 `assetlinks.json`에 등록(기존 `app.netlify.kkiri_ai.twa` 병행 유지).
  - `frontend/public/_headers`에 `/.well-known/assetlinks.json` 전용 `Content-Type: application/json; charset=utf-8` 및 `Cache-Control: public, max-age=300` 응답 헤더를 명시하고 Netlify 프로덕션 배포(`6b00fb3d4d9d3057192084b5`, `200 OK`) 및 Play Console 딥 링크 검증(**`모든 링크 작동 중` · `도메인 소유권이 확인됨`**) 통과 확인.

## 9. 2026-11-23 v3.3 한·영 랩 라임 & 플로우 체커(RhymeChecker) 구축 및 4탭·마이페이지 UX 개편 완료
- **데이터셋 & RTX 4060 GPU 머신러닝 (`rhyme_workspace/` 독립 검증 완료):**
  - 국힙 85%(8,500곡) + 미힙 라임 장인 15%(1,500곡) 총 10,000곡 후보 중 `7,127곡` 정제 가사를 수집(원시 가사·체크포인트·로컬 워크스페이스는 `.gitignore`로 로컬 격리)하고, 한국어 음운 변동 G2P + 영어 CMU ARPAbet 기반 32차원 음운 임베딩(`phoneme_embeddings_32d.json`)과 CatBoost GPU(`rhyme_tightness_catboost.cbm`, 16개 길이-불변 피처)를 학습.
  - **Stem-First Rhyme Rule & 블라인드 인간 순위 상관 검증:** `~했어/~됐어/~거야/~잖아` 어미·조사만 겹치는 가짜 라임 및 동일어 반복에 하드 패널티(Holdout `R² = 0.9958`, `RMSE = 1.7531`, 5-Fold Artist-Disjoint `R² = 0.9950 ± 0.0005`, KR→US Zero-Shot `R² = 0.9959`, 30벌스 신규 블라인드 인간 순위 Spearman `ρ = 0.8407`)를 검증.
- **라이브 백엔드 & 프론트엔드 통합 (`backend/rhyme_engine.py`, `backend/main.py`, `frontend/src/components/RhymeChecker.jsx`, `frontend/src/App.jsx`):**
  - `backend/rhyme_models/`(약 2.5MB) 승격 및 `POST /api/analyze-rhyme` (`/api/check-rhyme` 별칭) 추가 (`FastAPI TestClient` 검증 통과).
  - 하단/상단 4탭을 **`1곡 분석 → 라임 체커 → 타이틀 선정 → 앨범 커버`** 작업 흐름 순으로 재배치하고, `TrendAnalyzer`는 마이페이지 내부 **KKIRI TREND LAB** 전용 서브뷰(`← 뒤로가기` 복귀)로 이동.
  - 점수 UI를 덜어내고 **원클릭 라임 단어 추천 · 8마디 형광펜 & 마디별 음절 배지 · BPM 직접 설정 슬라이더 바(60~180 BPM)** 중심으로 UX를 다듬고, 새소식 모달(`changelogConfig.js`)을 **`UPDATE v1.2 · 2026.11` (사전테스트 2차 업데이트)**로 갱신.
  - **2차 배포 & Android `.aab` v4 완료 (`2026-11-24`):** `.github/workflows/sync-hf.yml`을 `huggingface_hub` `upload_folder`로 개선해 HF Space(`d6e49a29`) 바이너리 `.cbm` 업로드 및 `/api/analyze-rhyme` `200 OK` 복구, Netlify(`6b045f5bddd871967a223dcf`) 배포 완료. `@bubblewrap/core` + JDK 17 + Android SDK 36으로 `com.kkiriai.app` (`versionCode: 4`, `versionName: "1.1.0"`, `minSdkVersion: 24`) 서명 `.aab` 빌드 및 `signing.keystore`(`BC:DA:88:...`) 검증 완료 (`1.85MB` Play Console 업로드).
  - **3차 비공개 업데이트용 로컬 선반영 (커밋 `a2621b0` 라이브 반영):** `RhymeChecker.jsx`에서 상단 카드/`STEP 1` 태그 제거, 1곡 분석과 동일한 `viewStep`('input'/'result') 분리 및 하단 접이식 엔지니어링 상세 스펙(`82,000개 벌스 학습` 등) 적용, 첫 사용자용 `? 단어 추천` 가이드 + `+ 줄 끝에 ? 넣기` 버튼 강화, 전체 `EN` 모드 및 `_suggest_words_for_bar(lang="en")` 완벽 호환 구현.
  - **v3.4 라임 엔진 정밀화 & 네이티브 스튜디오 UX 고도화 (2026-11-24 커밋 `58b7993` → `874bfc3` → `50cc7f4` → `8ea0c7a` → `d61970b` → `05c8c27` 라이브 배포 완료):**
    1. **온전 어절·구문·꼬리물기 라임 & 점수 없는 작사 코칭 (`58b7993`):** `EojeolToken`/`PhraseWindow` 기반 어절 경계 보존 및 띄어쓰기 초월·인접 마디 체인(`배를 벌건`↔`몇백억을 벌건`↔`재미를 볼 건`) 지원, 모음 설계도(`rhyme_groups`), 점수(`rhyme_score`)·부정확한 회귀 지표 제거 및 `_build_pinpoint_coaching`(`rhyme_style`, `rhyme_comment`, `upgrade_spots`)·`_SUGGESTION_BLOCKLIST` 적용.
    2. **모바일 어거지 오매칭 제거 & UI 경량화 (`874bfc3`):** 끝 기준 음절(`is_anchor` `v_sim >= 0.85`), 구문 커버리지·허약한 조사 필터, Pass A2/B 인접 마디(`i↔i+1`) 제한, Pass C 열린 어미 방어, 그룹 상한(최대 3그룹 `A~C`)으로 노이즈 차단; 프론트는 `A·B 배지` 기본 OFF, 줄바꿈 `boxDecorationBreak: 'clone'`, 미니멀 다크 칩·캡슐 없는 음절 수 표기로 모바일 시인성 개선.
    3. **BPM UI 과감 제거 & 인라인 수정·1탭 전체 복사 (`50cc7f4`):** 입력 BPM 슬라이더·결과 BPM/음절 균형 진단 카드·빈 `[? 단어추천]` 태그 및 요청 바디의 `bpm: 96`까지 제거해 라임 전용 스튜디오로 집중하고, 결과 화면 상단 `가사 복사` 1탭 클립보드 복사 및 선택 마디 `수정`→`적용`/`취소` 인라인 편집·즉시 재분석 추가 (`eslint` 0 errors, `vite build` 411ms 0 errors, 12개 라임 테스트 케이스 통과).
    4. **복합 처소 조사 분리 · 무갭 각운 · 앞+끝 모자이크 라임 고도화 (`8ea0c7a`, `rhyme_engine.py`):** 5음절 이상 붙여 쓴 처소 조사(`자본주의속에서`→`자본주의`+`속에서`)를 어절 토큰 단계(`_COMPOUND_LOCATIVE_SUFFIXES`)에서 분리하고, 하이라이트 Pass A 전용 `_score_highlight_end_pair` 및 `_extract_interline_end_span` 무갭(`gap_budget=0`)·종성 대칭 체크로 `어제의↔어지럽게해`·`자존심↔구걸하듯이/살아남던지` 억지 각운을 차단했으며, Pass B `_is_head_tail_mosaic_rhyme`(`자존심↔자본주의`) 및 Pass C `_inside_end_span_allow`(`담배`+`한대 펴`↔`반대편`, `쳐진↔늘어진`)와 6마디 이상 최대 4그룹 확장을 적용해 12종 회귀 테스트 + 20벌스(Drive 실가사 포함) 검증 완료.
    5. **받침 대칭 정밀 차단 · 파열음/한·영 이중모음 교차 · 빈 마디 구제 & 원탭 지우기 (`d61970b` → `05c8c27`):** 받침 유/무 대칭 차단으로 `도망치듯↔자취를`·`하나↔상황` 오탐을 제거하고 2음절 한국어 리콜 및 `?` 와일드카드 파싱을 안정화(`d61970b`)했으며, 이어서 파열음 종성 교차(`_PLOSIVE_CODAS`, `_codas_compatible` — `희극↔희끗`, `불빛↔규칙`), 한·영 1박 이중모음·비강세 약화모음+종성 교차(`cross_single_beat=True` — `얘기를 해↔믿을래↔middle name↔미룰래`, `바이브↔alive` 유지), 빈 마디 크로스바 구제(최대 5그룹 예외 — `다 찢어놔↔다 비워놔`), 프론트엔드 원탭 `지우기` 버튼 추가 및 모바일 헤더 축약(`가사 입력 (최대 8마디)`)을 적용함(`eslint`/`vite build` 및 홀드아웃 실곡·원슈타인·이센스 2벌스·12종 회귀 테스트 통과).

## 10. 2026-12-02 Studio Engine B v2 · Deep Coach · 라임 v3.5 · 서버 조개 보안 및 v1.3 배포 완료
- **오디오 엔진 고도화 & 인스트루멘탈 분기 (`backend/pro_dsp.py`, `backend/main.py`, `frontend/src/utils/localizeCoachingEn.js`):**
  - `pro_dsp.py` 신설로 ITU-R BS.1770 통합 음압(LUFS)·LRA·4x True Peak(dBTP)·M/S 위상 및 120Hz 이하 모노 호환성·보컬 포켓·전곡 다이내믹 구조를 CPU 실측하며, `M16_TRUE_PEAK_CLIP` / `M17_LOW_MONO_PHASE` / `M18_INSTRUMENTAL_POCKET` 모듈(총 21종 KB) 및 `is_instrumental` 자동 판별·EDM 인스트루멘탈 보정을 탑재함 (`predictCache` 키 `kkiri_predict_cache_v5_2`).
  - `monthly_chart_benchmark.json`과 `musicdata.csv` 경로를 `_HERE_DIR` 기반 절대경로로 고정해 작업 디렉터리와 무관하게 안정 로드되도록 수정함.
- **Deep Coach 36초 정밀 청음 & 0-API 6종 DAW 스위처 (`backend/deep_coach.py`, `SingleAnalyzer.jsx`, `App.css`):**
  - 실측 `studio_metering` 수치 + 36초 96kbps MP3 하이라이트를 결합해 5대 DAW(`logic`/`ableton`/`fl`/`cubase`/`free`) 동시 세팅(`daw_plugins`), `timecode_notes.action_fix`, 우선순위 `why_and_effect`를 처방하며 결과 화면에서는 추가 API 호출 없이 DAW 전환 가능.
  - Windows 환경 FFmpeg 자동 탐색(`_resolve_ffmpeg_binary`) 및 UI 3단계 순환 로딩 스피너(`.deep-coach-live-spinner`, 고정 `(약 8초)` 제거) 적용.
  - 1곡 분석 리포트 기본 탭을 `🩺 AI 사운드 닥터`로 전환하고, 상단 메인 4탭의 조개 비용 표기(`(🐚 3)`, `(🐚 10)`)를 제거해 진입 저항을 낮춤.
- **서버 사이드 조개 검증·차감 보안 강화 (`backend/main.py`, `AlbumCoverStudio.jsx`, `TitleSelector.jsx`, `App.jsx`):**
  - `/api/deep-coach`(3조개), `/api/generate-cover`(10조개), `/api/verify-title-shells` + `/api/consume-title-shells`(3조개) 모두 서버 측 Supabase JWT 인증 및 성공 후 RPC 차감으로 일원화하고, 클라이언트의 직접 `user_wallets` 수정 폴백을 제거함.
- **라임 체커 v3.5 — 16마디 풀벌스 & 데모 작사 어시스트 (`backend/rhyme_engine.py`, `RhymeChecker.jsx`, `App.jsx`):**
  - 최대 16마디(1벌스) 확장(`GROUP_LABELS` `A~J`, 8색 `RHYME_PALETTE`, 9~16마디 전용 그룹 상한·구간 필터), `~했어/~됐어` 어미 반복 1줄 참고 메모(`subtle_hint`, `top_styles`·점수 UI 비노출), 한국어 조사 보존 스마트 치환(`buildSmartSwappedLine`) + 추천 카드 내 `[바로 대입 | 어미 직접 다듬기]` 인라인 편집, 개발 환경 `127.0.0.1:7862` 선요청 제거 및 데모 작사 동반자 톤 문구 개편 완료.
- **`STUDIO UPDATE · v1.3` 배포 완료 (`.gitignore`, `frontend/src/changelogConfig.js`):**
  - `KKIRI AI - Microsoft Store package/`를 `.gitignore`에 추가, GitHub `main` 푸시(`17e6ddc` → `a6e7b6d`) 및 GitHub Actions → Hugging Face Space 동기화(`#12`) + Netlify 자동 배포 반영 완료. (Android TWA `KKIRI_AI_v1.2.0_vc5.aab` 유지, 웹/API OTA로 v1.3 기능 즉시 반영.)