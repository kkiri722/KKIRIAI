# KKIRI AI (KKIRI A&R Lab) — 프로젝트 진화 & 아키텍처 마스터 문서
> **KDT 최종 발표 및 취업 포트폴리오용 통합 기술 회고록**
> 1차 베이스라인 모델의 실패에서 출발해 데이터 정제, 듀얼 브레인 딥러닝 결합, UX 오해 해결, 풀스택/안드로이드 앱 상용화, 그리고 4탭 올인원 AI A&R 스튜디오(BM1·BM2)까지 진화한 전체 과정을 정리한 문서입니다.

---

## 📌 한눈에 보는 프로젝트 진화 요약 (5-Phase Roadmap)

| 단계 | 핵심 테마 | 기존 한계 / 직면한 문제 | 해결 전략 및 기술적 돌파구 | 달성 성과 / 구현 결과 |
| :--- | :--- | :--- | :--- | :--- |
| **1단계** | **초기 베이스라인 & 문제 발견** | 114,000곡 불균형 데이터 + 단순 4등급 분류로 인한 **가짜 정확도(68%)** 및 **설레발 판정(정밀도 20%)** | 문제 원인 진단 (클래스 불균형 0.7%, `track_id` 데이터 누수, 비음악 노이즈, 13개 수동 입력 한계) | 모델 전면 재설계 방향 도출 |
| **2단계** | **데이터 정제 & 모델 전환** | 팟캐스트·중복곡 노이즈, 느린 Random Forest(210초), 분류 모델의 점수 거품 | **73,975곡** 정예 DB 정제 + **CatBoostRegressor** & Optuna 튜닝 + 백분위 캘리브레이션 + `librosa` 45초 하이라이트 자동 추출 | **히트곡 정밀도 71.3%**, 장르별 상위 15% 정확도 **78.0%**, MP3 원클릭 분석 구현 |
| **3단계** | **듀얼 브레인 DL & UX 개선** | 수치 스펙만으론 보컬·믹싱 질감 파악 불가 / 유사도 '97.5%' 표기로 인한 **표절 검사기 오해** | **좌뇌(CatBoost 80%) + 우뇌(LAION-CLAP 48kHz 20%)** 결합 / '사운드 & 무드 레퍼런스' 리브랜딩 및 72~89.5%(최대 91.5%) 스케일 보정 | 음향·보컬 결함 진단(AI 사운드 닥터) 및 테스터 오해 해소 |
| **4단계** | **풀스택 상용화 & 앱 패키징** | 커뮤니티 기능의 높은 유지비, 수익 모델/유료 테스트 유연성 필요, 모바일 접근성 | 단곡 정밀 분석 집중 + **Supabase** Auth/출석 토큰 + `VITE_ENABLE_PAYWALL` 마스터 스위치 + **Android TWA** 패키징 | Netlify + HF Spaces 배포, `.aab`/`.apk` 빌드 및 Google Play 14일 비공개 테스트 준비 |
| **5단계** | **4탭 올인원 A&R 스튜디오** | 단곡 분석 외 타이틀곡 선정·작곡 트렌드·앨범 비주얼(자켓)까지 통합 지원 필요 | **4탭 스위처** 확장(`SingleAnalyzer`, `TitleSelector`, `TrendAnalyzer`, `AlbumCoverStudio`) + **15,824곡 차트 커버 빅데이터(TF-IDF)** & Gemini 이미지 생성 | 1인 아티스트/A&R을 위한 **작곡 → 믹싱 → 타이틀 선정 → 앨범 커버** 원스톱 플랫폼 완성 |
| **6단계** | **v2.0 과적합 검증 & 동적 Sound Doctor 채택** | 20만 곡 하이브리드 스태킹 실험(`97.3%`)에서 **Source Bias(출처 편향)** 및 데모곡 점수 인플레이션(+27~29점) 발견 | `verify_overfitting.py`로 출처별 분리 검증 후, **스코어링은 검증된 v1.0(80:20)으로 냉정하게 유지**하고 **15종 동적 AI Sound Doctor(1위 1:1 델타 & A&R/DAW 이원화)**만 선별 채택 | 과적합 착시를 사전에 차단하고, 냉정한 변별력(데모 42~45점 vs 히트곡 78~86점) + 최고 수준의 1:1 코칭 UI 완성 |
| **7단계** | **출시 전 10곡 실전 검증 & 경량화·정밀 보정** | `librosa.load` 4회 중복 병목, MP3 순간 피크로 인한 **Crest 착시(13.2dB)**, 한국어 보컬의 **k-pop 장르 쏠림**, 좌·우뇌 코멘트 모순 | **48kHz 단일 디코딩 통합** + `predictCache` 캐싱 / **99.9% 퍼센타일 Crest** 보정 / 한국어 R&B·어쿠스틱 물리 보정 / 좌·우뇌 55점 분기 & 3단계 톤 분리 | 추론 **2.6~3.0초대** 고속화, 10곡 블라인드 검증 통과 (`너라는_기억` 62.0→78.7점 회복, R&B·어쿠스틱 오분류 해소) |
| **8단계 (v3.0)** | **2단 분리 엔진(엔진 A/B) & X-Ray 시각화 통합** | 데모 열화/음압 차이로 인한 구조 평가 왜곡, 합성 130k 누수/4.2kHz LPF 스케일 붕괴 및 보이스메모 `energy_a` 과대평가 | 합성 130k·플래그 꼼수 폐기 → **순수 74k + RMS=0.18 정규화 + 4kHz 대역폭 채움률(엔트로피)** 엔진 A / 원본 파형+CLAP 엔진 B 분리 & **5-Band X-Ray 보드** | **31곡(62건) 실측 검증 통과** (최신 히트 A 평균 80.0점, 훼손 오차 `-1.3점`, 원석 게이트 & 라이브 하위 호환 100% 통합) |
| **9단계 (v1.1)** | **사전테스트 피드백 반영 · 성장 트래킹 & 아카이브** | 믹싱 수정본 재업로드 시 이전 기록 덮어쓰기·파일명 변경 시 비교 불가, 개별 곡 삭제 부재 및 뒤로가기 즉시 종료 | **하이브리드 곡 매칭(`historyGrowth.js` 제목 정규화 + BPM·Key·길이 골격)** + **20곡 통합 아카이브(마이페이지 개별 삭제)** + **스플래시 & 계층형 뒤로가기/퇴근 모달** + **GitHub CI/CD** | 수정본 전/후 점수·음압·사운드 1:1 성장 코칭 완성 및 무중단 웹·TWA 자동 배포 체계 구축 |
| **10단계 (v3.3~v3.4)** | **8.2만 벌스 AI 라임 스튜디오 & 네이티브 UX 정제** | 점수 위주 라임 평가의 한계, 어절 쪼개짐/어거지 오매칭, BPM·진단 카드 중복으로 인한 모바일 피로도 | **온전 어절·띄어쓰기 초월 구문/체인 라임 + 파열음·한·영 1박 이중모음 교차 · 빈 마디 크로스바 구제(최대 4~5그룹)** + **점수·BPM 카드 제거 & 인라인 수정·1탭 전체 복사·원탭 지우기** | 부산 사투리 8마디·억지 각운 오매칭 제거, 원슈타인·이센스 2벌스·홀드아웃 검증 통과 및 네이티브 앱급 라임 에디터 완성 |

---

## 1단계 (문제): 1차 베이스라인 모델과 치명적 문제 발견

### 1) 초기 출발점
* 스포티파이 114,000곡 데이터셋의 오디오 특성 13가지(`danceability`, `energy`, `loudness`, `valence`, `tempo`, `acousticness` 등)를 입력받아 곡의 인기도를 4등급으로 분류하는 기초 ML 모델(**Random Forest, XGBoost**)을 구축했습니다.

### 2) 실전 테스트에서 드러난 3대 치명적 문제
1. **가짜 정확도 (극심한 클래스 불균형):**
   * 전체 데이터 중 80점 이상 진짜 히트곡은 **0.7%**에 불과했습니다.
   * 모델이 모든 곡을 전부 '평범(0등급)'으로만 예측해도 정확도(Accuracy)가 **68%**로 높게 찍히는 착시 현상이 발생했습니다.
2. **설레발 판정 (정밀도 20%, 5곡 중 4곡 헛스윙):**
   * 0.7%의 소수 클래스를 맞추기 위해 클래스 가중치(`class_weight`)를 과도하게 부여하자, 반대로 아무 데모곡이나 넣어도 70~80% 히트 점수를 주는 거품이 발생했고 실제 적중률(Precision)이 **20%**까지 떨어졌습니다.
3. **비음악 노이즈 & 심각한 입력 UX 한계:**
   * 데이터셋 내부에 동일 곡이 여러 장르에 중복 수록된(`track_id` 중복) **데이터 누수(Data Leakage)**와 팟캐스트·1분 미만 효과음 노이즈가 섞여 있었습니다.
   * 또한 사용자가 `danceability`나 `valence` 같은 13개 오디오 수치를 직접 계산해서 입력해야 하는 비현실적인 UI 한계가 존재했습니다.

---

## 2단계 (데이터/모델 해결): 데이터 정제 & '냉정한 프로 A&R' 모델로의 진화

### 1) 데이터 2차 정제 파이프라인 (114,000곡 ➔ 73,975곡)
* **데이터 누수 차단 (114,000곡 ➔ 89,740곡):** `track_id` 기준 중복 곡을 완전히 제거해 학습/평가 세트 간 누수를 원천 차단했습니다.
* **상업 음악 정예화 (89,740곡 ➔ 73,975곡):** 인기도 10점 미만 데이터, 비음악 팟캐스트(`speechiness >= 0.66`), 1분 미만/10분 이상 비정상 음원을 제거하여 순수 상업 음원 **73,975곡** 정예 DB(`musicdata.csv`)를 구축했습니다.

### 2) 알고리즘 교체 & 회귀·백분위 캘리브레이션 전환
* **CatBoost 도입 및 5대 교차 파생변수 설계 (총 19개 피처):**
  * 학습이 느린 Random Forest(210초) 대신 114개 범주형 장르(`track_genre`) 처리에 강한 **CatBoost**를 도입했습니다.
  * 도메인 지식을 반영한 5대 파생변수(`party_index`, `emotional_depth`, `bright_energy`, `sound_density`, `vocal_presence`)를 추가해 총 19개 피처를 구성했습니다.
* **분류 ➔ 회귀(`CatBoostRegressor`) + 백분위 캘리브레이션:**
  * 거품 점수를 없애기 위해 **CatBoostRegressor + Optuna 하이퍼파라미터 튜닝**을 적용했습니다.
  * 장르별·글로벌 백분위 기준표(`dual_score_benchmarks.json`)를 구축해, 원시 예측값을 **장르 내 상대 백분위(Genre Score)**와 **글로벌 표준('pop' 기준, Global Score)**으로 캘리브레이션하고 장르 체급별 소프트 클리핑(Anchoring)을 적용했습니다.
  * **성능 달성:** 히트곡 판별 **정밀도 71.3%**, 장르별 상위 15% 예측 **정확도 78.0%** 달성.

### 3) MP3/WAV 원클릭 자동 분석 & 하이라이트 추출 (`librosa` DSP)
* 사용자가 음원 파일(`.mp3`, `.wav`, `.m4a`)만 올리면 백엔드(`extract_full_audio_features`)가 자동으로 오디오를 해부합니다.
* **RMS Peak Window:** 전체 곡에서 에너지가 가장 폭발하는 핵심 **45초 하이라이트 구간**을 자동 탐색하고, 15초 숏폼 바이럴 구간(`viral_hook`)과 4구간 타임라인(`timeline`)을 산출합니다.
* 업로드된 임시 음원 파일은 `finally` 블록에서 분석 직후 서버 디스크에서 **즉시 영구 파기**(`os.remove(temp_path)`)하여 저작권·보안 리스크를 차단했습니다.

---

## 3단계 (딥러닝/UX 해결): 듀얼 브레인 결합 & 사용자 오해 해결 UX

### 1) 좌뇌(ML 80%) + 우뇌(DL 20%) 듀얼 브레인 아키텍처
수치화된 스펙(좌뇌)만으로는 "보컬이 반주에 묻혔는지", "고음이 쏘는지" 같은 청각적 질감을 판단할 수 없다는 한계를 넘기 위해 **듀얼 브레인 엔진**을 구축했습니다.

* **🧠 좌뇌 (CatBoostRegressor · 가중치 80%):** 73,975곡 정형 오디오 물리 스펙 및 장르/글로벌 백분위 산출.
* **🎧 우뇌 (LAION-CLAP `laion/clap-htsat-unfused` · 가중치 20%):** 하이라이트 45초 원본 파형을 **48kHz**로 직접 청음하여 음질 점수, Zero-Latency 자동 장르 감지(`genre="auto"`), 그리고 6대 믹싱 결함(`mud_low`, `vocal_buried`, `harsh_high`, `narrow_dry`, `weak_transient`, `over_compressed`)을 진단.
* **🎛️ AI 사운드 닥터 (`generate_sound_doctor`):** 5-Band 물리 스펙트럼(`sub_pct`, `low_mud_pct`, `mid_body_pct`, `presence_pct`, `air_pct`, `crest_factor_db`)과 CLAP 결함 진단을 결합해 구체적인 Hz 단위 EQ·컴프레서 DAW 처방전을 제공합니다.

### 2) '표절 오해' 해결을 위한 UX 리브랜딩
* **문제 상황:** 초기 테스트에서 레퍼런스 유사도가 `97.5% 일치`로 표시되자, 테스터들이 *"이 서비스는 표절 검사기냐"*라고 오해하는 피드백이 발생했습니다.
* **해결책:**
  1. UI 명칭을 **'사운드 & 무드 레퍼런스'**(`find_similar_tracks`)로 변경하고, *"※ 멜로디 표절 검사가 아닌 '사운드 질감 & 물리적 스펙' 매칭입니다."* 고지문을 명시했습니다.
  2. 거리 기반 유사도 스케일을 `65.0 ~ 91.5%`(체감 대역 약 72~89.5%)로 보정하고, 단순 % 대신 `ref_specs`(**BPM · 음압 dB · 에너지 % · 그루브 %**)를 함께 표시해 음향 물리 비교임을 직관화했습니다.

---

## 4단계 (풀스택/앱 상용화): 선택과 집중, 그로스 설계 & 모바일 앱 패키징

### 1) 선택과 집중 & 하이브리드 비즈니스/그로스 설계
* 유지비가 큰 무거운 커뮤니티 기능(KKIRI Lounge)은 과감히 분리하고, 프로덕트 본질인 **A&R 정밀 분석 엔진(KKIRI AI / KKIRI A&R Lab)**에 집중했습니다.
* **인증·리워드(`supabaseClient.js`, `App.jsx`):** 비로그인 상태에서도 즉시 샘플·단곡 분석을 체험할 수 있게 열어두고, Supabase Auth(이메일/구글 로그인) 연동 시 `user_wallets` 기본 토큰(2개) 지급 및 `attendance_logs` 월간 출석 일수 자동 동기화를 구현했습니다.
* **유료화 스위치(`VITE_ENABLE_PAYWALL`):** Google Play 비공개 테스트 기간에는 무료 오픈 모드로 피드백을 수집하고, 출시 시 환경변수 전환만으로 Paywall(블러 미리보기 + PRO 업그레이드 모달)을 켤 수 있도록 마스터 스위치를 설계했습니다.

### 2) 실전 배포 인프라 & Android TWA 앱 패키징 현황
* **프론트엔드 (Netlify):** React 19 + Vite 8 기반, `vite.config.js`에 `build.sourcemap: false`를 적용해 소스 코드 노출을 방지했습니다.
* **백엔드 (Hugging Face Spaces / Docker):** Python 3.10 기반 `Dockerfile`로 FastAPI + PyTorch(CPU) + CatBoost + CLAP 모델 서빙, `ALLOWED_ORIGINS` CORS 화이트리스트(`https://kkiri-ai.netlify.app`, 로컬 개발 포트) 적용.
* **Android 앱 패키징 (`KKIRI AI - Google Play package/`):**
  * PWA(`manifest.json`, `sw.js`, 아이콘 192/512) 기반 **TWA(Trusted Web Activity)**로 패키징하여 `KKIRI AI.aab`(약 3.6MB) 및 `KKIRI AI.apk` 생성 완료.
  * `frontend/public/.well-known/assetlinks.json`(`com.kkiriai.app` 및 하위 호환 `app.netlify.kkiri_ai.twa`, SHA-256 지문 등록)과 `frontend/public/_headers`(`application/json; charset=utf-8` 헤더)로 앱 내 주소창 없는 네이티브 풀스크린 연동 완료.
  * `store_assets/`에 스토어 아이콘(512×512), 그래픽 이미지(1024×500), 스크린샷 6장(`screenshot_01~06.png`), 스토어 등록 문구(`store_listing_copy.md`)를 구비해 **Google Play 14일 비공개 테스트**를 진행·대기 중입니다.

---

## 5단계 (최신 고도화 기능): 4탭 올인원 A&R 스튜디오 확장

단곡 분석기에서 한 걸음 더 나아가, 인디 아티스트와 기획사가 **작곡 ➔ 믹싱 ➔ 타이틀곡 선정 ➔ 앨범 커버 제작**까지 한 번에 끝낼 수 있는 4탭 스튜디오로 고도화했습니다.

### 1) 월 1회 차트 자동 갱신 & 동향 API (`backend/update_monthly_chart_db.py`, `main.py`)
* `ensure_monthly_chart_fresh()`가 달(`YYYY-MM`)이 바뀔 때마다 백그라운드 스레드에서 `ytmusicapi`로 한국(KR)·글로벌(ZZ) 인기 차트 TOP 100을 자동 수집해 `monthly_chart_benchmark.json`을 갱신합니다.
* `GET /api/chart-trends`로 최신 차트 및 장르별 오디오 DNA 타겟을 제공하고, `/api/predict`에서는 최신 차트 기준점 대비 트렌드 정렬 보정(`trend_bonus`: `-2.5 ~ +2.0점`)을 반영합니다.

### 2) 4대 스튜디오 탭 구성 (`frontend/src/App.jsx`)

| 탭 번호 | 컴포넌트 | 핵심 기능 및 기술 포인트 |
| :---: | :--- | :--- |
| **1번 탭** | `SingleAnalyzer.jsx`<br>(🎧 1곡 정밀 분석 & 코칭) | • `Wavesurfer.js v8` 파형 플레이어 + 15초 숏폼 바이럴 구간 / 4구간 타임라인 클릭 점프<br>• 원클릭 샘플 데모 2종(`K-Pop 메가 히트곡`, `믹싱 보강 필요 데모`)<br>• **AI 사운드 닥터**(구간별 Hz EQ/컴프레서 처방), **레퍼런스 TOP 5 & 보컬 톤 매칭**, **오디오 DNA 5대 지표 막대**<br>• `html2canvas` 기반 SNS 공유용 고해상도 A&R 리포트 카드 PNG 저장 및 `localStorage`(`anr_studio_history`) 연동 |
| **2번 탭** | `TitleSelector.jsx`<br>(🏆 동시 비교 · 타이틀곡 선정) | • **2~10곡 다중 드래그 앤 드롭** 업로드 및 순차 분석 큐(실시간 롤링 멘트 + 잠정 1위 선두 중계)<br>• **4가지 전략 관점**(종합 밸런스 / 숏폼 바이럴 / 글로벌 차트 / 사운드 완성도) 클릭 즉시 랭킹 재계산<br>• 6대 선정 근거, 수록곡 역할 배정(타이틀·서브타이틀·선공개·수록곡) 및 추천 트랙리스트 순서 제안, 5곡 샘플 앨범 원클릭 체험 |
| **3번 탭** | `TrendAnalyzer.jsx`<br>(📈 최신노래 동향분석) | • 장르 × 컨셉 선택 기반 **작곡 시작 전 AI 설계도(Track Blueprint)**<br>• 구상 스펙 시뮬레이터 & **BPM 연동 DAW 세팅값**(사이드체인 릴리즈, 프리딜레이, 점8분 딜레이 ms) 자동 계산기<br>• 한국(KR)/글로벌(GLOBAL) 차트 TOP 히트곡 사운드 해부 및 원곡 듣기 연동 |
| **4번 탭** | `AlbumCoverStudio.jsx`<br>(🎨 AI 앨범 커버 PRO · BM2) | • 1번 탭 분석 기록(`anr_studio_history`, `anr_last_active_result`)의 오디오 DNA 자동 연동<br>• **15,824곡(21개국 9개 장르) 차트 커버 빅데이터(`cover_trends.csv`)** + **TF-IDF Lift 시그니처 컬러 3종** 추출<br>• **국내 K-차트(`kr`) vs 글로벌 21개국(`global`)** 2분할 감성 선택 카드 + **KKIRI 아틀리에 5단계 라이브 페인팅 로딩 스테퍼**<br>• **Gemini (`gemini-2.5-flash-image`)** / Replicate / OpenAI 연동 **3종 시안(차트 트렌드·감성 아트·유저 커스텀)** 동시 생성 (API 미설정·오류 시 SVG Mock 자동 대체, IP/일일 쿼터 방어)<br>• 스포티파이/멜론 모바일 플레이어 실시간 목업 + HTML5 Canvas 기반 **유통사 등록용 1:1(3000×3000 PNG)** 및 **릴스·쇼츠용 9:16(1080×1920 PNG)** 다운로드 |

---

## 🧩 6. 컴포넌트별 핵심 기술 & 엔지니어링 디테일 (기술 면접 대비)

단순 화면 구현을 넘어, 각 React 컴포넌트와 백엔드 모듈에 녹여낸 **알고리즘·UX·보안·성능 최적화 기술**의 상세 내역입니다.

### 1) `App.jsx` & `AuthModal.jsx` — 인증 보안 · 상태 보존 · 리워드 동기화
* **Non-Destructive 탭 전환 (`display: block / none`):** 4개의 스튜디오 탭을 조건부 언마운트 대신 CSS `display` 토글로 관리하여, 사용자가 다른 탭을 둘러보고 돌아와도 기존 파형 재생 위치나 다중 비교 결과가 초기화되지 않도록 상태를 보존했습니다.
* **Google Identity Services(GSI) + SHA-256 Nonce 보안 인증 (`AuthModal.jsx`):**
  * 브라우저 `window.crypto.getRandomValues`로 16바이트 랜덤 Nonce를 생성하고 `crypto.subtle.digest('SHA-256')`으로 해싱한 뒤, Google 원탭 로그인(`signInWithIdToken`)으로 검증하여 CSRF 및 토큰 재사용(Replay) 공격을 방지합니다. (모바일 TWA 웹뷰 호환을 위해 `signInWithOAuth` 폴백도 병행 지원)
* **Supabase 프로필 & 출석 자동화:** 로그인 직후 `user_wallets`(기본 토큰 2개)와 `attendance_logs`(`user_id, attend_date` 복합키 기반 1일 1회 Upsert)를 동기화해 월간 출석 일수를 집계합니다.

### 2) `SingleAnalyzer.jsx` — 파형 인터랙션 · 페이싱 UX · 클라이언트 이미지 렌더링
* **`WaveSurfer.js v8` 기반 45초/15초 구간 점프 (`seekToSecond`):** 음원의 전체 길이 대비 초(sec) 단위를 정규화(`sec / totalDuration`)하여, AI가 짚어준 **15초 바이럴 킬링파트**나 **4구간 에너지 타임라인** 카드를 클릭하는 즉시 해당 초로 파형이 점프·재생됩니다.
* **4단계 Minimum Pacing 스테퍼 (`runWithStepperPacing`):** 백엔드 추론이 빠르게 끝나거나 대기 시간이 들쭉날쭉할 때 발생하는 사용자 불안감을 줄이기 위해, `Promise.all`과 단계별 타이머(`1100ms × 3 + 2000ms`)를 결합하여 *"하이라이트 추출 → 좌뇌 스펙 분석 → 우뇌 48kHz 청음 → DAW 처방전 조립"* 과정을 시각적으로 체감하게 설계했습니다.
* **`HTML5 Canvas (1080×1350)` 인포그래픽 리포트 카드 + 오프라인 QR 코드 (`qrcode`) & 하이브리드 스토리지:** 기존 `html2canvas` 화면 캡처 방식의 팝업/깨짐 문제를 해결하기 위해, 브라우저 Offscreen Canvas로 **듀얼 스코어·4대 스펙·1위 레퍼런스·AI Sound Doctor TOP 3 요약·`https://kkiri-ai.netlify.app` QR 코드**까지 직접 그려 공유 창 없이 즉시 고화질 PNG(`KKIRI_AR_Card_*.png`)로 저장합니다. 동시에 `localStorage`(`anr_studio_history`, `anr_last_active_result`)와 Supabase `analysis_history`를 동기화해 4번 탭(앨범 커버 스튜디오)까지 오디오 DNA가 무마찰로 이어집니다.

### 3) `TitleSelector.jsx` — 순차 큐 제어 · 다목적 가중 평가식 · 역할 자동 배정
* **서버 OOM 방지를 위한 순차 분석 큐 (`Sequential Queue`):** 2~10곡을 한꺼번에 `Promise.all`로 보내면 백엔드(PyTorch CLAP + librosa) 메모리 폭주(OOM)가 발생할 수 있으므로, `for` 루프 기반 **1곡씩 순차 `fetch` 큐**로 안정성을 확보했습니다. 동시에 매 곡이 끝날 때마다 현재까지 분석된 곡 중 **잠정 1위(선두 트랙)**를 실시간 중계합니다.
* **4대 전략 관점별 다목적 가중 스코어링 (`evaluateTrackForStrategies`):**
  * **종합 밸런스(`balanced`):** `장르점수×0.42 + 글로벌×0.23 + 바이럴×0.20 + DL×0.15`
  * **숏폼 바이럴(`viral`):** `바이럴×0.42 + 그루브×0.28 + 후렴폭발력(chorusJumpScore)×0.15 + 장르×0.15` (후렴 에너지와 벌스 에너지 차이인 `Chorus - Verse` 점프 폭을 수치화)
  * **글로벌 차트(`global`):** `글로벌×0.52 + DL×0.23 + 월간트렌드×0.15 + 장르×0.10`
  * **사운드 완성도(`ready`):** `DL×0.38 + 사운드닥터 양호비율×0.32 + 상업음압(-6.8dB) 근접도×0.15 + 장르×0.15`
* **6대 다각도 비교 근거(`buildRichReasons`) & 앨범 역할 배정(`assignAlbumRole`):** 1위 곡과 나머지 수록곡 평균의 격차를 자동 계산해 6가지 설득 근거를 생성하고, 2위 이하 트랙은 메인 타이틀과의 무드 차이(`moodDiff >= 15%`), 바이럴 점수(`>= 88`), 어쿠스틱 비중(`>= 40%`), 음압 미달(`<-10dB`) 여부를 판별해 **더블 타이틀 / 숏폼 공략 / 무드 트랙 / 리빌딩 권장** 역할을 자동 배정합니다.

### 4) `TrendAnalyzer.jsx` — 실시간 차트 결합 & BPM 연동 DAW 수학 계산기
* **정적 도메인 DB + 동적 `ytmusicapi` 실시간 병합:** 7개 장르의 편곡 블루프린트·주파수 타겟(`GENRE_TREND_DB`) 위에 백엔드 `GET /api/chart-trends`에서 받아온 최신 KR/Global 차트 100곡(`liveCharts`)과 최신 DNA 타겟(`liveDnaTargets`)을 런타임에 병합(API 장애 시 내장 DB로 무중단 폴백)합니다.
* **BPM 기반 DAW 시간(ms) 자동 계산기:** 사용자가 구상 중인 BPM과 컨셉 프리셋(`CONCEPT_PRESETS`)을 조절하면 음악 이론 수식($\text{1 Beat} = \frac{60,000}{\text{BPM}}\text{ ms}$)을 기반으로 **사이드체인 릴리즈, 보컬 프리딜레이(1/32·1/64음표), 공간감 점8분 딜레이($\times 0.75$)** 값을 밀리초(ms) 단위로 실시간 산출합니다.

### 5) `AlbumCoverStudio.jsx` — 15,824곡 TF-IDF 색채 빅데이터 & Canvas 후처리
* **15,824곡 차트 커버 DB (`build_cover_trends.py`, `cover_trends.csv`):** 21개국 9개 장르의 차트 커버 이미지를 `100×100`으로 정규화해 `MEDIANCUT` 양자화(상위 3색) + HSV 명도/채도를 추출했으며, 매월 1회 백그라운드 증분 워커(`refresh_cover_trends_delta`)가 신규 진입 차트곡(최대 180곡)만 추가 분석해 최신 트렌드를 유지합니다.
* **TF-IDF Lift 기반 시그니처 컬러 추출 (`_load_cover_trends`):** 무채색($S<0.22$ 또는 $V<0.16$)을 분리한 뒤, 24개 색상 버킷에 대해 전체 평균 대비 해당 장르에서 두드러지는 특화 색상을 $\text{Score} = (p_g / p_{\text{all}})^{0.65} \times p_g^{0.35}$ 로 선별합니다.
* **국내(`kr`) vs 글로벌(`global`) 마켓 가중치 & 3종 병렬 생성:** 국내 모드는 한국 차트 가중치 `3.0`·`k-pop` `2.0`을 적용해 시그니처 컬러를 추출하며, 백엔드 `ThreadPoolExecutor(max_workers=3)`로 차트 트렌드형(A)·감성 아트워크형(B)·유저 커스텀형(C)을 병렬 생성합니다.
* **HTML5 Offscreen Canvas 고해상도 리사이징·크롭:** 서버에서 받은 `1024×1024` 이미지를 브라우저 메모리 상의 `<canvas>`에서 고화질 보간(`imageSmoothingQuality = 'high'`)하여 **유통사 등록용 `3000×3000` PNG**와, 원본을 `blur(40px) brightness(0.55)` 배경 위에 그림자 처리해 합성한 **릴스·쇼츠용 `1080×1920`(9:16) PNG**로 즉시 변환·저장합니다.

---

## 🚀 7. 6단계 진화: v2.0 Source Bias 냉정 검증 & 동적 AI Sound Doctor 선별 채택

`v2_workspace/` 격리 환경에서 정예 203,975곡 + 50개 통합 피처(물리 18 + CLAP PCA 32) RTX 4060 GPU 스태킹을 실험하고, **과적합 검증(`verify_overfitting.py`)을 통해 냉정한 엔지니어링 의사결정**을 내렸습니다.

1. **Source Bias(출처 편향) 검증 및 과적합 차단:**
   * 통합 검증셋에서는 정밀도 **97.3%**가 나왔으나, 출처별로 분리 검증한 결과 신규 추출 분포(차트 3만 vs 인디 10만)가 갈라지면서 생긴 **Source Bias 착시**였음을 확인했습니다. (실제 `Anchor` 단독 기준 v2.0 정밀도 58.3% vs **기존 v1.0 정밀도 87.1%**)
   * 실제 음원 12곡 블라인드 테스트에서도 미완성 데모곡(`Blossom` 45.1점 ➔ 74.2점, `눈부신 저 끝에서` 42.0점 ➔ 69.5점)이 과대평가되는 현상을 포착해, **과감히 스코어링은 검증된 v1.0(73,975곡 80:20)으로 유지**하고 불필요한 v2 산출물을 정리했습니다.
2. **1위 레퍼런스 1:1 델타 & 15종 모듈 동적 AI Sound Doctor 정식 채택 (`backend/main.py`, `SingleAnalyzer.jsx`):**
   * 실험에서 검증된 핵심 혁신인 **동적 AI Sound Doctor**는 프로덕션에 정식 채택했습니다.
   * 매 분석 시 가장 유사한 **1위 히트곡(`similar_tracks[0]`)과 내 음원의 음압·에너지·그루브·BPM을 1:1 대조**하고, **15종 음향·구조 진단 모듈** 중 심각도(Severity) 상위 **TOP 3를 동적 선별**합니다.
   * **이원화 UI:** 카드 상단은 **A&R 관점(대중성·멜로디 각인·15초 숏폼 바이럴·차트인 포텐셜 `+%p`)** 코멘트 박스, 하단은 **프로듀서 DAW 실전 튜닝 수치(Hz·Q·dB·ms)** 박스로 분리해 직관성과 전문성을 동시에 확보했습니다.
3. **신뢰도 문구·배치 최적화:**
   * 상단 헤더 및 결과 화면에 **"외부 마케팅·팬덤 변수를 배제한 순수 사운드 경쟁력"** 정의를 명시하고, 원클릭 샘플 데모 2종을 첫 화면 최상단으로 배치해 모바일 이탈을 방지했습니다.

---

## 🛠️ 최종 시스템 아키텍처 및 기술 스택

```text
[Client / Mobile App]
  React 19 + Vite 8 (sourcemap: false) + Wavesurfer.js + html2canvas + HTML5 Canvas
  ├─ Netlify Hosting (https://kkiri-ai.netlify.app)
  └─ Android TWA Wrapper (com.kkiriai.app · 하위 호환 app.netlify.kkiri_ai.twa / KKIRI AI.aab)
          │
          ▼  HTTPS REST API (CORS Protected)
[AI Backend Server - Hugging Face Spaces / Docker]
  FastAPI + Uvicorn (Port 7860)
  ├─ /api/predict              : Librosa 45초 하이라이트 DSP + CatBoost(80%) + LAION-CLAP 48kHz(20%)
  ├─ /api/chart-trends         : 월간 KR/Global YouTube Music 차트 & DNA 타겟
  ├─ /api/cover-trends-stats   : 15,824곡 차트 커버 TF-IDF 시그니처 컬러 통계
  └─ /api/generate-cover       : 오디오 DNA + 빅데이터 색감 + Gemini 3종 앨범 커버 생성 (Mock Fallback & Quota Guard)
          │
          ▼
[Data & Auth Layer]
  ├─ Supabase (Auth, user_wallets, attendance_logs, analysis_history)
  └─ Local Static/Auto-Updated DB: musicdata.csv (73,975곡), cover_trends.csv (15,824곡, 월간 Delta 갱신),
     best_catboost_regressor.cbm, dual_score_benchmarks.json, monthly_chart_benchmark.json
```

---

## 🎤 KDT 최종 발표 & 취업 면접 대비 핵심 Q&A 포인트

1. **Q. 왜 분류(Classification) 모델에서 회귀(Regression) + 백분위 캘리브레이션으로 바꿨나요?**
   * **A:** 80점 이상 히트곡이 0.7%뿐인 불균형 데이터에서 분류 모델은 Accuracy 착시(68%)나 과도한 가중치로 인한 Precision 하락(20%)을 일으켰습니다. 연속적인 인기도를 예측하는 `CatBoostRegressor`로 전환하고 장르별 백분위(`dual_score_benchmarks.json`)로 보정하자 **정밀도 71.3%, 장르 상위 15% 정확도 78.0%**의 변별력 있는 점수를 얻을 수 있었습니다.
2. **Q. CatBoost 외에 LAION-CLAP 딥러닝을 80:20으로 결합한 이유는 무엇인가요?**
   * **A:** BPM·음압 같은 정형 수치(좌뇌)는 구조적 밸런스를 잘 보지만, 실제 보컬의 선명도나 고음 피크·과압축 같은 음향 질감은 놓칩니다. 48kHz 오디오 파형을 직접 듣는 `LAION-CLAP`(우뇌)과 5-Band 스펙트럼 물리지표를 결합해 **6대 믹싱 결함 진단과 DAW 수치 처방전**까지 제공할 수 있었습니다.
3. **Q. 4번 탭 앨범 커버 스튜디오에서 단순 평균 색상을 쓰지 않고 TF-IDF Lift 방식을 쓴 이유는?**
   * **A:** 15,824곡의 커버를 단순 평균 내면 대부분의 장르가 검정·흰색·빨강 같은 무난한 색으로 수렴합니다. 무채색을 분리한 뒤 전체 평균 대비 해당 장르에서 유독 두드러지는 색상을 뽑는 TF-IDF Lift($(\frac{p_g}{p_{\text{all}}})^{0.65} \times p_g^{0.35}$)를 적용해 장르별 고유 시그니처 컬러를 살렸습니다.
4. **Q. 상용 서비스 관점에서 보안과 비용 방어는 어떻게 처리했나요?**
   * **A:** 업로드된 음원은 `finally` 블록에서 즉시 삭제해 저작권·스토리지 리스크를 없앴고, 프론트엔드 빌드 시 `sourcemap: false` 및 CORS 제한을 적용했습니다. 유료 이미지 생성 API 키는 백엔드 환경변수로만 격리하고 IP 시간당(5회)/서버 일일(100회) 쿼터 제한과 금칙어·실명 사전 치환 필터를 구현했습니다.

---

## 🔍 8. 7단계 진화: 출시 전 실전 음원 · 합성 대조 검증 & 정밀 튜닝

6단계 배포 직후 **실제 한국어 음원 3곡 + 자체 합성 대조 음원 5곡 + `노래샘플` 10곡**을 대상으로 출시 전 최종 블라인드 검증을 수행하여, 실제 서비스 환경에서만 드러나는 4가지 엣지 케이스를 찾아내고 해결했습니다.

### 1) 속도 병목 경량화 & 체감 대기 UX 개선
* **단일 디코딩 통합 (`extract_full_audio_features`):** 기존에 한 곡당 `librosa.load()`를 4회 중복 호출하던 구조를 **48kHz 스테레오 1회 로드 + 메모리 슬라이싱/리샘플링**으로 통합하고, 우뇌 `LAION-CLAP` 입력 구간을 핵심 30초(`y_clap_30s`)로 최적화해 첫 곡 이후 **곡당 2.6~3.0초대**로 단축했습니다.
* **클라이언트 세션 캐싱 & 워밍업 (`predictCache.js`, `SingleAnalyzer.jsx`):** 1번·2번 탭 공용 `sessionStorage` 캐시로 동일 음원 재분석을 0초화하고, 앱 진입 시 백그라운드 워밍업 핑 + 4초 이상 지연 시에만 첫 분석 안내 배너가 뜨도록 개선했습니다.

### 2) 실전 3곡 & 합성 5곡 대조 검증에서 발견·해결한 3대 정밀 이슈
1. **MP3 순간 드럼 피크로 인한 `Crest Factor` 착시 해결:**
   * `np.max(np.abs(y))` 단일 샘플 피크 측정 시 짧은 드럼 어택 때문에 상업 K-Pop 곡(`너라는_기억.mp3`)조차 `Crest 13.2dB`로 측정되어 과도한 페널티(`62.0점`)를 받는 현상을 확인했습니다.
   * **해결:** 상위 99.9% 퍼센타일(`np.percentile(np.abs(y), 99.9)`) 피크 측정으로 스파이크 노이즈를 제거해 `10.5dB`로 정상 계측되며 **62.0점 → 78.7점**으로 제 점수를 회복했습니다.
2. **한국어 보컬 곡의 `k-pop` 편향 해소 (합성 5곡 대조 실험):**
   * 영어·연주 기반 합성 5곡(`acoustic`, `edm`, `r-n-b`, `pop`)은 정상 분류되었으나, 실제 한국어 보컬이 들어가면 어쿠스틱 발라드·로파이 R&B까지 `k-pop`으로 쏠리는 CLAP 텍스트 인코더 편향을 규명했습니다.
   * **해결:** 저역 점유율·템포·어쿠스틱 비율 기반 물리 보정 조건을 현실화하여 `삼켜버린_혼잣말`(`k-pop` → **`r-n-b`**), `완벽하지_않은_고백`(`k-pop` → **`acoustic`**)으로 정확히 분류되고 레퍼런스 오매칭을 해결했습니다.
3. **좌·우뇌 코멘트 모순 제거 & 사운드 닥터 3단계 톤 분리:**
   * 좌뇌가 데모(`55점 미만`)로 판정했는데 우뇌(`65점+`)가 *"상업 차트급 해상도"*라고 출력하던 모순을 `ml_genre_score < 55.0 and dl_score >= 65.0` 분기문으로 통합했습니다.
   * 사운드 닥터의 억지 3개 채우기(`while` 루프)를 제거하고, 심각도 구간별 **`CRITICAL(18+)` · `HIGH(10+)` · `💡 디테일 튜닝(2.5~9.9)` · `합격(CHART READY)`** 3단계 톤으로 분리해 변별력과 사용자 수용성을 동시에 확보했습니다.

### 3) 최종 10곡 블라인드 검증 요약 (`노래샘플` 히트곡 5 + 데모 5)
* **상업 히트곡:** `주문 MIROTIC (86.0)` · `Lil Wayne - Love Me (84.1)` · `The Weeknd - Blinding Lights (79.0)` · `BTS - DYNAMITE (78.5)`
* **원석/데모곡:** `완벽하지_않은_고백 (46.9, acoustic)` · `눈부신 저 끝에서 (47.1)` · `Blossom (49.4)` · `삼켜버린_혼잣말 (64.0, r-n-b)`
* **플레이어 UX 버그 수정:** 곡 전환 시 이전 곡 재생 시간(`2:57 / 2:29`)이 남던 `currentTime`/`duration` 미초기화 버그를 수정 완료했습니다.

---

## 🔬 9. 8단계 진화 (v3.0): 2단 분리 엔진(엔진 A/B) 구축 · 과적합 반증 & X-Ray 시각화 통합

`v3_workspace/` 격리 환경에서 **서버 추가 부담 0%(기존 `librosa` + `LAION-CLAP`만 재사용)** 원칙으로 작곡/구조(엔진 A)와 믹싱/음질(엔진 B)을 분리하는 v3.0 파이프라인을 설계·검증하고, 여러 차례의 냉정한 반증 테스트를 거쳐 정공법으로 라이브 통합을 완료했습니다.

### 1) 격리 실험 중 발견한 3대 데이터 사이언스 함정과 정공법 해결 과정
1. **합성 데이터/타겟 누수(`anc_pct`) 및 역보정 플래그(`is_degraded_demo`) 폐기:**
   * 초기 `step1~step3` 실험에서 `Anchor(74k)` 단독 $R^2=0.980$이라는 비정상 수치가 나와 코드를 역추적한 결과, `popularity`가 섞인 `anc_pct`가 입력 피처(`chorus_jump_delta`)로 들어간 **Target Leakage**와 `is_degraded_demo` 플래그 역보정으로 인한 **+9점 역설**을 적발했습니다.
   * **결단:** 인위적인 `130k` 합성 데이터와 모든 플래그 조건문을 완전히 폐기하고, 이미 성능이 입증된 순수 `Anchor(73,975곡)` v1.0 모델($R^2=0.6868$, Spearman $\rho=0.8289$, Precision $85.7\%$) 스케일을 보존하는 정공법으로 선회했습니다.
2. **`4.2kHz LPF` 폐기 → `RMS=0.18` 정규화 & 4kHz 대역폭 채움률(엔트로피) 도입:**
   * `4.2kHz LPF`로 고역을 잘라내자 K-Pop 히트곡의 `energy`가 깎여 60점대로 추락하는 스케일 붕괴가 발생했고, 반대로 단순 `RMS=0.18` 증폭만 적용하자 단선율 보이스메모(`0.861`)까지 `energy_a`가 획일화되는 문제가 드러났습니다.
   * **해결:** 주파수를 자르지 않고 파형 볼륨만 `RMS=0.18`로 정규화한 뒤, **40~4000Hz 4개 서브밴드의 스펙트럼 엔트로피(대역폭 채움률) + 서브베이스(40~160Hz) 밀도 + 온셋 밀도**로 `energy_a`를 계산하고, 엔진 A 입력 시 `loudness`를 장르 표준 상업 음압으로 고정 치환해 **볼륨·고역 손실 불변성**과 **풀편성 vs 단선율 변별력**을 동시에 확보했습니다.
3. **무차원 `liveness` CV & 98 클리핑 해제:**
   * `liveness`를 `np.std(rms) / mean(rms)` 변동계수(CV)로 교체해 고음압 마스터의 역전 현상을 제거하고, `drop_jump_db`를 `20 * log10(chorus_rms / verse_rms)` 상대 데시벨 낙차로 계산했습니다.

### 2) 31곡(원본 vs `6kHz LPF + -6.5dB + 노이즈` 훼손본 = 62건) 확장 블라인드 검증 성과
* **A_최신히트 (13곡 — `Supernova`, `APT.`, `Espresso`, `How Sweet`, `DYNAMITE` 등):** 원본 A 평균 **`80.0점`** / 훼손 A **`78.7점`** (방어 오차 **`-1.3점`**) | 원본 B **`90.5점`** → 훼손 B **`65.5점`** (**`-24.9점` 감점**)
* **B_AI트랙 (2곡 — `이 악물고 버텨내`, `삼켜버린_혼잣말`):** 원본 A **`85.0점`** / 훼손 A **`84.2점`** (`-0.7점`) | 원본 B **`63.0점`** (`💎 다이아몬드 원석` 완벽 포착)
* **C_실제데모 (4곡) & D_비차트습작 (12곡):** 원본 A **`67.7 ~ 68.8점`** (`Voice Memo Acoustic` 42.5점, `Ukulele` 40.2점, `완벽하지_않은_고백` 44.3점) / 훼손 방어 오차 **`-0.2 ~ -1.4점`**

### 3) 라이브 통합 & X-Ray UI/5-Band 비교 보드 (`backend/main.py`, `SingleAnalyzer.jsx`)
* **스마트 원석 게이트 & 하위 호환성 100%:** `엔진 A >= 75` & `엔진 B < 70`인 트랙은 종합 점수(`genre_score`)를 `65~74.5점`대로 밸런싱해 원석의 작곡 잠재력은 칭찬하되 상업 마스터링 필요성을 정직하게 반영했습니다. 기존 API 키(`dual_scores`, `dual_brain.left_brain_ml/right_brain_dl`, `extracted_features`, `feedback`)는 100% 유지했습니다.

---

## 🎨 10. 9단계 진화 (v3.1): 미니멀 스튜디오 UX 개편 · O(1) KKIRI 1:1 코칭 챗봇 · 안정성 강화

### 1) 프론트엔드 가시성 & 온디맨드 UX 대개편 (`SingleAnalyzer.jsx`, `TrendAnalyzer.jsx`, `App.jsx`, `App.css`)
* **1번 탭 업로드 라운지 미니멀화:** 상단 데모 샘플 2종과 3칸 `genre-benchmark-card`를 제거해 1줄 가이드 캡션(`.genre-spec-caption`)으로 슬림화하고, 파일 선택 시 `.lounge-dropzone.has-file` 카드 내부에 Wavesurfer 미리듣기 파형과 재생 버튼을 일체화했습니다.
* **로딩 스테퍼 무정지 UX:** 4단계 스테퍼(`runWithStepperPacing`)가 2.2초 간격으로 순환 반복되도록 개선하고 `.loading-step-fill`에 연속 흐름 Shimmer 애니메이션을 적용했습니다.
* **결과 카드 & 레퍼런스 문구 직관화:** 상단 판정 카드에서 `엔진 A/B` 용어와 중복 부연설명을 제거해 **작곡·편곡 구조 / 믹싱·사운드 완성도** 핵심 근거 수치만 노출하고, `"1위 레퍼런스"` 표현을 `"여러분의 곡과 가장 근접한 히트곡"`으로 통일했습니다.
* **KKIRI AI PRODUCER 원클릭 통합 코칭 룸:** `/icon-192.png` 클로즈업 네온 블렌딩 아바타(`.kkiri-holo-avatar`)를 적용하고, 기존 5-Band X-Ray 및 상단 중복 아코디언을 제거하여 **강점·팁·보완 진단 칩 클릭 한 번으로 내 DAW(`Logic Pro`, `Cubase`, `Ableton`, `FL Studio`, `무료 플러그인`) 기준 실전 노브 수치를 처방받는 스마트 포커스 챗봇**을 구현했습니다.
* **3번 탭(`TrendAnalyzer.jsx`) 온디맨드 큐레이션 개편:** 복잡한 슬라이더 시뮬레이터와 컨셉 4버튼을 제거하고, `/icon-192.png` 큐레이터 배너 + 7개 장르 알약 + 3대 주제 선택 카드(`요즘 {장르} 설계도` / `차트 TOP 5 사운드 해부` / `BPM 맞춤 DAW 계산기`)로 재구성했습니다.
* **업데이트 안내 팝업 갱신 (`changelogConfig.js`) & 상단 Dual-Brain 배너 제거 (`App.jsx`)**.

### 2) O(1) 사전 지식 뱅크 & 백엔드 연동 (`build_doctor_kb.py`, `doctor_qa_kb.json`, `main.py`)
* **외부 API 0% · 정적 KB (`doctor_qa_kb.json`, 44.8 KB):** 10개 장르 벤치마크, 21종 결함 모듈(`M01~M15` + CLAP 6종) 및 5종 DAW 동적 템플릿, A&R 플레이북 4종, 4루트+16노드 `decision_tree`를 구축했습니다.
* **`/api/predict` 확장 (`build_doctor_qa_context`):** 서버 시작 시 `DOCTOR_KB`를 메모리에 1회 캐싱하고, 기존 응답 필드를 100% 보존한 채 `doctor_qa_context`(`spotlight_issue`, `variables`, `matched_defects`, `ar_strategy`, `decision_tree`)를 추가했습니다.

### 3) 실서비스 로그 기반 안정성·보안 패치 (`App.jsx`, `SingleAnalyzer.jsx`)
* **대용량 WAV `413` 에러 방어:** `handleFileChange`에서 25MB 초과 파일을 사전 차단하고, `handleAnalyze`에서 `res.status === 413` 전용 안내 메시지를 분기 처리했습니다.
* **Supabase RPC & 중복 조회 방지:** `syncedUserIdRef`로 로그인·새로고침 시 `user_wallets`/`attendance_logs` 0.1초 간격 중복 호출을 차단하고, `claim_daily_shell_reward`의 `date = text` (`42883`) 오류 해결용 `::date` 캐스팅 SQL을 정비했습니다.
* **UI 업그레이드:** 상단 카드를 `🎼 엔진 A (작곡·편곡 포텐셜)` / `🎛️ 엔진 B (믹싱·사운드 완성도)` + `🔬 X-Ray 진단 뱃지`로 개편하고, AI 사운드 닥터 최상단에 **🔬 5-Band 주파수 X-Ray 비교 보드**를 추가했습니다 (`npm run lint`, `npm run build`, `FastAPI TestClient` 3곡 통합 테스트 통과).

---

## 🌐 11. 10단계 진화 (v3.2): 다크 네온 탈(脫)이모지 디자인 · 비음악 게이트 · 네이티브 앱 UX · 글로벌 한/영 스튜디오 로컬라이징

2026-11-18 작업으로 프로덕션 배포(Netlify · Hugging Face Spaces · Android TWA) 직전 UI 완성도, 비음악 입력 방어, 고객지원 UX, 글로벌 다국어 지원을 한 번에 통합 완료했습니다.

### 1) 다크 네온 스튜디오 탈(脫)이모지 타이포그래피 정립 (`SingleAnalyzer.jsx`, `TitleSelector.jsx`, `TrendAnalyzer.jsx`, `AlbumCoverStudio.jsx`)
* 브랜드 고유 재화인 조개(`🐚`), 1곡 종합 판정 배지(`🔥`/`✨`/`🛠️`), 타이틀 선정 1위 배지(`🏆`) 단 1곳만 유지하고 섹션 제목·버튼·서브타이틀의 장식용 컬러 이모지를 전면 제거했습니다.
* `●`(초록 네온 도트), `✓`, `▶`, `←`, `▾` 등 단색 텍스트 기호와 네온 컬러 포인트 중심으로 다크 네온 스튜디오 가독성을 통일했습니다.

### 2) 비음악 감지 게이트 (Non-Music Gate) 백엔드·프론트엔드 연동 (`backend/main.py`, `SingleAnalyzer.jsx`)
* **`backend/main.py` (`run_clap_and_genre_brain`, `/api/predict`):**
  * CLAP 추론 텍스트에 `"human phone call conversation, spoken voice memo or everyday talking without musical instruments"` 프롬프트를 추가하고, 저역 에너지(`sub_pct + low_mud_pct < 18.0`) / 리듬 규칙성(`danceability < 0.48`) / 발화·악기 물리 피처(`speechiness >= 0.36`, `instrumentalness < 0.02`, `sub_pct + low_mud_pct < 15.0`, `danceability < 0.45`) 기반 비음악 판정을 구현했습니다.
  * 808 베이스·드럼 비트가 뚜렷한 힙합/랩(`sub_pct + low_mud_pct >= 22.0` 또는 `danceability >= 0.55`) 및 어쿠스틱 반주 곡은 `is_protected_music` 보호 조건으로 오판을 차단했습니다.
* **`SingleAnalyzer.jsx`:** `/api/predict`가 `status === 'non_music'` 응답 시 알림(`alert`) 대신 업로드 화면 상단에 `/icon-192.png` 홀로그램 마스코트 안내 카드와 `[다른 음악 파일 선택하기]` 원클릭 파일 재선택 버튼을 렌더링합니다.

### 3) 상단 헤더 심플화 & [마이페이지 / 고객지원] 3단 인모달 뷰 (`App.jsx`, `App.css`)
* **헤더 미니멀화:** 로그인 시 `[KR | EN]` + `[마이페이지 · 🐚 N]` + `[로그아웃]`, 비로그인 시 `[KR | EN]` + `[고객지원 · 새소식]` + `[로그인 / 가입]` 2개 버튼 구조로 슬림화하고 새소식(`WhatsNewModal`) 다시보기는 모달 상단 미니 배너로 이동했습니다.
* **3단 인모달 뷰 (`myPageView`: `'home'` | `'faq'` | `'guide'`):**
  * `[자주 묻는 질문]`: 미발매 음원 즉시 삭제(`os.remove`), 75:25 점수 기준 및 `'💎 다이아몬드 원석'` 보호 판정, 25MB/파일 포맷·비음악 필터링, 믹싱 수정 재업로드 점수 반영, 🐚 조개 토큰 적립·사용처 **핵심 Q&A 5선 아코디언** + `[⬅ 뒤로가기]` 제공.
  * `[이용 가이드]`: **STEP 1~4(단곡 정밀 분석 & 1:1 코칭 · 다중 타이틀 선정 · 최신 동향 & BPM 계산기 · AI 앨범 커버)** 단계별 카드 및 각 탭 바로가기(`[이동 →]`) 제공.
  * `[1:1 오픈카카오톡 문의하기]` (`https://open.kakao.com/me/kkiriai`): 클릭 시 닉네임·보유 조개·최근 분석 곡·접속 기기 진단 정보를 클립보드에 자동 복사한 뒤 1:1 채팅방을 엽니다.

### 4) 모바일 네이티브 앱(TWA) 조작감 완성 (`App.jsx`, `App.css`)
* **반응형 네비게이션:** 데스크탑(`769px` 이상)은 상단 4탭 스위처를 유지하고, 모바일(`768px` 이하)은 상단 탭을 숨긴 뒤 화면 최하단 고정 바(`.mobile-bottom-nav` · `env(safe-area-inset-bottom)` 대응)에 단색 인라인 SVG 아이콘과 탭별 시그니처 네온 액티브 컬러를 적용했습니다.
* **Android 물리 뒤로가기 방어:** `myPageOpen`, `authModalOpen`, `whatsNewOpen` 모달 오픈 시 `window.history.pushState` 및 `popstate` 리스너를 연동해 뒤로가기 키 입력 시 앱 종료 대신 열린 모달만 닫히도록 처리했습니다.

### 5) 글로벌 한/영 자동 감지 & 영미권 프로듀서/A&R 스튜디오 로컬라이징 (`frontend/src/utils/i18n.js`, 전 컴포넌트)
* `getInitialLang()`으로 `localStorage('kkiri_lang')` 우선 확인 후 미설정 시 `navigator.language` 기반 한국어(`ko`)/영어(`en`)를 자동 결정하며, 헤더 `[KR | EN]` 세그먼트 토글 클릭 시 즉시 전환 및 영구 저장됩니다.
* 4개 스튜디오 탭(`SingleAnalyzer.jsx`, `TitleSelector.jsx`, `TrendAnalyzer.jsx`, `AlbumCoverStudio.jsx`), `KKIRI 1:1 코칭 챗봇`(`buildKkiriCoachNode`), Canvas 기반 **A&R 리포트 카드 PNG**(`handleDownloadReportCard` 및 하단 QR 배너), 마이페이지 FAQ/가이드까지 직역체를 배제한 영미권 프로듀서/A&R 스튜디오 용어로 로컬라이징했습니다.
* ESLint(`npm --prefix frontend run lint`, `eslint-plugin-react-hooks` `react-hooks/refs` 수정 포함) 및 Vite 프로덕션 빌드(`npm --prefix frontend run build`) 모두 에러 0개로 검증 완료했습니다.

---

## 📈 12. 11단계 진화 (UPDATE v1.1): 사전테스트 1차 피드백 반영 — 하이브리드 성장 트래킹 · 20곡 아카이브 관리 · 네이티브 스플래시/뒤로가기 & CI/CD 자동화

2026-11-21 Google Play 비공개 테스트 3일차 피드백을 반영해, **수정본 성장 비교(히스토리 트래킹) · 마이페이지 곡 관리 · 네이티브 부팅 스플래시/뒤로가기 · GitHub 무중단 자동 배포 파이프라인**을 구축했습니다.

### 1) 하이브리드 히스토리 성장 트래킹 (`frontend/src/utils/historyGrowth.js`, `SingleAnalyzer.jsx`)
* **버전 누적 보존 확장 (6곡 덮어쓰기 → 최대 20곡):** 기존에는 같은 파일명으로 재업로드하면 이전 기록을 덮어쓰고 최대 6건만 유지했으나, `MAX_HISTORY_ITEMS = 20`으로 확장해 `v1`·`v2`·믹싱 수정본을 모두 보존하도록 개편했습니다. (10초 이내 동일 파일명·동일 점수 중복 저장만 방어)
* **파일명 + 오디오 불변 골격(Musical Skeleton) 2중 매칭:**
  * `normalizeTrackStem`: 확장자와 `_v1`, `_mix`, `_master`, `_수정`, `_최종`, `(2)` 및 날짜 꼬리표를 정규식으로 제거해 순수 곡 제목(`여름밤_데모1.mp3` ≡ `여름밤_믹스수정_최종(2).wav` → `여름밤`)을 추출합니다.
  * `findBestPreviousMatch`: 제목 정규화 매칭(`title_and_dna`)뿐만 아니라 파일명을 완전히 바꾼 경우(`track03.mp3` → `Midnight_Drive.wav`)에도 **BPM(`±1.5`, 더블/하프타임 허용) · 조성/나란한조(Key/Mode) · 곡 길이(`±4.5s`)** 골격 일치 여부(`audio_dna`)로 이전 버전을 자동 연결합니다.
  * 시간순 역방향 오매칭 방지: 히스토리에서 과거 버전(`v2`)을 열었을 때 미래 버전(`v3`)이 아니라 그보다 이전 버전(`v1`)과 비교하도록 후보 풀을 `historyList.slice(idx + 1)`로 제한했습니다.
* **성장 비교 카드 & 수동 안전장치:**
  * 결과 화면 상단에 종합 점수 변화(`prev → cur`, `▲+점수`), 4대 지표 델타(**작곡·편곡 / 사운드 완성도 / 평균 음압 / 트랙 에너지**), KKIRI 맞춤 한 줄 코멘트(`buildGrowthComparison`)를 렌더링합니다.
  * 비교 대상 변경·해제 드롭다운과 `[🔄 수정본 비교]` 대기 배너(`pinnedCompareEntryId`)를 제공해 사용자가 원하면 언제든 임의의 두 버전을 1:1 대조할 수 있습니다.

### 2) 마이페이지 「내 분석 곡 관리」 아카이브 탭 (`App.jsx`, `SingleAnalyzer.jsx`)
* **상태 일원화 (`App.jsx` ↔ `SingleAnalyzer.jsx`):** 1번 탭과 마이페이지가 동일한 20곡 히스토리(`localStorage('anr_studio_history')` + Supabase `analysis_history` `cloudId`)를 공유하도록 상태를 상위 `App.jsx`로 승격했습니다.
* **개별 삭제 & 2단계 일괄 정리 (`myPageView === 'tracks'`):**
  * 1번 탭 하단은 최신 5곡 + `전체 관리 (N/20) →` 바로가기로 슬림하게 유지하고, 마이페이지 내 곡 관리 뷰에서 **리포트 열기 · 🔄 수정본 비교 · 개별 곡 선택 삭제(`cloudId` 연동 DB 동시 삭제) · 실수 방지 2단계 전체 비우기**를 지원합니다.

### 3) 모바일 네이티브 스플래시 & 단일 가드 스마트 뒤로가기 (`App.jsx`, `WhatsNewModal.jsx`, `changelogConfig.js`, `App.css`)
* **세션 1회 부팅 스플래시 (`.kkiri-boot-splash`):** 앱 첫 진입 시 약 1.28초간 KKIRI 네온 아바타와 이퀄라이저 애니메이션을 노출하며 백엔드 슬립 워밍업 핑을 동시에 발송합니다. `WhatsNewModal`은 `suspendAutoOpen` prop으로 스플래시가 끝난 직후에만 뜨도록 충돌을 방지했습니다.
* **단일 히스토리 가드(`kkiriGuard`) 기반 계층형 뒤로가기 & KKIRI 퇴근 모달:**
  * 모달마다 `pushState`가 쌓이던 기존 방식을 단일 루트 가드 엔트리(`armHistoryGuard`, `pointerdown` 제스처 재무장 포함)로 통합했습니다.
  * 안드로이드 뒤로가기 시 **모달 서브뷰(`tracks`/`faq`/`guide`) → 모달 닫기 → 결과 화면에서 업로드 라운지 복귀 → 타 탭에서 1번 탭 복귀 → 루트에서 KKIRI 퇴근 확인 모달**(*"프로듀서님, 벌써 스튜디오 퇴근하시나요? 🎧 ... [조금 더 작업할래요] / [네, 퇴근할게요]"*) 순서로 네이티브하게 동작합니다.
* **탈(脫)이모지 업데이트 안내 v1.1 (`changelogConfig.js`, `WhatsNewModal.jsx`):** `UPDATE v1.1 · 2026.11` 3카드(`01 · 성장 트래킹`, `02 · 마이페이지 · 20곡 확장`, `03 · 모바일 최적화`)로 간결하게 재편했습니다.

### 4) GitHub 기반 무중단 CI/CD 자동 배포 파이프라인 완성
* **GitHub (`kkiri722/KKIRIAI`, Private) ↔ Netlify (`kkiri-ai`):** `main` 브랜치 푸시 시 `frontend/`를 자동 빌드·배포하여 Google Play TWA 앱(`.aab` 재심사 없이)에 즉시 반영됩니다.
* **GitHub Actions (`sync-hf.yml`) ↔ Hugging Face Space (`KKIRI722/kkiri722-hit-backend`):** `backend/**` 변경 푸시 시 `HF_TOKEN` 시크릿을 이용해 HF Space의 `README.md`/`.gitattributes`를 보존한 채 백엔드 소스를 자동 동기화·재빌드합니다.
* **Android TWA (`com.kkiriai.app`) 디지털 애셋 링크 & 헤더 정식 검증 (`frontend/public/.well-known/assetlinks.json`, `frontend/public/_headers`):** Google Play Console의 Play 앱 서명 SHA-256 3종(`3A:FE:...` 현행, `10:91:...` 양자 내성 베타, `7D:E7:...` 이전 서명 키)과 업로드 키(`BC:DA:...`)를 `assetlinks.json`에 등록하고 `_headers`에 `Content-Type: application/json; charset=utf-8` 및 `Cache-Control: public, max-age=300`을 명시하여, 크롬 상단 주소창 완전 제거 및 Play Console 딥 링크 도메인 검증(**`모든 링크 작동 중` · `도메인 소유권이 확인됨`**)을 통과했습니다.

---

## 🎤 13. 12단계 진화 (v3.3): 10,000곡 한·영 힙합 학습 AI 라임 & 플로우 체커 (`RhymeChecker`) · 4탭 워크플로우 재편

2026-11-23 독립 실험실(`rhyme_workspace/`)에서 1만 곡 힙합 코퍼스 기반 한·영 통합 음운 엔진과 CatBoost GPU 모델을 학습·감사한 뒤 라이브 스튜디오에 통합했습니다.

### 1) 10,000곡 데이터 수집 · 음운 엔진 · Stem-First 하드 패널티 (`rhyme_workspace/`)
* **85:15 코퍼스 구축 (`step1_collect_tracks.py`, `step2_fetch_lyrics.py`):** 한국 힙합 85%(8,500곡 · 453명) + 미국 라임 장인 15%(1,500곡 · 116명) 10,000곡 메타데이터 중 `7,127곡`의 정제 가사를 확보했습니다(원시 가사는 `.gitignore`로 로컬 격리).
* **한·영 통합 G2P & Stem-First Rhyme Rule (`phonetics_kr_en.py`, `backend/rhyme_engine.py`):** 한국어 7대 음운 변동(연음·구개음화·ㅎ탈락/축약·7대표음·비음화·유음화·경음화)과 영어 CMU ARPAbet(`cmudict` + 규칙 폴백)을 56개 공통 모음·종성 음소 공간으로 통합했습니다.
* **어미 반복 및 자기 반복 차단:** `~했어 / ~됐어 / ~거야 / ~잖아` 등 문법 꼬리표만 겹치고 앞선 어간 모음이 불일치하면 `0.0` 처리 후 `cliche_ending_echo_rate`를 부과하며(`공부했어 ↔ 준비됐어` `0.0`), 실질 어간이 맞물릴 때(`자격이 됐어 ↔ 가격이 세서` `0.972`, `바이브 ↔ alive` `0.926`)만 다음절 라임으로 인정합니다.

### 2) RTX 4060 GPU 학습 & 과적합·누수 정밀 감사 (`step3_train_gpu_models.py`, `step3_overfit_audit.py`)
* **32차원 음운 임베딩 (`phoneme_embeddings_32d.json`):** 165,561개 실제 라임 쌍 공출현 PPMI + 조음 사전지식 SVD 압축(비음 `[ㄴ/ㅁ/ㅇ]` 코사인 유사도 `0.69~0.76` 자가 학습).
* **마디 수 누수(`n_lines`) 제거 & 정규화 (`L2=5.0, Bernoulli subsample=0.85`):** 초기 검증에서 발견된 8마디 산문/어미반복 점수 상승 편향을 `n_lines` 제거와 4~8마디 가변 네거티브(`1:1:1` 균형)로 교정했습니다(`cliche 4마디 8.53 vs 8마디 10.36`, 차이 `1.83점`).
* **정량 검증(Holdout `1,069곡` · `12,402행`):** 회귀 `R² = 0.9839` (`RMSE 3.3023`, `MAE 1.8381`, `Spearman 0.9875`), 2x2 혼동행렬 `Accuracy 0.9964` (`F1 0.9971`, `ROC-AUC 0.9990`), 3x3 등급 혼동행렬 `Accuracy 0.9792` (`Macro F1 0.9775`), **5-Fold 아티스트 분리 CV** `R² = 0.9835 ± 0.0009`, **KR→US Zero-Shot** `R² = 0.9895` (`AUC 0.9995`), `cliche_neg` `30점 미만 100.0%` 방어.

### 3) 라이브 API & 뮤지션 4탭 재편 (`backend/main.py`, `RhymeChecker.jsx`, `App.jsx`, `App.css`)
* **백엔드 추론 (`backend/rhyme_engine.py`, `backend/rhyme_models/` ~2.5MB):** `POST /api/analyze-rhyme` (`/api/check-rhyme`)에서 상위 8마디 절단(`truncated_over_8`), `?` 와일드카드 감지, 라임 그룹 형광펜 스팬, 마디별 음절 수, 익명 사전 기반 원클릭 3~5단어 추천, BPM 하프타임 보정 기반 초당 음절 포켓 진단을 반환합니다.
* **프론트엔드 UI 개편 (`RhymeChecker.jsx`, `App.jsx`):**
  * 4탭 구조를 **`1곡 분석 → 라임 체커 → 타이틀 선정 → 앨범 커버`**로 재편하고, 기존 `TrendAnalyzer`는 마이페이지 내부 `KKIRI TREND LAB` 배너 및 전용 서브뷰(`← 뒤로가기` 지원)로 이전했습니다.
  * `RhymeChecker.jsx`에 `X / 8마디` 카운터, 8줄 초과 시 상위 8마디 자동 활성화 배너, `anr_studio_history` BPM·장르 자동 연동 드롭다운(가사 단독 분석 병행), `?`/약점 마디 원클릭 단어 치환·되돌리기를 구현했습니다.

---

### Milestone 13. 사람 순위 vs 모델 점수 블라인드 Spearman 검증 및 음운·보정 고도화 (2026-11-24)
* **초기 45벌스 블라인드 검증 (`N=45`, 15 상 / 15 중 / 15 하) 문제 진단**:
  * 초기 엔진 기준 **Spearman $\rho = 0.7143$ ($p = 3.584\times 10^{-8}$)**, `HIGH 74.04 / MID 61.17 / LOW 43.73`이 측정되었으며, 3건의 실제 음운·보정 결함을 발견했습니다:
    1) **문법꼬리 브릿지 누수**: `~했어/~습니다/~었어/~있어` 등 꼬리 어미 뒤 불일치 어간을 건너뛰고 원거리 모음 우연 일치에 가산점을 주던 결함(`~더라구요/~은데요/~었었어/~웠었어` 및 `안/못` 부정 반복 추가 보완).
    2) **영어 이중모음 분해 과대평가**: 단음절 영어 라임(`night/fight`)이 이중모음 분해(`A+I`)로 다음절 점수(`97.6`)를 받던 현상 → 단일 영어 비교에선 이중모음 1음절 유지, 한·영 교차(`Cross-Lingual`) 시에만 2핵 분해 적용 및 `-in'` 축약·비강세 종성 일치 가드 추가.
    3) **한국어 모자이크 라임 기각 및 보정**: `any_tail` 차단을 `one_tail` 모자이크 승격(`eff_stem`)으로 개선하고, 1음절 단타 상한 캡(`0.46/0.56`), `KR_NOUN_EXCEPTIONS_2SYL`(`백지` 등) 보호, 마디 쌍 탐색 범위 `i+4` 확장 및 7모음 무작위 바이그램 노이즈 차감 타겟 재학습 적용.
* **RTX 4060 GPU 재학습 및 과적합 감사 (`7,127곡 / 82,737행`)**:
  * Holdout `R² = 0.9958 (RMSE=1.7547, MAE=1.2255, Spearman=0.9889)`, 5-Fold Artist-Disjoint CV `R² = 0.995 ± 0.0005`, KR→US Zero-Shot `R² = 0.9959 (AUC=0.9998)`, `3x3` Holdout Acc `98.08%`, `4 vs 8` 길이 불변성(`cliche 6.7 vs 10.72`, `prose 15.55 vs 16.61`) 감사 통과.
* **최종 블라인드 Spearman 상관계수 검증 결과 (`rhyme_workspace/step4_human_blind_spearman.py`)**:
  * **사전 고정 45벌스(동일 셋 전·후 비교)**: Spearman $\rho = 0.7143 \rightarrow \mathbf{0.8397}$ ($p = 5.669\times 10^{-13}$), Pearson $r = 0.8381$, Kendall $\tau = 0.6801$, 등급 평균 `HIGH 73.78 / MID 49.56 / LOW 26.92`, 3등급(`상/중/하`) 정확도 `82.22%` (`Macro F1 = 0.8231`).
  * **독립 미학습 30벌스 신규 블라인드 셋 (`10 상 / 10 중 / 10 하`)**: Spearman $\rho = \mathbf{0.8407}$ ($p = 6.104\times 10^{-9}$), Pearson $r = 0.8358$, Kendall $\tau = 0.6475$, 등급 평균 `HIGH 76.51 / MID 45.35 / LOW 21.94`, 3등급 정확도 `70.00%` (`Macro F1 = 0.6999`).
  * 프로덕션 반영: `backend/rhyme_models/` 4종 동기화, `FastAPI TestClient` `POST /api/analyze-rhyme` (`200 OK`, score `88.6`), `frontend` `npm run build` (`374ms`, 0 errors) 검증 완료.

---

### Milestone 14. 사전테스트 2차 프로덕션 배포 · `.aab` v4 빌드 및 3차 업데이트용 UX/영문화 고도화 (2026-11-24)

#### 1) 사전테스트 2차 프로덕션 배포 & CI/CD 긴급 복구 (라이브 반영 완료)
* **RhymeChecker UX 정제 & 새소식 v1.2 (`38acc31`):**
  * `/100` 점수 UI를 덜어내고 결과 화면 최상단에 **원클릭 라임 단어 추천**, 이어서 **8마디 형광펜 맵 & 마디별 음절 배지**, 하단에 **직접 BPM 설정 슬라이더 바(`60~180 BPM`, 프리셋 5종, 실시간 `computeLiveFlow` 포켓 진단)**를 배치했습니다.
  * `frontend/src/changelogConfig.js`를 **`UPDATE v1.2 · 2026.11` (`KKIRI AI 사전테스트 2차 업데이트`)** 3카드(한·영 라임 & 플로우 체커, 원클릭 라임 단어 추천, 4탭 작업 흐름 재배치 & 트렌드 랩)로 갱신했습니다.
* **Hugging Face Space 동기화 파이프라인 복구 (`efe60af`, `.github/workflows/sync-hf.yml`):**
  * Netlify(`6b045f5bddd871967a223dcf`) 즉시 배포 직후 발생한 HF Space `/api/analyze-rhyme` `404` 현상을 진단한 결과, HF Space `.gitattributes`에 `*.cbm` 와일드카드 규칙이 없어 신규 바이너리 `backend/rhyme_models/rhyme_tightness_catboost.cbm`(2.06MB)의 `git push`가 거부되고 있었음을 확인했습니다.
  * 동기화 방식을 `git push`에서 공식 `huggingface_hub` **`HfApi.upload_folder`**(LFS/Xet 바이너리 자동 업로드)로 교체해 HF Space(`d6e49a29`, `stage: RUNNING`) 재빌드 및 `POST /api/analyze-rhyme` **`200 OK`** 응답을 복구했습니다.
* **Google Play 비공개 테스트 후속 `.aab` v4 (`1.1.0`) 빌드 & 서명 검증:**
  * PWABuilder CloudAPK 타임아웃에 대응해 `@bubblewrap/core` + Temurin JDK 17(`17.0.11+9` x64) + Android SDK 36(`build-tools 36.1.0`) 로컬 빌드 체인(`twa_build/`, `.gitignore` 격리)을 구축했습니다.
  * 패키지명 `com.kkiriai.app`, `versionCode: 4`(기존 `3` → `+1`), `versionName: "1.1.0"`, `minSdkVersion: 24`(`androidbrowserhelper:2.7.4` 요구사항), `targetSdkVersion: 36`으로 빌드 후 `signing.keystore`(`my-key-alias`, SHA-256 `BC:DA:88:...`)로 서명하고 `jarsigner` · `keytool` · `verify_aab.py` 검증을 모두 통과했습니다(`KKIRI AI - Google Play package/KKIRI AI.aab`, Play Console 신규 설치 크기 `1.85MB` · `-16.5KB` 최적화 확인).

#### 2) 사전테스트 3차 비공개 업데이트용 로컬 선반영 (로컬 대기분 · 미배포)
* **1곡 분석과 동일한 깔끔한 2단 UI & 하단 엔지니어링 스펙 접기 (`frontend/src/components/RhymeChecker.jsx`):**
  * 상단 설명 카드와 `STEP 1 · LYRICS RHYME CHECK` 배지를 제거해 입력 라운지를 깔끔하게 정돈했습니다.
  * `viewStep` (`'input'` / `'result'`) 분리를 적용해 분석 완료 시 1곡 분석과 동일한 `.verified-summary-banner` · `.report-nav-header`(`← 가사 수정 · 다시 입력하기`) 대시보드로 전환되며, 사용자가 직접 다듬은 **`82,000개 Verse 학습` · `7,127곡 정제 가사 · 8.2만 개 벌스 패턴`** 및 음운/검증 지표는 하단 접이식 토글(`.eng-spec-toggle-btn`)으로 이동했습니다.
  * 결과 화면 내에도 컴팩트 BPM 실시간 조절 슬라이더를 추가했습니다.
* **초보자 직관성을 높인 `?` 단어 추천 가이드 (`RhymeChecker.jsx`):**
  * 입력 카드 상단에 `? 단어 추천` (`? WORD ASSIST`) 안내 박스와 **`+ 줄 끝에 ? 넣기`** 원클릭 버튼, 그리고 1줄 시각 예시(`예시: 세상이 매긴 가격을 ? → 달려 · 상처 · 가져`)를 추가해 처음 사용하는 유저도 1초 만에 `?` 추천 기능을 이해하고 쓸 수 있도록 개선했습니다.
* **전체 영문(`EN`) 모드 완벽 호환 (`RhymeChecker.jsx`, `backend/rhyme_engine.py`):**
  * `SAMPLE_PRO_EN` / `SAMPLE_WILDCARD_EN`, `?` 가이드, BPM 바, 결과 대시보드, 하단 엔지니어링 스펙을 `EN` 1:1 번역으로 완비하고, 분석 완료 후 헤더 `[KR | EN]` 토글 전환 시에도 즉시 번역되는 `localizeAnchorLabel` · `buildLocalizedFeedbackPoints`를 추가했습니다.
  * 백엔드 `_suggest_words_for_bar`에도 `lang="en"` 분기(`cadence`, `Core rhyme vocabulary`)를 추가했으며, `npm --prefix frontend run lint`(0 errors), `npm --prefix frontend run build`(280ms, 0 errors), Python `analyze_rhyme_payload` EN 테스트를 통과했습니다.

---

### Milestone 15. 라임 체커 v3.4 정밀 튜닝 · 점수/BPM UI 제거 · 인라인 수정 & 1탭 복사 (2026-11-24)

실제 모바일 테스트 및 힙합 가사 검증 피드백을 반영해 **온전 어절·구문 라임 엔진 고도화(`58b7993`) → 어거지 오매칭 차단·모바일 UI 정리(`874bfc3`) → BPM/플로우 카드 제거 및 인라인 편집·1탭 복사(`50cc7f4`) → 복합어 어간 분리·무갭 각운(`8ea0c7a`) → 받침 대칭 차단·파열음/한·영 이중모음 교차·빈 마디 구제 & 원탭 지우기(`d61970b` → `05c8c27`)**까지 연속 개선해 프로덕션(`origin/main`)에 반영했습니다.

#### 1) 온전 어절·구문/꼬리물기 라임 & 점수 없는 작사 UX (`58b7993`)
* **어절 단위 스팬 & 띄어쓰기 초월 매칭 (`backend/rhyme_engine.py`):** 글자 중간이 잘리거나 trailing 조사/어미가 따로 쪼개지던 하이라이트를 `EojeolToken` 어절 경계 기준으로 통합하고, `PhraseWindow`(1~3어절) 기반으로 띄어쓰기를 넘나드는 연속/체인 라임(`배를 벌건` ↔ `몇백억을 벌건` ↔ `재미를 볼 건`)을 정확히 포착했습니다.
* **점수 없는 작사 중심 UX (`_build_pinpoint_coaching`, `RhymeChecker.jsx`):** *"모든 마디에 라임이 있어야 좋은 가사는 아니다"*는 방향에 맞춰 외부 Gemini 실시간 호출 및 `rhyme_score`/회귀 성능 수치 노출을 제거하고, `[A · ㅏ-ㅏ]` 모음 설계도 칩, 스타일/가사 인용 코멘트(`rhyme_style`, `rhyme_comment`), 선택적 `"여기서 라임을 더 살려볼 수도 있어요"`(`upgrade_spots` → 추천 단어 카드 점프), 비속어 사전 필터(`_SUGGESTION_BLOCKLIST`)를 도입했습니다. 엔지니어링 스펙은 **`82,000개 벌스 학습(7,127곡)`** 사실 기반으로 투명하게 단순화했습니다.

#### 2) 모바일 어거지 오매칭 필터링 & 시각 노이즈 제거 (`874bfc3`)
* **음운·패스 정밀 필터 (`backend/rhyme_engine.py`):** 모바일 스크린샷 테스트에서 드러난 우연 매칭(`좋아하는↔내장을`, `바닷속에↔전복의`, `자연산↔이바라 머선`, `이래가 못↔바다로`, `뜨그브라` 등)을 해결하기 위해 5중 가드를 적용했습니다:
  1. 끝 기준 음절(`is_anchor`)은 모음 유사도 `v_sim >= 0.85`만 허용.
  2. `_phrase_pair_score`에 구문 길이 커버리지(`len > 3`일 때 2음절 우연 일치 기각) 및 받침 잠금 없는 허약 선행 조사 방어 추가.
  3. Pass A 하이라이트 병합(`highlight_adj`: `sc >= 0.52` 또는 `ms >= 2`)을 CatBoost 피처(`rhyme_adj`)와 분리해 ML 점수는 보존하면서 단음절 노이즈 유입 차단.
  4. **Pass A2 / Pass B**를 **인접 마디(`i ↔ i+1`)** 전용으로 제한하고, **Pass C**에서 3음절 이상 + 받침 잠금 0개 + 어미/조사 포함 2음절 우연 일치(`이바라↔햇살과`, `이래가↔살겠다`)를 차단.
  5. 노출 그룹을 `end` 전부 + 상위 비각운 합산 **최대 3그룹(`A~C`)**으로 제한 (`12개 테스트 케이스` 전수 통과).
* **모바일 가독성 정리 (`RhymeChecker.jsx`):** `A·B 배지` 기본값을 `OFF`로 낮추고, `boxDecorationBreak: 'clone'`으로 줄바꿈 하이라이트 테두리를 다듬었으며, 상단 코멘트를 왼쪽 강조선 스트립, 그룹 범례를 컬러 점 + 미니멀 다크 칩, 우측 음절 수를 테두리 없는 고정폭 텍스트로 정리했습니다.

#### 3) 네이티브 앱형 스튜디오 단순화: BPM 제거 · 인라인 수정 · 1탭 복사 (`50cc7f4`)
* **불필요 기능 과감 정리:** 사용자가 제거한 `[? 단어추천]` 빈 핑크 태그를 청소하고, 입력 화면 BPM 슬라이더·결과 화면 `음절 균형 & BPM 플로우 밀도 진단` 카드 및 API 요청 바디의 `bpm: 96`까지 모두 제거했습니다 (백엔드 `bpm: None → 96.0` 기본 폴백으로 100% 하위 호환).
* **결과 화면 인라인 수정 & 1탭 전체 복사:** 다시 입력 화면으로 왕복하지 않아도 상단 `가사 복사`(`복사됨 ✓`) 버튼으로 1~8마디 전체를 즉시 복사할 수 있고, 결과 리스트에서 마디를 선택하면 나타나는 `수정` 버튼(`Enter`/`적용`, `Esc`/`취소`)으로 해당 줄을 즉시 고쳐 재분석하며 되돌리기(`undoLyrics`)까지 연동됩니다 (`npm --prefix frontend run lint` 0 errors, `npm --prefix frontend run build` 411ms 0 errors).

#### 4) 복합어 어간 분리 · 무갭 엄격 각운 · 앞+끝 모자이크 라임 고도화 (`8ea0c7a`, `backend/rhyme_engine.py`)
* **복합 처소 조사 분리 (`tokenize_eojeols` · `_COMPOUND_LOCATIVE_SUFFIXES`):** `자본주의속에서`처럼 5음절 이상 붙여 쓴 표현에서 어간 길이 `>= 3`을 보장하며 `속에서`/`위에서`/`안에서` 등 처소 조사를 분리(`바닷속에` 등 짧은 4음절 단어는 보존)해 `자본주의` 어간을 직접 매칭할 수 있게 했습니다.
* **무갭(`gap_budget=0`) 각운 검증 & 앞+끝 모자이크·내부 병합 정교화:** CatBoost 피처(`rhyme_adj`)는 그대로 둔 채, 하이라이트 Pass A 전용 `_score_highlight_end_pair` 및 `_extract_interline_end_span`의 중간 갭 스킵을 제거하고 끝 음절 받침 유무 불일치 시 직전 음절 `v_sim >= 0.85`를 요구해 `어제의↔어지럽게해`·`자존심↔구걸하듯이/살아남던지` 억지 각운을 차단했습니다. 동시에 Pass B `_is_head_tail_mosaic_rhyme`(`자존심↔자본주의`) 및 Pass C `_inside_end_span_allow`(`한대 펴` 앞 어절 `한대`와 `담배` 병합, `쳐진↔늘어진`)와 6마디 이상 최대 4그룹 노출을 적용해 12종 회귀 테스트 + 20벌스(Google Drive 실가사 포함) 검증을 통과했습니다.

#### 5) 받침 대칭 정밀 차단 · 파열음/한·영 이중모음 교차 · 빈 마디 구제 & 원탭 지우기 (`d61970b` → `05c8c27`)
* **받침 대칭 차단 · 2음절 한국어 리콜 · `?` 파싱 안정화 (`d61970b`):** 받침 유/무 대칭 검증을 강화해 `도망치듯↔자취를`·`하나↔상황` 같은 억지 오탐을 제거하고, 2음절 한국어 어간 리콜 및 줄 끝 `?` 와일드카드 파싱 안정성을 보강했습니다.
* **파열음 종성 교차 · 한·영 1박 이중모음 교차 · 빈 마디 크로스바 구제 (`05c8c27`, `backend/rhyme_engine.py`):** `_PLOSIVE_CODAS` / `_codas_compatible`로 파열음 종성 교차(`희극↔희끗`, `불빛↔규칙`)를 허용하고, `cross_single_beat=True`를 통해 한·영 1박 이중모음 및 비강세 약화모음+종성 교차(`얘기를 해↔믿을래↔middle name↔미룰래`, 기존 `바이브↔alive` 보존)를 구현했으며, 빈 마디가 남을 때 크로스바 그룹 1개를 최대 5그룹까지 구제(`다 찢어놔↔다 비워놔`)하도록 정교화했습니다.
* **원탭 `지우기` 버튼 & 모바일 헤더 축약 (`05c8c27`, `frontend/src/components/RhymeChecker.jsx`):** 샘플 버튼 우측에 원탭 `지우기`(`Clear`) 버튼을 추가(가사 입력 시 노출, 클릭 시 입력/되돌리기/에러 초기화 및 포커스 복귀)하고 입력 헤더를 `가사 입력 (최대 8마디)`로 축약해 모바일 우측 잘림을 해결했습니다 (`npm --prefix frontend run lint` 0 errors, `vite build` 661ms 0 errors, 미학습 홀드아웃 실곡 + 원슈타인 + 이센스 2벌스 + 12종 회귀 테스트 전수 통과).

---

### Milestone 16. Studio Engine B v2 · 인스트루멘탈 분기 · 사운드 닥터/Deep Coach v2 고도화 (2026-12-02)

#### 1) 환경 이관 복구 & 절대경로·FFmpeg 자동 탐색 안정화 (`backend/main.py`, `backend/deep_coach.py`)
* **Windows `ffmpeg` 자동 탐색 (`_resolve_ffmpeg_binary`):** 기존에 열린 터미널·IDE 세션에서 WinGet 설치 직후 `PATH`가 갱신되지 않아 `/api/deep-coach`가 `500` 실패하던 문제를 Windows 레지스트리 `Path` 및 WinGet `Gyan.FFmpeg` 경로 자동 탐색·주입으로 해결했습니다.
* **백엔드 데이터 상대경로 버그 수정 (`backend/main.py`):** `monthly_chart_benchmark.json`과 `musicdata.csv`를 `_HERE_DIR` 기반 절대경로(`_MONTHLY_CHART_PATH`, `_MUSICDATA_CSV_PATH`)로 고정해 루트 등 어떤 작업 디렉터리에서 `uvicorn`을 실행해도 5,522곡 레퍼런스 DB가 누락되지 않도록 수정했습니다.

#### 2) 보컬 미검출(인스트루멘탈) 자동 판별 & `pro_dsp` 실측 결함 연동 (`backend/main.py`, `frontend/src/utils/localizeCoachingEn.js`)
* **CLAP + `speechiness` 기반 `is_instrumental` 판별:** 추가 추론 지연 없이 인스트루멘탈·AI 비트 트랙을 자동 식별하고, 업템포 일렉트로닉 인스트루멘탈(`>=118 BPM`, `acousticness < 0.38`)에 EDM 장르 보정(`+0.75`)을 적용했습니다.
* **`pro_dsp` 실측 결함 닥터 모듈 확장 (`M16_TRUE_PEAK_CLIP`, `M17_LOW_MONO_PHASE`, `M18_INSTRUMENTAL_POCKET`):** `True Peak > +0.1 dBTP` 인터샘플 클리핑 위험, `120Hz` 이하 저역 스테레오 위상 번짐, 보컬 미검출 시 탑라인 보컬 포켓 여유도(`M18`)를 포착하고, 보컬 전제 문구를 리드 멜로디/센터 포켓 관점으로 분기했습니다(`predictCache` 키 `kkiri_predict_cache_v5_2` 갱신).

#### 3) 첫 화면 리포트 UX 개편 & Deep Coach v2 (0-API 6종 DAW 스위처) (`frontend/src/components/SingleAnalyzer.jsx`, `frontend/src/App.jsx`, `frontend/src/App.css`, `backend/deep_coach.py`)
* **첫 화면 기본 탭 전환 & 무료 닥터 디테일 강화:** 분석 직후 기본 탭을 **`🩺 AI 사운드 닥터`**로 열고, 각 항목에 실측 근거(`delta_badge`)·청취/차트 영향(`ar_summary`)·1차 우선 처방(`pro_prescription.step1`)까지 함께 노출해 무료 사용성도 강화했습니다. 상단 메인 4탭의 조개 표기(`(🐚 3)`, `(🐚 10)`)를 제거해 진입 저항을 낮추고, `📊 오디오 DNA` 내 중복 `spec-cards-grid`를 정리했습니다.
* **Deep Coach v2 해결책 중심 개편 & 무료 DAW 전환:** `thinkingLevel: "MEDIUM"`, `maxOutputTokens: 6144`, `ear_audit` 끝 즉시 처방(`→ 처방:`), `timecode_notes.action_fix`, 우선순위 1→2→3 `why_and_effect` 및 5대 DAW(`logic`/`ableton`/`fl`/`cubase`/`free`) 동시 생성(`daw_plugins`)을 적용해 결과 화면에서 추가 API 호출·조개 차감 없이 DAW별 실전 플러그인 세팅을 즉시 전환할 수 있도록 구현했습니다.

#### 4) 서버 사이드 조개 차감 보안 강화 & 라임 체커 v3.5 (16마디 풀벌스 · 데모 작사 어시스트 개편)
* **서버 사이드 조개 검증·차감 일원화 (`backend/main.py`, `AlbumCoverStudio.jsx`, `TitleSelector.jsx`):**
  * `/api/generate-cover`(10조개), `/api/verify-title-shells` + `/api/consume-title-shells`(3조개)에 Supabase Auth 검증 및 서버 RPC 차감을 강제하고 클라이언트의 직접 `user_wallets` 잔액 수정 폴백을 제거했습니다.
* **라임 체커 v3.5 — 16마디 1벌스 풀지원 & 데모 가사 업그레이드 정체성 재정립 (`backend/rhyme_engine.py`, `frontend/src/components/RhymeChecker.jsx`, `frontend/src/App.jsx`):**
  * **16마디 풀벌스 확장:** 활성 마디 상한을 8마디 → **16마디**로 확장하고, `9~16마디` 구간에서는 `max_groups`/`upgrade_spots` 캡과 `RHYME_PALETTE`(8색)·`GROUP_LABELS`(`A~J`)를 비례 확장해 8마디 이하 기존 회귀 동작은 그대로 유지하면서 후반부 마디까지 빈틈없이 라임을 포착합니다.
  * **개발 환경 fetch 오류 제거 & 어미 반복 참고 메모 (`subtle_hint`):** 불필요한 `127.0.0.1:7862` 선요청을 제거하고, `~했어/~됐어` 어미 반복이 섞여 있을 때는 경고 강조 없이 차분한 1줄 `subtle_hint` 참고 메모로만 안내합니다(`top_styles` 닮은 래퍼 미노출 유지).
  * **스마트 조사 보존 치환 & 즉시 추천 패널:** 비-`?` 마디에서도 받침 조화를 맞춘 한국어 조사 보존 치환(`buildSmartSwappedLine`), `[바로 대입 | 어미 직접 다듬기]` 모드 전환, 추천 카드 내 인라인 마디 수정, 분석 직후 actionable 마디 자동 선택, 16마디 뷰 구간 필터(`전체 | 1~8마디 | 9~16마디`) 및 데모 작사 동반자 톤 문구 개편을 반영했습니다.

#### 5) Deep Coach 라이브 로딩 & `STUDIO UPDATE · v1.3` 프로덕션 배포 (`17e6ddc` → `a6e7b6d`)
* **Deep Coach 순환 로딩 UX (`frontend/src/components/SingleAnalyzer.jsx`, `frontend/src/App.css`):** 고정 대기 시간(`약 8초`) 표기를 제거하고 회전 스피너·3단계 점 표시기와 함께 3종 상태 멘트(청음 → 타임코드 탐색 → DAW 노브 계산)가 2.6초마다 순환되도록 개선했습니다.
* **새소식 `STUDIO UPDATE · v1.3` 갱신 & 실서버 배포 (`frontend/src/changelogConfig.js`, `.gitignore`):** 대용량 `KKIRI AI - Microsoft Store package/` 바이너리를 `.gitignore`로 격리한 뒤 GitHub `main`(`17e6ddc`, `a6e7b6d`) 푸시, GitHub Actions → Hugging Face Space 백엔드 동기화(`#12` 성공) 및 Netlify 프로덕션 반영을 완료했습니다.


