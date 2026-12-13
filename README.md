# KKIRI AI Sound Producer

인디 뮤지션, 래퍼, 프로듀서가 "내 곡이 차트에서 통할까, 믹싱은 어디가 문제일까"를 숫자로 확인하고, 바로 고쳐서 발매 규격까지 만드는 앱.

![React](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=black)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![CatBoost](https://img.shields.io/badge/CatBoost-FFCC00?style=flat-square&logo=catboost&logoColor=black)
![Supabase](https://img.shields.io/badge/Supabase-3ECF8E?style=flat-square&logo=supabase&logoColor=white)

## 프로젝트 개요

- **뭐 하는 앱인가:** 곡을 올리면 차트 경쟁력 점수, 음향 계측, 진단, 마스터링, 타이틀·커버·라임까지 한 번에 처리하는 사운드 스튜디오
- **누구를 위한 앱인가:** 인디 뮤지션, 래퍼, 프로듀서, 싱어송라이터, AI 음악 크리에이터
- **약속 하나:** 미발매 음원은 분석·마스터링 직후 서버에서 바로 지운다 (Zero-Retention)
- **지금 상태:** v1.5.0, Google Play 프로덕션 심사 중 (2026-12-05 제출). 심사 기간에는 이 레포를 동결하고, 새 개발은 [total_kkiri](../total_kkiri/README.md)에서 진행한다.

## 개발 기간 · 팀

| 구분 | 내용 |
|---|---|
| 개발 기간 | 2026-11-11 ~ 2026-12-13 |
| 커밋 | 93개+ |
| 개발 인원 | 1인 개발 (kkiri722) |
| 형태 | 개인 프로젝트 |

## 링크

| 항목 | 링크 |
|---|---|
| 웹 | https://kkiri-ai.netlify.app/ |
| 백엔드 | https://kkiri722-kkiri722-hit-backend.hf.space |
| 통합 웹서비스 | https://www.kkiriplug.com/ |
| 레포 | https://github.com/kkiri722/KKIRIAI (public) |

## 주요 기능

| 스튜디오 | 설명 |
|---|---|
| 1곡 분석 | 차트 경쟁력 점수, LUFS·True Peak 계측, Sound Doctor 진단, Deep Coach DAW 처방, 리포트 PNG |
| AI 마스터링 | 톤 3종 × 음압 3단계, 30초 A/B 미리듣기, -1.0 dBTP, MP3/WAV 저장 |
| 타이틀 선정 | 최대 10곡 비교, 4대 전략 랭킹 |
| 앨범 커버 | 15,824곡 커버 DB 기반, Gemini 아트 디렉터 3종 시안, 3000×3000 + 9:16 |
| 라임 체커 | 한·영 라임 분석, 최대 16마디, 빈칸 라임 단어 추천 |
| 마이페이지 Trend Lab | 분석 기록, 20곡 성장 트래킹, 트렌드 분석 |

## 기술 스택

| 분류 | 기술 |
|---|---|
| Frontend | React 19, Vite 8, wavesurfer.js, html2canvas, jspdf |
| PWA / TWA | manifest, Service Worker, assetlinks.json (`com.kkiriai.app`) |
| Backend | Python 3.10, FastAPI, Uvicorn (Hugging Face Spaces, 2 vCPU / 16GB) |
| ML / 오디오 | CatBoost, LAION-CLAP, librosa 48kHz, scikit-learn, torch |
| 외부 AI | Gemini (Deep Coach, 커버), Google Play androidpublisher v3 |
| Auth / DB | Supabase (Auth, Postgres RPC/RLS) |
| 배포 | Netlify (프론트), Hugging Face Spaces (백엔드), GitHub Actions 자동 동기화 |

## 시스템 아키텍처

```text
[브라우저 / Android TWA]
        │ HTTPS
        ▼
[Netlify — React 19 PWA] ──→ [Hugging Face Spaces — FastAPI]
                                  │ CatBoost + CLAP + librosa DSP
                                  │ Gemini · Play 과금 검증
                                  ▼
                            [Supabase — Auth, 지갑, 분석 기록]
```

| 구성 요소 | 역할 |
|---|---|
| React PWA | 5개 스튜디오 UI, 파형, 리포트 생성 |
| FastAPI 백엔드 | 예측, 마스터링, 커버, 라임, 과금 검증 |
| Supabase | 로그인, 조개 지갑·원장, 분석 기록 |
| HF Spaces | 모델 서빙 (CatBoost + CLAP) |

## 주요 구현

### 1. 듀얼 스코어 — 1곡 분석

엔진 A(차트 구조, CatBoost) 55% + 엔진 B(사운드, Pro DSP 계측 + CLAP) 45%로 합산한다. 통합 웹·앱 공용 백엔드(`sync-hf.yml` 자동 배포)에서 `scoring_engine.py`를 통해 장르별 LUFS·토널 코리더·M/S 위상과 손실 포맷(MP3) 보정을 분리 평가한다.

- 가중치는 처음 75:25에서 55:45로 바꿨다. 히트 확률보다 지금 이 곡의 소리 자체를 더 보기로 한 것
- 응답에 듀얼 점수, 계측값, 하이라이트 구간, 바이럴 훅, 유사곡, 처방까지 한 번에 담는다
- 최적화: 23개 정적 CLAP 텍스트 임베딩 1회 캐싱, 클리핑 없는 음원의 엔진 A 45초 중복 HPSS/STFT 제거, 타이틀 선정 시 `skip_master_cache=1` 지원

```text
1곡 분석:    엔진 A 55% + 엔진 B 45%
타이틀 선정:  엔진 A 75% + 엔진 B 25%
```

### 2. Sound Doctor — 18개 진단 모듈

`sound_doctor.py`에 M01~M18 모듈. 저역 먹먹함, 보컬 묻힘, 음압 부족, True Peak 클리핑, 모노 위상 문제 같은 걸 잡아낸다. 지식뱅크(`doctor_qa_kb.json`)와 함께 동작한다.

- Deep Coach는 36초 하이라이트를 Gemini 오디오 API로 보내 DAW별 처방 6종(범용, Logic, Ableton, FL, Cubase, 무료 플러그인)을 돌려준다

### 3. 라임 엔진

한·영 G2P + 32차원 음운 임베딩 + CatBoost 타이트함 모델. 빈칸에 들어갈 라임 단어까지 추천한다. 무료.

| 지표 | 값 |
|---|---|
| Holdout R² / Spearman | 0.9958 / 0.9889 |
| 5-Fold 아티스트 분리 CV R² | 0.9950 (±0.0005) |
| KR→US Zero-Shot R² | 0.9959 |
| 인간 블라인드 순위 상관 | 0.8407 (30벌스) |
| 학습 데이터 | 7,127곡, 82,737벌스 |

### 4. AI 마스터링

톤 3종 × 음압 3단계, 30초 하이라이트 A/B 미리듣기, -1.0 dBTP 리미팅. 풀버전은 MP3 320kbps, WAV 24-bit 48kHz로 저장한다.

### 5. 조개 경제 (v1.5)

| 항목 | 내용 |
|---|---|
| 웰컴 | 가입 +4개, 첫 1곡 분석 +6개 = 총 10개 |
| Deep Coach / 타이틀 / 커버 | 3개 / 5개 / 15개 |
| 마스터링 풀버전 | MP3 3개 / WAV 5개 |
| 라임 체커 / 1곡 분석 | 무료 |
| 인앱결제 | SKU 4종 (10/30/100/300개) |

서버에서 조개를 검증한다. 클라이언트에서만 차감하는 일은 없다. 빠른 라인 동시 3건, 무거운 라인 동시 2건으로 막고, 넘치면 503을 돌려준다.

### 6. 보안 · Zero-Retention

- 업로드 음원은 처리 직후 `finally`에서 바로 삭제. 외부 학습이나 보관 없음
- 로그인 5회 실패 시 10분 잠금, HSTS/XFO 헤더, 과금 rate limit
- 결제 원장(`shell_purchases`)과 사용 원장(`shell_usage_logs`)을 따로 둔다

## 트러블슈팅

### 1. 불균형 데이터 정확도 착시와 회귀 모델 전환

- **문제:** 0등급이 전체의 68%를 차지해 아무것도 안 찍어도 정확도가 68%로 나오는 착시가 발생했고, 이후 3등급 분류기에서도 히트곡 정밀도가 57%에 머물렀다.
- **시도:** 평가 기준을 F1으로 고정해 로지스틱 회귀·랜덤포레스트·XGBoost(F1 0.552)를 비교한 뒤, CatBoostRegressor + Optuna 기반 회귀 문제로 전환했다.
- **해결:** 점수를 직접 예측하고 글로벌 3등급과 장르별 상위 15% 기준으로 나눠서 평가했다.
- **결과:** 히트곡 정밀도 71.3%, 장르별 상위 15% 정확도 77.99% (테스트 R² 0.5897, RMSE 10.75)를 달성했다.

### 2. 130k 합성 데이터 폐기 (출처 편향 차단)

- **문제:** v3에서 130k 합성 데이터를 추가했더니, 블라인드 평가에서 130k 단독 R²이 0.6506까지 떨어졌다.
- **시도:** 합성 데이터를 빼고 순수 Anchor(73,975곡)만으로 다시 검증했다.
- **해결:** 양보다 출처가 확실한 데이터가 낫다고 판단해 130k 합성 데이터를 전량 폐기하고 순수 Anchor v1.0 스케일을 보존했다.
- **결과:** Anchor 단독 R² 0.9803을 확인했다.

### 3. 듀얼 가중치 개편(75:25 → 55:45)과 6kHz 블라인드 검증

- **문제:** 히트 확률(엔진 A)에 75%를 두면 "지금 이 곡의 사운드 완성도"보다 차트 유사도만 과대 반영될 우려가 있었고, 엔진이 실제 음질을 구분하는지 검증도 필요했다.
- **시도:** 사운드 분석(엔진 B) 비중을 55:45로 높이고, 31곡에 6kHz 로우패스 필터를 걸어 두 엔진의 점수 변화를 비교했다.
- **해결:** 1곡 분석은 55:45, 타이틀 선정은 75:25로 용도별 가중치를 분리했다.
- **결과:** 6kHz 훼손 테스트에서 엔진 A는 -1.3점 이내로 방어한 반면 엔진 B만 -24.9점을 감점해, 두 엔진이 서로 다른 영역을 계측함을 입증했다.

### 4. 라임 엔진 과적합 감사

- **문제:** R² 0.9958이 너무 높아 데이터 누수 여부를 의심했다.
- **시도:** 길이 누수 피처(`n_lines`)를 제거하고 아티스트 분리 5-Fold CV, KR→US Zero-Shot, 인간 블라인드 순위 평가를 진행했다.
- **해결:** Train R² 0.9957 / Holdout 0.9958(gap 0.0001), CV 평균 0.9950, Zero-Shot 0.9959를 확인했다.
- **결과:** 미학습 30벌스 기준 인간 블라인드 순위 상관 Spearman ρ = 0.8407을 검증했다.

### 5. 마스터링 캐시 500 복구와 2-라인 동시성 방어

- **문제:** 캐시된 마스터 미리듣기 경로에서 500 오류가 발생했고, 무거운 DSP 요청이 몰리면 서버가 지연됐다.
- **시도:** 미리듣기 캐시 경로를 수정하고, 빠른 라인(동시 3건, 대기 35초)과 무거운 라인(동시 2건, 대기 45초) 세마포어를 분리했다.
- **해결:** 한도 초과 시 503 응답으로 서버를 보호하고, 조개 차감은 서버에서만 원자적으로 검증하게 했다.
- **결과:** 백엔드 단위 테스트 35/35 통과 (과금 13, 커버 6, 보안 8, 오디오 제한 4, 마스터링 4).

### 6. 엔진 B v4 손실 포맷 보정 및 45초 중복 HPSS · CLAP 텍스트 캐싱 최적화

- **문제:** 통합 웹 연동 후 장르별 음향 진단 정밀도를 높이는 과정에서 MP3 등 손실 포맷 음원이 초고역 컷오프로 과감점되는 현상이 있었고, 실제 HF Space 2-vCPU 환경에서는 매 요청마다 23개 CLAP 텍스트 재인코딩과 엔진 A 정규화 구간의 중복 45초 `hpss`/`beat_track`/`stft` 연산이 지연을 키웠다.
- **시도:** 음향 점수 로직을 `scoring_engine.py`로 분리하고 단계별 프로파일링으로 중복 DSP/텍스트 인코딩 구간을 식별했다.
- **해결:** 손실 포맷 고역 기준 분리 및 `pro_dsp.py` 48kHz M/S STFT 공유를 적용하고, `main.py`에서 클리핑 없는 음원의 엔진 A 중복 45초 연산 제거와 23개 CLAP 정적 텍스트 임베딩 1회 캐싱(안전 언래핑·폴백 포함)을 구현했다.
- **결과:** 로컬 `extract_full_audio_features` 웜 기준 3.60s → 2.41~2.60s로 단축됐고, 백엔드 테스트 32/32(`test_analysis_commercial_validity`, `test_mastering`, `test_audio_limits`, `test_hub_economy`, `test_cover`)를 통과했다.

## 로컬 실행 방법

```bash
git clone https://github.com/kkiri722/KKIRIAI.git
cd KKIRIAI

# Docker로 한 번에 (백엔드 8000, 프론트 5173:80)
docker-compose up

# 프론트만 (백엔드는 HF Space 기본값 사용)
cd frontend
npm install
npm run build
```

`.env`는 레포에 없다. Gemini 키, Supabase 키는 따로 준비해야 한다.

## 로드맵 & 향후 계획

- **v1.5 심사 결과 대응 및 비사업자 무료화 전환:** Google Play v1.5 심사(2026-12-05 제출) 통과 시 스토어 자산으로 유지하고, 반려 시 인앱결제를 걷어낸 무료 웹 중심으로 전환한다. 개인사업자 등록 제약이 있는 현재 상황에서는 유료 결제 대신 **유지비 0원~최소화 기반의 실서비스형 포트폴리오**로 완성도를 끌어올리는 데 집중한다.
- **과금 → 출석제 조개 & API 방어 개편:** 현금성 충전 모델을 걷어내고, **출석·연속 방문(Streak)·활동 보상 조개 + 당일 소멸 일일 패스**로 재방문 루프를 설계한다. 동시에 AI 커버 1장 생성 후 클라이언트 Canvas 에디션 확장, PNG XMP 메타데이터(`trainedAlgorithmicMedia`) 보존, Turnstile·해시 캐싱·일일 서킷 브레이커로 유료 API 탈취를 원천 방어한다.
- **차세대 믹싱 & 유통 파이프라인 통합 ([total_kkiri](../total_kkiri/README.md)):**
  - **믹싱 고도화:** WebAudio 실시간 음압·A/B 시뮬레이터, 믹스 수정본(`v1 → v2 → final`) DSP 변화량 타임라인, 15초 9:16 숏폼 하이라이트 추출기 추가
  - **유통 준비 6번째 스튜디오 (`KKIRI the plug`):** 마스터링·커버·라임 결과물을 그대로 이어받아 로컬 Zero-Upload로 유통 시트·DDEX·웹 유통사 1클릭 복사 패키지를 완성하는 원스톱 연결
  - **투트랙 뮤지션 허브:** 전통 인디 뮤지션과 **AI 음악 제작자(Suno·Udio 등)** 모두를 지원하되, 커뮤니티 게시판에서는 `[직접 제작 / DAW]`와 `[AI 생성]` 트랙을 분리하고 스튜디오 DSP 카드 연동 피드백 문화를 구축한다.

> **앞으로의 목표:** 곡을 DAW로 만들었든 AI로 만들었든, 작업실 밖 인디 크리에이터가 혼자서도 프로 수준의 사운드 진단부터 믹싱·마스터링·커버·유통 준비까지 막힘없이 끝낼 수 있는 **가장 실용적인 원스톱 무료 웹 스튜디오**로 계속 고도화할 계획이다.

## 개발 과정 상세

숫자 뒤에 있는 과정 — 노트북 실행 기록, 커밋별 변경, 검증 리포트는 [`docs/DEVELOPMENT_NOTES.md`](docs/DEVELOPMENT_NOTES.md)에 따로 정리해뒀다. README는 훑어보는 용도, 이 문서는 깊게 보는 용도다.
