# KKIRI AI — 전체 코드베이스 의존성 맵 (`CODEBASE_DEPENDENCY_MAP.md`)
> **최종 갱신 일시:** 2026-12-02 (v5.0 Engine B v2 · Deep Coach · 라임 v3.5 반영)
> **목적:** v1.0 출시 전 문구 다듬기 및 향후 v2.0 모델/백엔드 업그레이드 시 기존 컴포넌트·API·스토리지 연동이 깨지지 않도록 의존성 경계와 충돌 주의 구역을 명확히 문서화합니다.

---

## 1. `frontend/src/` 및 `backend/` 전체 파일 역할 목록

### 1-1. Frontend (`frontend/src/`)
| 파일 경로 | 크기 | 핵심 역할 |
| :--- | :---: | :--- |
| `frontend/src/main.jsx` | 229B | React 19 `createRoot` 엔트리포인트 (`App.jsx`, `index.css` 마운트) |
| `frontend/src/App.jsx` | ~45KB | 최상위 루트 레이아웃, Supabase Auth 세션/지갑(`user_wallets`)/월간 출석(`attendance_logs`)·20곡 히스토리(`analysis_history`) 통합 제어, **4개 스튜디오 탭 스위처**, 부팅 스플래시, 단일 가드(`kkiriGuard`) 스마트 뒤로가기/KKIRI 퇴근 모달, 마이페이지(내 분석 곡 관리·FAQ·가이드·1:1 문의) 및 `AuthModal` 제어 |
| `frontend/src/App.css` | ~62KB | 다크 네온 스튜디오 디자인 시스템(`glass-panel`, `#1ed760` 포인트, 게이지·로딩 스테퍼·리포트 카드·성장 비교 카드·스플래시·퇴근 모달·반응형 하단 네비게이션 스타일) |
| `frontend/src/index.css` | 358B | 글로벌 폰트/기본 리셋 스타일 |
| `frontend/src/supabaseClient.js` | 540B | `@supabase/supabase-js` 클라이언트 싱글톤 (`VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`) |
| `frontend/src/changelogConfig.js` | ~2.5KB | 업데이트 안내 팝업(`WhatsNewModal`) 설정 객체 (`STUDIO UPDATE · v1.3`, 내용 해시 기반 자동 재노출 제어) |
| `frontend/src/utils/historyGrowth.js` | 9.5KB | 20곡 히스토리 아카이브 유틸(`HISTORY_STORAGE_KEY`, `MAX_HISTORY_ITEMS`), 파일명 정규화(`normalizeTrackStem`), 오디오 골격 기반 이전 버전 자동 매칭(`findBestPreviousMatch`) 및 성장 델타·KKIRI 코멘트 생성(`buildGrowthComparison`) |
| `frontend/src/utils/i18n.js` | - | 브라우저 언어 및 `localStorage('kkiri_lang')` 기반 KR/EN 다국어 유틸 (`getInitialLang`, `setStoredLang`) |
| `frontend/src/utils/predictCache.js` | 1.5KB | 1번·2번 탭 공용 `sessionStorage` 분석 결과 캐시 (`kkiri_predict_cache_v5_2`, `makePredictCacheKey`, `getCachedPrediction`, `setCachedPrediction`) |
| `frontend/src/components/AuthModal.jsx` | 9.1KB | 로그인/회원가입 모달. Google Identity Services(GSI) SHA-256 Nonce 기반 `signInWithIdToken`, OAuth 폴백(`signInWithOAuth`), 이메일/비밀번호 로그인·가입 |
| `frontend/src/components/WhatsNewModal.jsx` | ~6.5KB | 부팅 스플래시 대기(`suspendAutoOpen`) 및 해시 기반 1회 자동 업데이트 노트 모달 (탈이모지 모던 카드 레이아웃) |
| `frontend/src/components/SingleAnalyzer.jsx` | ~110KB | **1번 탭 (`1곡 분석`)**. `API_BASE_URL` export, `WaveSurfer.js v8`(dynamic import) 파형 플레이어, 무료 `AI 사운드 닥터` 기본 탭 + `Deep Coach` 36초 정밀 청음 & 0-API 6종 DAW 스위처·3단계 순환 로딩 스피너, 스튜디오 마스터링 미터(`LUFS`·`True Peak`·`M/S 위상`·`보컬 포켓`), 히스토리 성장 비교 카드, Canvas(`1080×1350`) + QR 리포트 카드 PNG 저장 |
| `frontend/src/components/RhymeChecker.jsx` | ~45KB | **2번 탭 (`라임 체커`)**. `/api/analyze-rhyme` 연동 (`MAX_BARS = 16` 1벌스 풀지원, `viewStep` `'input'\|'result'`), `9~16마디` 구간 필터, 한국어 조사 보존 스마트 치환(`buildSmartSwappedLine`) + `[바로 대입 \| 어미 직접 다듬기]` 인라인 수정, `?` 빈칸 추천, `~했어/~됐어` 1줄 참고(`subtle_hint`), 어절 단위 8색 형광펜 맵, 전체 KR/EN 호환 |
| `frontend/src/components/TitleSelector.jsx` | 57KB | **3번 탭 (`타이틀 선정`)**. 2~10곡 다중 드래그 앤 드롭, 서버 조개 검증·차감(`/api/verify-title-shells`, `/api/consume-title-shells` 🐚 3개), 1곡씩 `/api/predict` 순차 분석 큐, 4가지 전략 즉시 재선정 |
| `frontend/src/components/TrendAnalyzer.jsx` | 43.5KB | **마이페이지 내 `KKIRI TREND LAB` 서브뷰 (`myPageView === 'trend'`)**. `/api/chart-trends` 연동, 장르×컨셉 AI 설계도, BPM 연동 DAW 세팅값 계산기, KR/GLOBAL TOP 5 차트 해부 |
| `frontend/src/components/AlbumCoverStudio.jsx` | 45KB | **4번 탭 (`앨범 커버`)**. `/api/generate-cover`(서버 측 JWT 검증 & 🐚 10개 차감) 연동, 국내(`kr`)/글로벌(`global`) 마켓 카드, KKIRI 5단계 페인팅 로딩, Canvas `3000×3000` & `1080×1920` PNG 저장 |
| `frontend/src/assets/*` | - | 기본 정적 에셋 (`hero.png`, `react.svg`, `vite.svg`) |

### 1-2. Backend (`backend/`)
| 파일 경로 | 크기 | 핵심 역할 |
| :--- | :---: | :--- |
| `backend/main.py` | ~151KB | FastAPI 메인 서버. `CatBoostRegressor`(좌뇌 55%) + `Studio Engine B v2`(`pro_dsp` 78% + `LAION-CLAP` 22%, 우뇌 45%), 인스트루멘탈 자동 판별(`is_instrumental`), 월간 차트/커버 빅데이터 자동 갱신 워커, `/api/predict`, `/api/deep-coach`, `/api/verify-title-shells`, `/api/consume-title-shells`, `/api/chart-trends`, `/api/cover-trends-stats`, `/api/generate-cover`, `/api/analyze-rhyme` 제공 |
| `backend/pro_dsp.py` | ~22KB | Tier 1 CPU 스튜디오 물리 계측 엔진 (`ITU-R BS.1770 LUFS`, `LRA`, `4x True Peak dBTP`, `M/S 위상` 및 `120Hz` 이하 모노 호환성, 보컬 포켓, 전곡 다이내믹 구조) |
| `backend/deep_coach.py` | ~37KB | Tier 2 하이브리드 청음 코칭 엔진 (`ffmpeg` 자동 탐색 + 36초 하이라이트 MP3 인코딩, Gemini Flash Structured JSON, 5대 DAW 동시 노브 처방 `daw_plugins`, Supabase JWT 인증 & RPC 조개 차감) |
| `backend/best_catboost_regressor.cbm` | 4.76MB | 학습 완료된 좌뇌 CatBoost 회귀 모델 파일 |
| `backend/model_columns.pkl` | 261B | CatBoost 입력 피처 컬럼 순서 정의(19개 피처: 기본 14 + 파생변수 5) |
| `backend/dual_score_benchmarks.json` | 305.9KB | 글로벌 및 장르별 예측값 백분위 캘리브레이션 테이블 (`global_percentiles`, `genre_percentiles`) |
| `backend/musicdata.csv` | 20.1MB | 정제된 상업 음악 73,975곡 DB (유사 레퍼런스 TOP 5 매칭용) |
| `backend/update_monthly_chart_db.py` | 4.4KB | `ytmusicapi`로 KR/Global 최신 차트 TOP 100을 수집해 `monthly_chart_benchmark.json`을 생성하는 모듈 |
| `backend/monthly_chart_benchmark.json` | 3.4KB | 월간 최신 차트 트랙 목록 및 장르별 오디오 DNA 타겟 캐시 |
| `backend/build_cover_trends.py` | 9.9KB | 21개국 9개 장르 차트 커버 색감을 분석해 `cover_trends.csv`를 생성하고, 월간 증분 갱신(`refresh_cover_trends_delta`)을 수행하는 모듈 |
| `backend/cover_trends.csv` | 1.37MB | 15,824곡 차트 커버 색상·명도·채도 실측 DB |
| `backend/dev_cover_server.py` | 1.3KB | 로컬 개발 시 `torch`/`librosa` 없이 4번 탭(`/api/generate-cover`, `/api/cover-trends-stats`)만 포트 `7861`에서 단독 테스트하기 위한 경량 서버 |
| `backend/dev_rhyme_server.py` | 1.6KB | 로컬 개발 시 무거운 오디오 모델 로드 없이 2번 탭(`/api/analyze-rhyme`, `/api/check-rhyme`)만 포트 `7862`에서 단독 테스트하기 위한 경량 서버 |
| `backend/rhyme_engine.py` | ~85KB | 한·영 통합 음운 G2P(한국어 7대 음운 변동 + 영어 `cmudict`), 32D 음운 임베딩, CatBoost 추론, `EojeolToken` 온전 어절·`_COMPOUND_LOCATIVE_SUFFIXES` 복합 처소 분리·`PhraseWindow` 띄어쓰기 초월/꼬리물기 매칭, `_score_highlight_end_pair` 무갭·받침 대칭·파열음 교차(`_PLOSIVE_CODAS`, `_codas_compatible`), `cross_single_beat` 한·영 1박 이중모음·약화모음 교차, `_is_head_tail_mosaic_rhyme`, `is_anchor`(`v_sim >= 0.85`)·커버리지·인접 마디 전용(Pass A2/B)·열린 어미 방어(Pass C)·6마디 이상 최대 4그룹 + 빈 마디 크로스바 구제(최대 5그룹), 점수 없는 `_build_pinpoint_coaching`(`rhyme_style`, `rhyme_comment`, `upgrade_spots`), `_SUGGESTION_BLOCKLIST` 적용 원클릭 단어 추천(`_suggest_words_for_bar`) |
| `backend/rhyme_models/*` | ~2.5MB | 라임 엔진 모델 아티팩트 4종 (`rhyme_tightness_catboost.cbm`, `phoneme_embeddings_32d.json`, `rhyme_lexicon_anonymized.json`, `rapper_style_profiles.json`) |
| `backend/requirements.txt` | 187B | Python 의존성 (`fastapi`, `uvicorn`, `librosa`, `catboost`, `torch`, `transformers`, `ytmusicapi`, `Pillow` 등) |
| `backend/Dockerfile` | 450B | Hugging Face Spaces / Docker 배포용 이미지 정의 (`python:3.10-slim`, `ffmpeg`, `libsndfile1`, 포트 `7860`) |
| `backend/.env` / `.env.example` / `.gitignore` / `.dockerignore` | - | Gemini API 키 격리 및 Git/Docker 업로드 차단 설정 |

---

## 2. `App.jsx` ↔ 하위 탭 `props`, `localStorage`, Supabase 연동 구조

### 2-1. `App.jsx`가 하위 컴포넌트에 전달하는 `props`
* **`App.jsx` 탭 렌더링 방식:** 조건부 언마운트 대신 `style={{ display: activeStudioTab === '...' ? 'block' : 'none' }}`으로 4개 탭을 동시에 마운트 유지(파형·비교 결과 상태 보존).
* **`SingleAnalyzer`:** `<SingleAnalyzer user={user} paywallActive={false} freeCredits={999} lang={lang} history={history} onSaveHistory={handleSaveHistory} onOpenMyPageTracks={openMyPageTracks} pendingTrackAction={pendingTrackAction} onConsumePendingTrackAction={...} viewStep={singleViewStep} setViewStep={setSingleViewStep} />`
  * `App.jsx`가 20곡 히스토리(`history`)와 `singleViewStep`('input' | 'result'), 마이페이지 곡 관리 연동을 상위에서 통합 제어하며, 단독 사용 시에도 내부 폴백 상태(`localHistory`, `internalViewStep`)로 안전하게 동작합니다.
* **`RhymeChecker`:** `<RhymeChecker lang={lang} />` (`SingleAnalyzer.jsx`에서 `API_BASE_URL` import, `POST /api/analyze-rhyme`에 `{ lyrics, genre, lang }` 전송, 결과 화면 인라인 마디 수정·1탭 전체 복사)
* **`TitleSelector`:** `<TitleSelector lang={lang} />` (`SingleAnalyzer.jsx`에서 `API_BASE_URL` import, `predictCache.js` 공용 캐시 공유)
* **`TrendAnalyzer`:** 마이페이지 `myPageView === 'trend'` 내부에서 `<TrendAnalyzer lang={lang} />` 렌더링 (`SingleAnalyzer.jsx`에서 `API_BASE_URL` import)
* **`AlbumCoverStudio`:** `<AlbumCoverStudio user={user} shellTokens={Number(wallet?.tokens ?? 0)} lang={lang} onOpenAuth={...} onConsumeShells={...} />` (`consume_shells` RPC로 🐚 5개 차감, `VITE_ENABLE_PAYWALL` 및 `localStorage` DNA 연동)
* **`WhatsNewModal`:** `<WhatsNewModal forceOpen={whatsNewOpen} onCloseForce={...} suspendAutoOpen={splashState !== 'done'} />` (`changelogConfig.js` 해시 기반 1회 자동 노출)
* **`AuthModal`:** `isOpen={authModalOpen}`, `onClose`, `onAuthSuccess={(loggedInUser) => { setUser(loggedInUser); syncUserProfileAndAttendance(loggedInUser); }}`

### 2-2. `localStorage` / `sessionStorage` 키 연동 구조
| 키 이름 | 기록(Write) 주체 | 읽기(Read) / 삭제(Delete) 주체 | 저장 데이터 및 용도 |
| :--- | :--- | :--- | :--- |
| `anr_studio_history` | `App.jsx` (`handleSaveHistory`, `MAX_HISTORY_ITEMS = 20`) | `App.jsx`, `SingleAnalyzer.jsx`, `AlbumCoverStudio.jsx` | 최근 분석 결과 최대 20건 버전 누적 배열 `[{ id, cloudId, createdAt, dateLabel, timestamp, data }]`. 마이페이지(`handleDeleteHistoryItem` / `handleClearAllHistory`)에서 개별·일괄 삭제 |
| `anr_last_active_result` | `App.jsx` / `SingleAnalyzer.jsx` | `App.jsx` (문의 진단), `AlbumCoverStudio.jsx` (`loadTracks`) | 가장 최근 분석한 단곡의 전체 JSON 응답 객체 |
| `kkiri_lang` | `App.jsx` (`setStoredLang`) | `utils/i18n.js` (`getInitialLang`) | 사용자 선택 언어(`'ko'` \| `'en'`) |
| `kkiri_changelog_dismissed` | `WhatsNewModal.jsx` | `WhatsNewModal.jsx` | `{ date, hash }` — 현재 `changelogConfig.js` 해시 확인 여부 |
| `kkiri_boot_splash_shown` (`sessionStorage`) | `App.jsx` | `App.jsx` | `'1'`일 경우 같은 브라우저 세션 내 부팅 스플래시 재노출 생략 |
| `kkiri_predict_cache_v1` (`sessionStorage`) | `utils/predictCache.js` | `SingleAnalyzer.jsx`, `TitleSelector.jsx` | 동일 파일·옵션 재분석 방지용 클라이언트 캐시 (최대 12건) |
| `anr_is_pro` | `AlbumCoverStudio.jsx` (`activatePro`, 개발 모드 전용) | `AlbumCoverStudio.jsx` | `'true'`일 경우 Paywall 잠금 해제 |

### 2-3. Supabase 연동 구조 (`supabaseClient.js`)
* **Auth:** `App.jsx`에서 `supabase.auth.getSession()`, `onAuthStateChange`, `signOut()` 사용. `AuthModal.jsx`에서 `signInWithIdToken`(GSI), `signInWithOAuth`, `signUp`, `signInWithPassword` 사용.
* **DB 테이블 3종:**
  1. `user_wallets` (`App.jsx` 조회/Upsert): `user_id`, `email`, `display_name`, `provider`, `tokens`(기본 2)
  2. `attendance_logs` (`App.jsx` 1일 1회 Upsert & 월간 count 조회): `user_id`, `attend_date`, `year_month` (충돌 키 `user_id,attend_date`)
  3. `analysis_history` (`SingleAnalyzer.jsx` Insert/Select/Delete): `user_id`, `file_name`, `detected_genre`, `genre_score`, `global_score`, `report_json`

---

## 3. `backend/main.py` API 엔드포인트 & 프론트엔드 참조 JSON 필드

### 3-1. API 엔드포인트 전체 목록
1. **`GET /`**: 헬스체크 (`{"status": "ok", "service": "KKIRI A&R Lab Dual-Brain v4.2"}`)
2. **`GET /api/chart-trends`** (`TrendAnalyzer.jsx` 호출):
   * 응답: `{ status, updated_at, chart_dna_targets, charts: { KR: { label, count, tracks }, ZZ: { ... } } }`
3. **`POST /api/predict`** (`SingleAnalyzer.jsx`, `TitleSelector.jsx` 호출):
   * 요청(`FormData`): `file`(UploadFile), `genre`(기본 `"auto"`), `explicit`(기본 `0`)
   * 주요 응답 JSON 필드 & 프론트엔드 참조 맵:
     * `status` (`"success"` 확인)
     * `file_name` (`SingleAnalyzer`, `TitleSelector`, `AlbumCoverStudio`, Supabase 저장)
     * `genre`, `detected_genre`, `genre_confidence`, `is_auto_detected`
     * `prediction_tier` (`0 | 1 | 2` — 테마/배지 분기), `prediction_label`
     * `dual_scores`: `{ genre_score, global_score, trend_bonus, chart_updated_at }`
     * `dual_brain`: `{ final_hit_score, left_brain_ml: { score, global_score, weight, role }, right_brain_dl: { score, weight, role, comment } }`
     * `extracted_features`: `{ duration_ms, danceability, energy, key, key_name, loudness, mode, speechiness, acousticness, instrumentalness, liveness, valence, tempo, spectral_profile }`
     * `chart_benchmark`: `{ bpm, loudness, energy, danceability, valence }`
     * `timeline`: 4개 구간 배열 `[{ label, time_range, start_sec, energy, status }]`
     * `viral_hook`: `{ start_sec, end_sec, label, viral_score }`
     * `vocal_match`: `{ style, artists, tip }`
     * `similar_tracks`: 최대 5개 배열 `[{ title, artist, genre, similarity, bpm, popularity, ref_specs }]`
     * `feedback`: 사운드 닥터 처방 배열 `[{ part, status, badge, issue, prescription: { title, step1, step2 } }]`
4. **`GET /api/cover-trends-stats`** (`AlbumCoverStudio.jsx` 호출):
   * 응답: `{ status, meta: { total_rows, kr_rows, countries }, kr: {...}, global: {...} }`
5. **`POST /api/generate-cover`** (`AlbumCoverStudio.jsx` 호출, Authorization Bearer JWT 필수, 성공 후 서버 RPC 🐚 10개 차감):
   * 요청(`FormData`): `genre`, `valence`, `energy`, `acousticness`, `tempo`, `album_title`, `artist_name`, `include_typography`, `user_prompt`, `art_style`, `market` (`"kr"` | `"global"`)
   * 응답: `{ status, mode, genre, market, art_style, style_label, palette, signature_colors, trend_sample_count, total_db_count, covers: [{ id, label, image, source, prompt }], remaining_tokens }`
6. **`POST /api/analyze-rhyme`** (별칭 `POST /api/check-rhyme`, `RhymeChecker.jsx` 호출, `backend/rhyme_engine.py` + `backend/rhyme_models/*`):
   * 요청(`JSON`): `{ lyrics, bpm?, genre?, lang }` (프론트엔드는 `{ lyrics, genre, lang }` 전송, 백엔드 미전달 시 `96.0` 폴백, 최대 `16`마디 활성)
   * 응답: `{ status, rhyme_comment, subtle_hint, rhyme_style, rhyme_groups: [{ group_id, label, color, vowel_pattern, syllable_depth, kind, examples, bar_indices }], upgrade_spots: [{ bar_index, tag, focus_text, target_vowel, aha_message }], active_bar_count, max_bars, total_lines_submitted, truncated_over_8, truncated_over_max, features, bars: [{ line_index, text, syllable_count, group_id, group_label, group_color, end_rhyme_score, has_wildcard, bar_warning, spans, suggestions, anchor_label }], flow_diagnostics, top_styles, feedback_points }`
7. **`POST /api/deep-coach`** (`SingleAnalyzer.jsx` 호출, Authorization Bearer JWT 필수, 성공 후 서버 RPC 🐚 3개 차감):
   * 요청(`FormData`): `file`, `report_json`, `daw_id`, `lang`
   * 응답: `{ status, daw_id, latency_ms, remaining_tokens, coaching: { headline, ear_audit, timecode_notes, daw_prescriptions, release_action } }`
8. **`POST /api/verify-title-shells` & `POST /api/consume-title-shells`** (`TitleSelector.jsx` 호출, Authorization Bearer JWT 필수, 2~10곡 비교 성공 후 서버 RPC 🐚 3개 차감)

---

## 4. 향후 v2.0 모델 교체 시 절대 깨지면 안 되는 기존 연동 포인트 (충돌 주의 구역)

1. **`POST /api/predict`의 응답 JSON 스키마 & 중첩 키 이름:**
   * `SingleAnalyzer.jsx`, `TitleSelector.jsx`, `AlbumCoverStudio.jsx` 및 Supabase `analysis_history.report_json`이 위 3-1의 필드명을 하드코딩으로 참조합니다.
   * 특히 v2.0 모델이 **12개/19개 피처나 출력 방식을 바꾸더라도**, 최종 JSON에는 반드시 `dual_scores.{genre_score, global_score, trend_bonus}`, `dual_brain.{final_hit_score, left_brain_ml, right_brain_dl}`, `extracted_features.{danceability, energy, valence, acousticness, loudness, tempo, speechiness}`, `timeline`, `viral_hook`, `similar_tracks`, `vocal_match`, `feedback` 키 구조가 그대로 유지되어야 1·2·4번 탭이 동시에 깨지지 않습니다.
2. **`SingleAnalyzer.jsx`의 `API_BASE_URL` Export 의존성:**
   * `TitleSelector.jsx`와 `TrendAnalyzer.jsx`가 `import { API_BASE_URL } from './SingleAnalyzer';`로 URL을 공유하고 있습니다. `SingleAnalyzer.jsx`에서 `export const API_BASE_URL`을 삭제하거나 이름을 바꾸면 빌드 자체가 실패합니다.
   * 반면 `AlbumCoverStudio.jsx`는 `VITE_COVER_API_URL || VITE_API_URL`을 독립적으로 읽으므로, 프로덕션 빌드 전 `frontend/.env.local`을 반드시 제거해야 합니다.
3. **로컬 스토리지 키 호환성 (`anr_studio_history`, `anr_last_active_result`):**
   * 1번 탭(`SingleAnalyzer.jsx`)에서 분석 완료 시 저장하는 `extracted_features` 내부 필드(`tempo`, `valence`, `energy`, `acousticness`)와 `detected_genre`가 없으면 4번 탭(`AlbumCoverStudio.jsx`)의 오디오 DNA 자동 연동이 기본값으로 떨어집니다.
4. **샘플 데이터 하드코딩 스키마 (`SingleAnalyzer.jsx` 2종, `TitleSelector.jsx` 5곡):**
   * 오프라인/체험용 샘플 버튼들이 백엔드 `/api/predict`와 동일한 JSON 구조를 클라이언트 내에 직접 가지고 있으므로, 프론트 UI가 새 필드를 필수로 요구하도록 바꿀 경우 샘플 객체에도 동일 필드를 추가해야 합니다.
5. **백엔드 CORS & 환경변수 분리:**
   * `ALLOWED_ORIGINS`에 `https://kkiri-ai.netlify.app` 및 로컬 개발 포트가 포함되어 있어야 하며, Hugging Face Spaces 업로드 시 `backend/.env`는 제외하고 Secrets로만 주입해야 합니다.
6. **Android TWA / Google Play 연동 파일:**
   * `frontend/public/.well-known/assetlinks.json`, `frontend/public/_headers`, `manifest.json`, `sw.js`, `privacy.html`, `delete-account.html`은 Google Play 비공개 테스트 앱(**`com.kkiriai.app`**, Play 앱 서명 SHA-256 3종 + 업로드 키 등록, 하위 호환 `app.netlify.kkiri_ai.twa` 병기)과 직결되므로 경로/파일명을 변경하면 안 됩니다. 특히 `frontend/public/_headers`는 `/.well-known/assetlinks.json`을 `Content-Type: application/json; charset=utf-8`로 서빙하므로 삭제하면 안 됩니다.
