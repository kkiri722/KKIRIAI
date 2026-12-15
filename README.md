> **안내:** 이 프로젝트는 [total_kkiri](https://github.com/kkiri722/total_kkiri) (https://www.kkiriplug.com/) 로 통합됐습니다. 이제 그곳을 이용해 주세요. 이 레포는 2026-12-15부로 업데이트하지 않습니다.

# KKIRI AI Sound Producer

인디 뮤지션, 래퍼, 프로듀서가 "내 곡이 차트에서 통할까, 믹싱은 어디가 문제일까"를 숫자로 확인하고, 바로 고쳐서 발매 규격까지 만드는 앱.

![React](https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=black)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![CatBoost](https://img.shields.io/badge/CatBoost-FFCC00?style=flat-square&logo=catboost&logoColor=black)
![Supabase](https://img.shields.io/badge/Supabase-3ECF8E?style=flat-square&logo=supabase&logoColor=white)

## 프로젝트 개요

- **뭐 하는 앱인가:** 곡을 올리면 차트 경쟁력 점수, 음향 계측, 진단, 마스터링, 타이틀·커버·라임까지 한 번에 처리하는 모바일 사운드 스튜디오
- **누구를 위한 앱인가:** 인디 뮤지션, 래퍼, 프로듀서, 싱어송라이터
- **약속 하나:** 미발매 음원은 분석·마스터링 직후 서버에서 바로 지운다 (Zero-Retention)
- **지금 상태:** v1.5.0, Google Play 프로덕션 심사 중 (2026-12-05 제출). 심사 기간에는 이 레포를 동결하고, 새 개발은 [total_kkiri](../total_kkiri/README.md)에서 한다

## 개발 기간 · 팀

| 구분 | 내용 |
|---|---|
| 개발 기간 | 2026-11-11 ~ 2026-12-10 (약 1개월) |
| 커밋 | 87개 |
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
| 라임 체커 | 한·영 라임 분석, 최대 16마디, 빈칸 라임 단어 추천 (무료) |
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

```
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

엔진 A(차트 구조, CatBoost) 55% + 엔진 B(사운드, 물리 계측 + CLAP) 45%로 합산한다. 엔진 B 안에서는 스튜디오 계측 78%, CLAP 22%, 위생 결함 감점.

- 가중치는 처음 75:25에서 55:45로 바꿨다. 히트 확률보다 지금 이 곡의 소리 자체를 더 보기로 한 것
- 응답에 듀얼 점수, 계측값, 하이라이트 구간, 바이럴 훅, 유사곡, 처방까지 한 번에 담는다

```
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

### 1. 정확도 68%의 함정

**문제:** 0등급이 전체의 68%라서, 아무것도 안 하고 0등급만 찍어도 정확도 68%가 나왔다.
**시도:** 정확도 대신 F1으로 평가 기준을 바꿨다. 로지스틱 회귀, 랜덤포레스트, XGBoost를 같은 기준으로 비교했다.
**해결:** XGBoost가 F1 0.552로 우승. 클래스 불균형이 심한 데이터에서는 정확도가 아니라 F1을 봐야 한다는 걸 확인했다.
**결과:** 이후 모든 모델 비교는 F1 기준으로 고정했다.

### 2. 분류에서 회귀로

**문제:** 3등급 분류기의 히트곡 정밀도가 57%에 머물렀다. "될 곡"을 가려내는 데는 부족했다.
**시도:** CatBoostRegressor + Optuna 튜닝으로 회귀 문제로 바꿨다.
**해결:** 점수를 직접 예측하고, 글로벌 3등급과 장르별 상위 15% 기준으로 나눠서 평가했다.
**결과:** 히트곡 정밀도 71.3%, 장르별 상위 15% 정확도 77.99%. 테스트 R² 0.5897, RMSE 10.75.

### 3. 130k 합성 데이터 폐기

**문제:** v3에서 130k 합성 데이터를 추가하고 플래그 조건문으로 엔진을 붙였더니, 블라인드 평가에서 130k 단독 R²이 0.6506까지 떨어졌다.
**시도:** 합성 데이터를 빼고 순수 Anchor(73,975곡)만으로 다시 평가했다.
**해결:** 양보다 출처가 확실한 데이터가 낫다고 판단하고, 순수 Anchor v1.0 스케일을 보존하는 쪽으로 선회했다.
**결과:** Anchor 단독 R² 0.9803. 합성 데이터는 버렸다.

### 4. 듀얼 가중치 75:25 → 55:45

**문제:** 히트 확률(엔진 A)에 75%를 주는 건, 결국 "차트에 나온 곡과 얼마나 닮았나"만 보는 셈이었다.
**시도:** 사운드 분석(엔진 B) 비중을 올려 55:45로 바꿔서 비교했다.
**해결:** 방향을 바꿨다. 히트 확률보다 지금 이 곡의 소리 자체를 더 보기로 했다.
**결과:** 1곡 분석은 55:45, 타이틀 선정은 75:25로 용도별로 나눴다.

### 5. 라임 엔진 과적합 감사

**문제:** R² 0.9958이 너무 좋아서, 오히려 뭔가 새고 있는 게 아닌지 의심했다.
**시도:** 길이 누수 피처를 제거하고, 아티스트 분리 5-Fold CV, KR→US Zero-Shot, 인간 블라인드 평가까지 돌렸다.
**해결:** Train R² 0.9957, Holdout 0.9958로 gap 0.0001. CV 평균 0.9950, Zero-Shot 0.9959.
**결과:** 인간 블라인드 순위 상관은 0.8407. 숫자가 좋아도 사람 귀와 맞는지 따로 확인했다.

### 6. 6kHz 블라인드 검증

**문제:** 엔진이 정말 소리를 듣고 판단하는지, 아니면 스펙트럼 패턴만 외운 건지 확인하고 싶었다.
**시도:** 31곡에 6kHz 로우패스 필터를 걸어 고역을 잘라낸 뒤, 엔진 A와 B의 점수 변화를 쟀다.
**해결:** 엔진 A는 -1.3점 안에서 방어했고, 엔진 B만 -24.9점 감점했다.
**결과:** 두 엔진이 서로 다른 걸 본다는 증거가 됐다. 엔진 A가 훼손된 음원에도 점수를 유지했다.

### 7. 마스터링 500 오류와 동시성

**문제:** 캐시된 마스터 미리듣기에서 500 오류가 났고, 무거운 요청이 몰리면 서버가 밀렸다.
**시도:** 미리듣기 캐시 경로를 고치고, 빠른 라인(동시 3건, 대기 35초)과 무거운 라인(동시 2건, 대기 45초)을 나눠서 막았다.
**해결:** 넘치는 요청에는 503을 돌려주고, 조개 차감은 서버에서만 검증하게 했다.
**결과:** 백엔드 테스트 35/35 통과 (과금 13, 커버 6, 보안 8, 오디오 제한 4, 마스터링 4).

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

## 로드맵

- **v1.5 심사 결과 대기 (2026-12-12 14:37 KST = 제출 7일 지점):** 통과하면 스토어 자산 유지, 리젝이면 인앱결제를 걷어내고 웹 중심으로 전환
- **통합 서비스로 이관:** 새 개발은 [total_kkiri](../total_kkiri/README.md)에서 진행. 6번째 스튜디오(유통 준비), 홈 대시보드, 커뮤니티, 출석제 조개가 그곳에 있다
- **v2.0 검토:** WebAudio 음압 시뮬레이터, 15초 9:16 쇼츠 추출기, 조개 경제 개편안 (계획 단계)

## 개발 과정 상세

숫자 뒤에 있는 과정 — 노트북 실행 기록, 커밋별 변경, 검증 리포트는 [`docs/DEVELOPMENT_NOTES.md`](docs/DEVELOPMENT_NOTES.md)에 따로 정리해뒀다. README는 훑어보는 용도, 이 문서는 깊게 보는 용도다.
