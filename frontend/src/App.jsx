import React, { useState, useEffect, useRef, Suspense, lazy } from 'react';
import SingleAnalyzer, { API_BASE_URL } from './components/SingleAnalyzer';
const RhymeChecker = lazy(() => import('./components/RhymeChecker'));
const TitleSelector = lazy(() => import('./components/TitleSelector'));
const MasteringStudio = lazy(() => import('./components/MasteringStudio'));
const AlbumCoverStudio = lazy(() => import('./components/AlbumCoverStudio'));
const AuthModal = lazy(() => import('./components/AuthModal'));
const WhatsNewModal = lazy(() => import('./components/WhatsNewModal'));
const DailyMissionsModal = lazy(() => import('./components/DailyMissionsModal'));
import { supabase, getFreshAccessToken } from './supabaseClient';
import { getInitialLang, setStoredLang } from './utils/i18n';
import {
  HISTORY_STORAGE_KEY,
  MAX_HISTORY_ITEMS,
  formatHistoryDateLabel,
  extractMetrics,
  findBestPreviousMatch,
} from './utils/historyGrowth';
import './App.css';

const MASCOT_URL = "/icon-192.png";
const KAKAO_OPENCHAT_URL = "https://open.kakao.com/me/kkiriai";
const KKIRI_PLUG_URL = "https://www.kkiriplug.com/";
const ENABLE_AUTO_MASTER_PREWARM = true;
const MAX_PREWARM_FILE_BYTES = 15 * 1024 * 1024;

function makeMasterTrackKey(file, hl) {
  if (!(file instanceof File)) return '';
  return `${file.name}::${file.size}::${file.lastModified}::${hl ?? ''}`;
}

const FAQ_ITEMS_KO = [
  {
    id: 'q1',
    q: 'Q1. 업로드한 내 미발매 음원이 외부에 유출되거나 AI 학습에 쓰이지 않나요?',
    a: '절대 안심하세요! 업로드하신 음원은 분석 및 마스터링 처리 직후 서버에서 즉시 영구 삭제(Zero-Retention)되며, 어떠한 경우에도 외부에 공개되거나 AI 모델 학습에 활용되지 않습니다.',
  },
  {
    id: 'q2',
    q: 'Q2. 종합 점수는 어떤 기준으로 계산되나요?',
    a: "아티스트 인지도나 마케팅 거품을 배제하고, 곡의 작곡·편곡 구조 경쟁력과 스튜디오 음향 완성도(음압·밸런스·보컬 선명도)를 입체적으로 결합해 산출합니다. 다중 비교 '타이틀곡 선정'은 대중성과 상업적 잠재력에 더욱 무게를 두며, 작곡 잠재력이 뛰어나지만 믹싱만 아쉬운 곡은 '💎 다이아몬드 원석' 배지로 놓치지 않게 표시해 드립니다.",
  },
  {
    id: 'q3',
    q: 'Q3. 음악 파일을 올렸는데 분석이 안 되거나 비음악 안내가 떠요.',
    a: '쾌적한 분석을 위해 곡 길이 최대 6분 · 용량 25MB 이하의 .mp3, .wav, .m4a, .flac 파일을 지원합니다. 고용량 WAV 파일은 MP3(320kbps)로 변환해 올려주시고, 악기 반주나 멜로디가 없는 통화 녹음·단순 음성 메모는 AI가 자동으로 필터링합니다. (서버가 절전 상태에서 깨어나는 첫 분석에는 10~20초가 걸릴 수 있습니다.)',
  },
  {
    id: 'q4',
    q: 'Q4. 같은 곡인데 믹싱을 수정해서 다시 올리면 점수가 바뀌나요?',
    a: "네! 사운드 처방전에 맞춰 보컬 밸런스, 저역대 정리, 전체 음압을 다듬은 뒤 재업로드하시면 '믹싱·사운드 완성도' 점수와 종합 점수가 실제로 반영·상승하는 것을 확인하실 수 있습니다.",
  },
  {
    id: 'q5',
    q: 'Q5. 🐚 일일 무료 패스와 미션 조개는 어떻게 이용하나요?',
    a: '매일 자정(KST)마다 1곡 기본 분석(일 10회)·AI 마스터링(일 1회 무료 + 미션 보너스)·Deep Coach(일 1회 무료)·라임 체커(무제한)·30초 A/B 미리듣기(무제한)가 무료로 초기화됩니다. 출석 체크(3일 +2 · 7일 +4)·1곡 분석·라임 체커 및 공식 통합웹(kkiriplug.com) 미션으로 미션 조개(최대 20개 · 30일 순차 소멸)를 모으면 추가 마스터링(2개), 추가 Deep Coach(3개), 타이틀 선정(3개), AI 앨범 커버(5개·일 1회)를 모두 무료로 이용할 수 있어요!',
  },
];

const FAQ_ITEMS_EN = [
  {
    id: 'q1',
    q: 'Q1. Could my unreleased demo leak or be used to train AI models?',
    a: 'Never. Uploaded audio is permanently deleted from our servers immediately after analysis or mastering (Zero-Retention) and is never shared externally or used to train AI models.',
  },
  {
    id: 'q2',
    q: 'Q2. How is the Overall Hit Score calculated?',
    a: 'Stripping out fame or marketing bias, your score combines songwriting & arrangement competitiveness with studio-grade sound polish (loudness, balance, and vocal clarity). Multi-Track Title Picker places greater weight on commercial hit potential, while tracks with strong songwriting that only need mix polish are highlighted with a "💎 Rough Diamond" badge.',
  },
  {
    id: 'q3',
    q: 'Q3. My audio file fails to analyze or triggers a Non-Music notice.',
    a: 'We support .mp3, .wav, .m4a, and .flac files up to 6 minutes and 25MB. Convert heavy WAV files to 320kbps MP3 before uploading. Non-musical recordings without instruments or melody (phone calls, voice memos) are automatically filtered out. (Cold-start server wakeups on the first run may take 10–20 seconds.)',
  },
  {
    id: 'q4',
    q: 'Q4. Will my score improve if I revise the mix and re-upload the same song?',
    a: 'Yes! Once you refine vocal balance, low-end mud, and master loudness following the AI Sound Doctor prescriptions and re-upload, both your Mixing & Sound Quality score and Overall Hit Score will reflect the upgrade.',
  },
  {
    id: 'q5',
    q: 'Q5. How do Daily Free Passes and Mission 🐚 Shells work?',
    a: 'Every midnight (KST), your Daily Free Pass resets with 10 Track Analyses, 1 Free Full AI Mastering (+ mission bonuses), 1 Free Deep Coach Audition, and unlimited Rhyme Checker & 30s A/B previews. Complete missions in-app (Check-in, Track Analysis, Rhyme Checker) or on our unified web hub (kkiriplug.com) to collect Mission Shells (up to 20 cap, 30-day FIFO validity) for extra Mastering (2 🐚), extra Deep Coach (3 🐚), Multi-Track Title Picker (3 🐚), and AI Cover Art (5 🐚, 1/day).',
  },
];

const GUIDE_STEPS_KO = [
  {
    id: 'single',
    tab: 'single',
    title: 'STEP 1 · 1곡 정밀 분석 & 사운드 닥터 / Deep Coach',
    bullets: [
      '음원을 업로드하면 듀얼 브레인 히트 점수와 프로 스튜디오 음향 계측, 하이라이트·숏폼 킬링파트를 무료로 분석합니다.',
      "결과 화면의 무료 'AI 사운드 닥터'가 핵심 개선 포인트를 1줄씩 짚어주며, 실측 기반 믹싱·마스터링 처방과 하이라이트 청음 코멘트는 'Deep Coach (매일 1회 무료 · 추가 🐚 3개)'에서 받아보세요.",
      '우측 상단 [리포트 카드 저장 (PNG)] 버튼으로 인스타 스토리용 인증 카드를 소장할 수 있습니다.',
    ],
  },
  {
    id: 'master',
    tab: 'master',
    title: 'STEP 2 · AI 마스터링 (KKIRI MASTER)',
    bullets: [
      '밸런스·펀치·선명 3가지 질감과 3단계 음압 강도를 고르고 하이라이트 30초 Before/After A/B 비교를 먼저 들어보세요.',
      '귀로 직접 듣고 마음에 들 때만 풀버전 MP3 320k 또는 무손실 WAV 48kHz(매일 1회 무료 · 미션 시 추가 +1회 · 이후 🐚 2개)를 저장할 수 있습니다.',
    ],
  },
  {
    id: 'title',
    tab: 'title',
    title: 'STEP 3 · 다중 분석 / 타이틀곡 선정 (프로듀서 보드)',
    bullets: [
      '앨범 수록곡이나 여러 버전의 데모(2~10곡)를 한 번에 올려 비교해 보세요. 대중성·사운드 완성도·숏폼 후킹력을 종합 비교해 1위 타이틀곡을 선정해 드립니다.',
    ],
  },
  {
    id: 'cover',
    tab: 'cover',
    title: 'STEP 4 · AI 앨범 커버 스튜디오',
    bullets: [
      '마켓 → 장르·스타일 → 타이틀·장면 4단계 선택만으로 고해상도 앨범 아트워크 3종을 생성하고, 결과 화면에서 실시간 3000px 타이포·필름 마감 필터를 적용해 유통사용(3000px) 및 릴스용(9:16) PNG로 저장하세요.',
    ],
  },
  {
    id: 'rhyme',
    tab: 'rhyme',
    title: 'STEP 5 · AI 데모 라임 코라이터',
    bullets: [
      '최대 16마디(1절 분량) 가사를 붙여넣으면 실시간 라임 맵과 자연스러운 라임 단어 추천을 무료로 받아볼 수 있습니다.',
    ],
  },
];

const GUIDE_STEPS_EN = [
  {
    id: 'single',
    tab: 'single',
    title: 'STEP 1 · Single Track Analysis, Sound Doctor & Deep Coach',
    bullets: [
      'Upload a track for free Dual-Brain Hit scoring, Pro Studio audio metering, highlight & short-form hook tracking.',
      'Get free 1-line improvement takeaways from AI Sound Doctor, or unlock Deep Coach (1 Free daily · then 3 🐚) for highlight ear audition, timestamp notes, and studio-calibrated mix/mastering parameter prescriptions.',
      'Export a shareable studio card via [Save Report Card (PNG)].',
    ],
  },
  {
    id: 'master',
    tab: 'master',
    title: 'STEP 2 · KKIRI MASTER (AI Mastering)',
    bullets: [
      'Audition 30-second Before / After A/B masters across Balanced, Punch, and Bright characters with 3 loudness intensities.',
      'Export full-track 320kbps MP3 or 48kHz lossless WAV (1 Free daily + mission bonuses · then 2 🐚) only when your ears love the result.',
    ],
  },
  {
    id: 'title',
    tab: 'title',
    title: 'STEP 3 · Multi-Track Title Picker (Producer Board)',
    bullets: [
      'Compare 2 to 10 album demos at once across commercial appeal, mix readiness, and short-form hook power.',
    ],
  },
  {
    id: 'cover',
    tab: 'cover',
    title: 'STEP 4 · AI Cover Art Studio',
    bullets: [
      'Step through Market → Style → Title & Scene to generate 3 high-resolution album covers, customize 3000px lossless typography and film finishing live, and export 3000px square or 9:16 PNG.',
    ],
  },
  {
    id: 'rhyme',
    tab: 'rhyme',
    title: 'STEP 5 · AI Demo Rhyme Co-Writer',
    bullets: [
      'Paste up to 16 bars (1 full verse) of demo lyrics to map live rhyme flows and discover tighter rhyme words.',
      'Leave "?" at the end of an unfinished bar or tap any line to swap in word ideas and refine endings inline.',
    ],
  },
];

export default function App() {
  const [user, setUser] = useState(null);
  const [wallet, setWallet] = useState(null);
  const [hubEconomy, setHubEconomy] = useState(null);
  const [economyLoading, setEconomyLoading] = useState(false);
  const [shellToast, setShellToast] = useState('');
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [shellShopOpen, setShellShopOpen] = useState(false);
  const [shellShopHint, setShellShopHint] = useState(null);
  const [activeStudioTab, _setActiveStudioTab] = useState('single');
  const [visitedTabs, setVisitedTabs] = useState({ single: true });
  const setActiveStudioTab = (nextTab) => {
    _setActiveStudioTab(nextTab);
    setVisitedTabs((prev) => (prev[nextTab] ? prev : { ...prev, [nextTab]: true }));
  };
  const [singleViewStep, setSingleViewStep] = useState('input');
  const [whatsNewOpen, setWhatsNewOpen] = useState(false);
  const [myPageOpen, setMyPageOpen] = useState(false);
  const [myPageView, setMyPageView] = useState('home');
  const [showMyPageEngSpec, setShowMyPageEngSpec] = useState(false);
  const [openFaqId, setOpenFaqId] = useState('q1');
  const [copyNotice, setCopyNotice] = useState('');
  const [confirmClearAll, setConfirmClearAll] = useState(false);
  const [deleteAccountOpen, setDeleteAccountOpen] = useState(false);
  const [deleteAccountChecked, setDeleteAccountChecked] = useState(false);
  const [deleteAccountLoading, setDeleteAccountLoading] = useState(false);
  const [deleteAccountError, setDeleteAccountError] = useState('');
  const [exitModalOpen, setExitModalOpen] = useState(false);
  const [welcomeModal, setWelcomeModal] = useState(null);
  const [pendingTrackAction, setPendingTrackAction] = useState(null);
  const [masterIncomingTrack, setMasterIncomingTrack] = useState(null);
  const [coverIncomingTrack, setCoverIncomingTrack] = useState(null);
  const [singleStepDone, setSingleStepDone] = useState(false);
  const [masterStepDone, setMasterStepDone] = useState(false);
  const [prewarmedMaster, setPrewarmedMaster] = useState(null);
  const prewarmTimerRef = useRef(null);
  const prewarmAbortRef = useRef(null);

  const cancelMasterPrewarm = () => {
    if (prewarmTimerRef.current) {
      clearTimeout(prewarmTimerRef.current);
      prewarmTimerRef.current = null;
    }
    if (prewarmAbortRef.current) {
      prewarmAbortRef.current.abort();
      prewarmAbortRef.current = null;
    }
  };

  useEffect(() => {
    return () => {
      if (prewarmTimerRef.current) clearTimeout(prewarmTimerRef.current);
      if (prewarmAbortRef.current) prewarmAbortRef.current.abort();
    };
  }, []);

  const handleTrackAnalyzed = (trackPayload) => {
    setSingleStepDone(true);
    cancelMasterPrewarm();

    const targetFile = trackPayload?.file;
    if (!(targetFile instanceof File)) return;

    const hl = trackPayload?.highlightOffset ?? null;
    const masterPid = trackPayload?.masterPreviewId || '';
    const fileKey = makeMasterTrackKey(targetFile, hl);
    const shouldPrewarm = ENABLE_AUTO_MASTER_PREWARM && (Boolean(masterPid) || targetFile.size <= MAX_PREWARM_FILE_BYTES);

    setPrewarmedMaster({
      fileKey,
      file: targetFile,
      fileName: trackPayload.fileName || targetFile.name,
      highlightOffset: hl,
      masterPreviewId: masterPid,
      style: 'balanced',
      intensity: 'standard',
      status: shouldPrewarm ? 'loading' : 'idle',
      previewData: null,
      ts: Date.now(),
    });

    if (!shouldPrewarm) return;

    prewarmTimerRef.current = setTimeout(async () => {
      prewarmTimerRef.current = null;
      const ctrl = new AbortController();
      prewarmAbortRef.current = ctrl;

      const sendPrewarm = async (usePid) => {
        const fd = new FormData();
        fd.append('style', 'balanced');
        fd.append('intensity', 'standard');
        if (usePid && masterPid) {
          fd.append('preview_id', masterPid);
        } else {
          fd.append('file', targetFile);
          if (hl !== null && hl !== undefined && Number.isFinite(Number(hl))) {
            fd.append('highlight_offset', String(hl));
          }
        }
        return fetch(`${API_BASE_URL}/api/master-preview`, {
          method: 'POST',
          body: fd,
          signal: ctrl.signal,
        });
      };

      try {
        let res = await sendPrewarm(Boolean(masterPid));
        if (masterPid && res.status === 404 && targetFile.size <= MAX_PREWARM_FILE_BYTES) {
          res = await sendPrewarm(false);
        }
        const data = await res.json().catch(() => null);
        if (!res.ok || !data) {
          throw new Error('prewarm_failed');
        }
        setPrewarmedMaster((prev) =>
          prev?.fileKey === fileKey
            ? { ...prev, status: 'ready', previewData: data, masterPreviewId: data.preview_id || masterPid }
            : prev
        );
      } catch (err) {
        if (err?.name === 'AbortError') return;
        setPrewarmedMaster((prev) =>
          prev?.fileKey === fileKey ? { ...prev, status: 'error' } : prev
        );
      } finally {
        if (prewarmAbortRef.current === ctrl) {
          prewarmAbortRef.current = null;
        }
      }
    }, 900);
  };

  const handleOpenMasterWithTrack = (trackPayload) => {
    if (trackPayload?.file) {
      setMasterIncomingTrack((prev) => ({ ...trackPayload, ts: (prev?.ts || 0) + 1 }));
    }
    setActiveStudioTab('master');
  };

  const handleOpenCoverWithTrack = (trackPayload = null) => {
    if (trackPayload) {
      setCoverIncomingTrack({ ...trackPayload, ts: Date.now() });
    } else {
      setCoverIncomingTrack({ fileName: '', ts: Date.now() });
    }
    setActiveStudioTab('cover');
  };
  const [lang, setLang] = useState(() => getInitialLang());
  const isEn = lang === 'en';
  const langRef = useRef(lang);
  const syncingRef = useRef(false);
  const syncedUserIdRef = useRef(null);

  const [splashState, setSplashState] = useState(() => {
    try {
      return sessionStorage.getItem('kkiri_boot_splash_shown') === '1' ? 'done' : 'visible';
    } catch {
      return 'visible';
    }
  });

  const [history, setHistory] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(HISTORY_STORAGE_KEY) || '[]');
      if (!Array.isArray(saved)) return [];
      return saved
        .filter((item) => item && item.data)
        .slice(0, MAX_HISTORY_ITEMS)
        .map((item) => ({
          ...item,
          dateLabel:
            item.dateLabel ||
            formatHistoryDateLabel(item.createdAt || (typeof item.id === 'number' ? item.id : '')) ||
            item.timestamp ||
            '',
        }));
    } catch {
      return [];
    }
  });
  const historyRef = useRef(history);

  useEffect(() => {
    historyRef.current = history;
  }, [history]);

  useEffect(() => {
    langRef.current = lang;
  }, [lang]);

  // 앱 첫 실행 스플래시 (세션 1회) + 백엔드 슬립 미리 깨우기
  useEffect(() => {
    if (splashState !== 'visible') return;
    fetch(`${API_BASE_URL}/`).catch(() => {});
    const timer = setTimeout(() => setSplashState('fading'), 950);
    return () => clearTimeout(timer);
  }, [splashState]);

  useEffect(() => {
    if (splashState !== 'fading') return;
    const timer = setTimeout(() => {
      try {
        sessionStorage.setItem('kkiri_boot_splash_shown', '1');
      } catch { /* ignore */ }
      setSplashState('done');
    }, 330);
    return () => clearTimeout(timer);
  }, [splashState]);

  useEffect(() => {
    if (splashState !== 'done') return undefined;
    let cancelled = false;
    const loadLoadingWebp = () => {
      if (cancelled) return;
      const img = new Image();
      img.src = '/kkiri-loading.webp';
    };
    if (typeof window !== 'undefined' && typeof window.requestIdleCallback === 'function') {
      const idleId = window.requestIdleCallback(loadLoadingWebp, { timeout: 2500 });
      return () => {
        cancelled = true;
        window.cancelIdleCallback?.(idleId);
      };
    }
    const timer = setTimeout(loadLoadingWebp, 1200);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [splashState]);

  const persistHistoryLocal = (list, latestData = null) => {
    try {
      localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(list));
    } catch { /* ignore quota errors */ }
    if (latestData) {
      try {
        localStorage.setItem('anr_last_active_result', JSON.stringify(latestData));
      } catch { /* ignore */ }
    }
  };

  // 로그인 유저의 클라우드 분석 기록(analysis_history, 최대 20개) 동기화
  useEffect(() => {
    if (!supabase || !user?.id) return;
    let cancelled = false;
    supabase
      .from('analysis_history')
      .select('*')
      .eq('user_id', user.id)
      .order('created_at', { ascending: false })
      .limit(MAX_HISTORY_ITEMS)
      .then(({ data: rows }) => {
        if (cancelled || !rows || rows.length === 0) return;
        const cloudItems = rows
          .filter((r) => r.report_json)
          .map((r) => ({
            id: r.id,
            cloudId: r.id,
            createdAt: r.created_at,
            dateLabel: formatHistoryDateLabel(r.created_at),
            timestamp: new Date(r.created_at).toLocaleTimeString('ko-KR', {
              hour: '2-digit',
              minute: '2-digit',
            }),
            data: r.report_json,
          }));
        if (cloudItems.length > 0) {
          historyRef.current = cloudItems;
          setHistory(cloudItems);
          persistHistoryLocal(cloudItems);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [user?.id]);

  const handleSaveHistory = (data) => {
    if (!data) return null;
    const now = new Date();
    const nowMs = now.getTime();
    const currentList = historyRef.current;
    const latest = currentList[0];

    if (latest?.data) {
      const latestMs = latest.createdAt ? new Date(latest.createdAt).getTime() : 0;
      const sameName = latest.data.file_name === data.file_name;
      const sameOverall = extractMetrics(latest.data).overall === extractMetrics(data).overall;
      if (sameName && sameOverall && latestMs > 0 && nowMs - latestMs < 10000) {
        return latest.id;
      }
    }

    const localId = `local_${nowMs}_${Math.random().toString(36).slice(2, 7)}`;
    const newEntry = {
      id: localId,
      cloudId: null,
      createdAt: now.toISOString(),
      dateLabel: formatHistoryDateLabel(now),
      timestamp: now.toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' }),
      data,
    };

    const updated = [newEntry, ...currentList].slice(0, MAX_HISTORY_ITEMS);
    historyRef.current = updated;
    setHistory(updated);
    persistHistoryLocal(updated, data);

    if (supabase && user?.id) {
      supabase
        .from('analysis_history')
        .insert({
          user_id: user.id,
          file_name: data.file_name || 'Unknown Track',
          detected_genre: data.detected_genre || data.genre || 'pop',
          genre_score: data.dual_scores?.genre_score ?? data.dual_brain?.final_hit_score ?? 0,
          global_score: data.dual_scores?.global_score ?? 0,
          report_json: data,
        })
        .select('id')
        .maybeSingle()
        .then(({ data: inserted }) => {
          if (inserted?.id) {
            setHistory((prev) => {
              const next = prev.map((item) =>
                item.id === localId ? { ...item, cloudId: inserted.id } : item
              );
              historyRef.current = next;
              persistHistoryLocal(next);
              return next;
            });
          }
        });
    }

    return localId;
  };

  const handleUpdateHistory = (entryId, nextData) => {
    if (!nextData) return;
    const currentList = historyRef.current;
    let targetEntry = null;
    const updated = currentList.map((item, idx) => {
      const matched =
        (entryId !== null && entryId !== undefined && String(item.id) === String(entryId)) ||
        ((entryId === null || entryId === undefined) && idx === 0 && item.data?.file_name === nextData.file_name);
      if (matched) {
        targetEntry = item;
        return { ...item, data: nextData };
      }
      return item;
    });
    if (!targetEntry) return;
    historyRef.current = updated;
    setHistory(updated);
    persistHistoryLocal(updated, nextData);

    if (supabase && user?.id) {
      const dbId =
        targetEntry.cloudId ?? (!String(targetEntry.id || '').startsWith('local_') ? targetEntry.id : null);
      if (dbId !== null && dbId !== undefined) {
        supabase
          .from('analysis_history')
          .update({ report_json: nextData })
          .eq('id', dbId)
          .eq('user_id', user.id)
          .then(() => {});
      }
    }
  };

  const handleDeleteHistoryItem = (entryId) => {
    const currentList = historyRef.current;
    const target = currentList.find((item) => String(item.id) === String(entryId));
    const updated = currentList.filter((item) => String(item.id) !== String(entryId));
    historyRef.current = updated;
    setHistory(updated);
    persistHistoryLocal(updated);

    try {
      const last = JSON.parse(localStorage.getItem('anr_last_active_result') || 'null');
      if (target?.data?.file_name && last?.file_name === target.data.file_name) {
        if (updated[0]?.data) {
          localStorage.setItem('anr_last_active_result', JSON.stringify(updated[0].data));
        } else {
          localStorage.removeItem('anr_last_active_result');
        }
      }
    } catch { /* ignore */ }

    if (supabase && user?.id && target) {
      const dbId =
        target.cloudId ?? (!String(target.id || '').startsWith('local_') ? target.id : null);
      if (dbId !== null && dbId !== undefined) {
        supabase
          .from('analysis_history')
          .delete()
          .eq('id', dbId)
          .eq('user_id', user.id)
          .then(() => {});
      }
    }
  };

  const handleClearAllHistory = () => {
    historyRef.current = [];
    setHistory([]);
    setConfirmClearAll(false);
    try {
      localStorage.removeItem(HISTORY_STORAGE_KEY);
      localStorage.removeItem('anr_last_active_result');
    } catch { /* ignore */ }
    if (supabase && user?.id) {
      supabase
        .from('analysis_history')
        .delete()
        .eq('user_id', user.id)
        .then(() => {});
    }
  };

  const handleChangeLang = (nextLang) => {
    const normalized = nextLang === 'en' ? 'en' : 'ko';
    setLang(normalized);
    setStoredLang(normalized);
  };

  const openMyPage = () => {
    setConfirmClearAll(false);
    setDeleteAccountOpen(false);
    setDeleteAccountChecked(false);
    setDeleteAccountError('');
    setMyPageView('home');
    setMyPageOpen(true);
  };

  const openMyPageTracks = () => {
    setConfirmClearAll(false);
    setDeleteAccountOpen(false);
    setDeleteAccountChecked(false);
    setDeleteAccountError('');
    setMyPageView('tracks');
    setMyPageOpen(true);
  };

  const closeMyPage = () => {
    setConfirmClearAll(false);
    setDeleteAccountOpen(false);
    setDeleteAccountChecked(false);
    setDeleteAccountError('');
    setMyPageOpen(false);
    setMyPageView('home');
  };

  const openShellShop = (hint = null) => {
    setShellShopHint(hint);
    setShellShopOpen(true);
  };

  const closeShellShop = () => {
    setShellShopOpen(false);
    setShellShopHint(null);
  };

  // 모바일 뒤로가기 통합 가드 (1개의 히스토리 가드 엔트리로 계층 복귀 및 종료 팝업 제어)
  const navStateRef = useRef({
    shellShopOpen,
    myPageOpen,
    myPageView,
    authModalOpen,
    whatsNewOpen,
    welcomeModalOpen: Boolean(welcomeModal),
    exitModalOpen,
    activeStudioTab,
    singleViewStep,
  });
  const guardArmedRef = useRef(false);
  const allowExitRef = useRef(false);

  useEffect(() => {
    navStateRef.current = {
      shellShopOpen,
      myPageOpen,
      myPageView,
      authModalOpen,
      whatsNewOpen,
      welcomeModalOpen: Boolean(welcomeModal),
      exitModalOpen,
      activeStudioTab,
      singleViewStep,
    };
  }, [shellShopOpen, myPageOpen, myPageView, authModalOpen, whatsNewOpen, welcomeModal, exitModalOpen, activeStudioTab, singleViewStep]);

  const armHistoryGuard = () => {
    if (guardArmedRef.current || allowExitRef.current) return;
    try {
      window.history.pushState({ kkiriGuard: 'root' }, '');
      guardArmedRef.current = true;
    } catch { /* ignore */ }
  };

  useEffect(() => {
    armHistoryGuard();

    const handlePointerGesture = () => {
      if (!guardArmedRef.current && !navStateRef.current.exitModalOpen && !allowExitRef.current) {
        armHistoryGuard();
      }
    };

    const handlePopState = () => {
      if (allowExitRef.current) return;
      guardArmedRef.current = false;
      const s = navStateRef.current;

      if (s.exitModalOpen) {
        allowExitRef.current = true;
        setExitModalOpen(false);
        return;
      }
      if (s.shellShopOpen) {
        setShellShopOpen(false);
        setShellShopHint(null);
        armHistoryGuard();
        return;
      }
      if (s.welcomeModalOpen) {
        setWelcomeModal(null);
        armHistoryGuard();
        return;
      }
      if (s.myPageOpen && s.myPageView !== 'home') {
        setConfirmClearAll(false);
        setMyPageView('home');
        armHistoryGuard();
        return;
      }
      if (s.myPageOpen || s.authModalOpen || s.whatsNewOpen) {
        setConfirmClearAll(false);
        setMyPageOpen(false);
        setMyPageView('home');
        setAuthModalOpen(false);
        setWhatsNewOpen(false);
        armHistoryGuard();
        return;
      }
      if (s.activeStudioTab === 'single' && s.singleViewStep === 'result') {
        setSingleViewStep('input');
        armHistoryGuard();
        return;
      }
      if (s.activeStudioTab !== 'single') {
        setActiveStudioTab('single');
        armHistoryGuard();
        return;
      }

      setExitModalOpen(true);
    };

    window.addEventListener('pointerdown', handlePointerGesture, { passive: true });
    window.addEventListener('popstate', handlePopState);
    return () => {
      window.removeEventListener('pointerdown', handlePointerGesture);
      window.removeEventListener('popstate', handlePopState);
    };
  }, []);

  const handleStayInStudio = () => {
    setExitModalOpen(false);
    armHistoryGuard();
  };

  const handleConfirmExitApp = () => {
    allowExitRef.current = true;
    setExitModalOpen(false);
    try {
      window.close();
    } catch { /* ignore */ }
    window.history.back();
    setTimeout(() => {
      allowExitRef.current = false;
    }, 600);
  };

  // 유저 로그인 시 통합 일일 패스·미션 조개(/api/hub/economy) 동기화 및 구 지갑 자동 이관
  const applyHubEconomyPayload = (nextEcon) => {
    if (!nextEcon || typeof nextEcon !== 'object') return;
    setHubEconomy(nextEcon);
    if (nextEcon.mission_shells !== undefined && nextEcon.mission_shells !== null) {
      setWallet((prev) => ({
        ...(prev || {}),
        tokens: Number(nextEcon.mission_shells),
      }));
    }
  };

  const refreshHubEconomy = async () => {
    if (!supabase) return null;
    setEconomyLoading(true);
    try {
      const accessToken = await getFreshAccessToken();
      if (!accessToken) return null;
      const res = await fetch(`${API_BASE_URL}/api/hub/economy`, {
        headers: { Authorization: `Bearer ${accessToken}` },
      });
      if (!res.ok) return null;
      const data = await res.json().catch(() => null);
      if (data) applyHubEconomyPayload(data);
      return data;
    } catch {
      return null;
    } finally {
      setEconomyLoading(false);
    }
  };

  const syncUserProfileAndAttendance = async (currentUser) => {
    if (!supabase || !currentUser || syncingRef.current) return;
    if (syncedUserIdRef.current === currentUser.id) return;
    syncingRef.current = true;
    syncedUserIdRef.current = currentUser.id;

    try {
      const fallbackName =
        currentUser.user_metadata?.full_name ||
        currentUser.email?.split('@')[0] ||
        'Producer';

      setWallet((prev) => ({
        ...(prev || {}),
        user_id: currentUser.id,
        display_name: fallbackName,
        tokens: Number(prev?.tokens ?? 0),
      }));

      // 1) 통합 허브 경제 동기화 (/api/hub/economy 내부에서 구 user_wallets -> hub_mission_wallets 1회 자동 이관 포함)
      const econ = await refreshHubEconomy();
      if (econ) {
        setWallet({
          user_id: currentUser.id,
          display_name: fallbackName,
          tokens: Number(econ.mission_shells ?? 0),
        });
        return;
      }

      // 2) 백엔드 슬립/오프라인 시 폴백 조회
      const { data: hubWallet } = await supabase
        .from('hub_mission_wallets')
        .select('user_id, tokens')
        .eq('user_id', currentUser.id)
        .maybeSingle();

      if (hubWallet) {
        setWallet({
          user_id: currentUser.id,
          display_name: fallbackName,
          tokens: Number(hubWallet.tokens ?? 0),
        });
      }
    } catch (err) {
      syncedUserIdRef.current = null;
      console.warn('프로필/조개 토큰 동기화 예외:', err);
    } finally {
      syncingRef.current = false;
    }
  };

  useEffect(() => {
    if (!supabase) return;

    supabase.auth.getSession().then(({ data: { session } }) => {
      const currentUser = session?.user ?? null;
      setUser(currentUser);
      if (currentUser) {
        syncUserProfileAndAttendance(currentUser);
      }
    });

    const { data: authListener } = supabase.auth.onAuthStateChange((_event, session) => {
      const currentUser = session?.user ?? null;
      setUser(currentUser);
      if (currentUser) {
        syncUserProfileAndAttendance(currentUser);
      } else {
        syncedUserIdRef.current = null;
        setWallet(null);
        setHubEconomy(null);
        setWelcomeModal(null);
        setShellToast('');
      }
    });

    return () => {
      authListener?.subscription?.unsubscribe();
    };
  }, []);

  const handleLogout = async () => {
    if (!supabase) return;
    await supabase.auth.signOut();
    syncedUserIdRef.current = null;
    setUser(null);
    setWallet(null);
    setHubEconomy(null);
    setWelcomeModal(null);
    setShellToast('');
    setDeleteAccountOpen(false);
    setDeleteAccountChecked(false);
    setDeleteAccountError('');
  };

  const handleDeleteAccount = async () => {
    if (!supabase || !user || !deleteAccountChecked || deleteAccountLoading) return;
    setDeleteAccountLoading(true);
    setDeleteAccountError('');
    try {
      const token = await getFreshAccessToken();
      if (!token) {
        setDeleteAccountError(
          isEn
            ? 'Your login session has expired. Please sign in again and retry.'
            : '로그인 세션이 만료되었습니다. 다시 로그인한 뒤 시도해 주세요.'
        );
        return;
      }

      const res = await fetch(`${API_BASE_URL}/api/auth/delete-account`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ lang }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setDeleteAccountError(
          data?.detail ||
            (isEn
              ? 'Failed to delete account. Please try again shortly.'
              : '회원 탈퇴 처리 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.')
        );
        return;
      }

      try {
        localStorage.removeItem(HISTORY_STORAGE_KEY);
        localStorage.removeItem('anr_last_active_result');
        localStorage.removeItem(`kkiri_welcome_seen_${user.id}`);
      } catch { /* ignore */ }
      historyRef.current = [];
      setHistory([]);
      await supabase.auth.signOut({ scope: 'local' }).catch(() => {});
      syncedUserIdRef.current = null;
      setUser(null);
      setWallet(null);
      setHubEconomy(null);
      setWelcomeModal(null);
      closeMyPage();
      setShellToast(
        isEn
          ? 'Your account and data have been permanently deleted.'
          : '회원 탈퇴 및 계정 데이터 삭제가 완료되었습니다.'
      );
      setTimeout(() => setShellToast(''), 5000);
    } catch {
      setDeleteAccountError(
        isEn
          ? 'Network error while deleting account. Please check your connection.'
          : '네트워크 오류로 탈퇴 요청에 실패했습니다. 잠시 후 다시 시도해 주세요.'
      );
    } finally {
      setDeleteAccountLoading(false);
    }
  };

  const userDisplayName =
    wallet?.display_name ||
    user?.user_metadata?.full_name ||
    user?.email?.split('@')[0] ||
    'Producer';

  const handleOpenKakaoSupport = async () => {
    let recentTrackLine = langRef.current === 'en' ? 'None' : '없음';
    try {
      const saved = JSON.parse(localStorage.getItem('anr_last_active_result') || 'null');
      if (saved) {
        const trackName = saved.file_name || 'Unknown';
        const scoreVal = saved.dual_scores?.genre_score ?? saved.dual_brain?.final_hit_score ?? '-';
        const genreVal = (saved.detected_genre || saved.genre || '-').toUpperCase();
        recentTrackLine = `${trackName} (${scoreVal}${langRef.current === 'en' ? ' pts' : '점'} / ${genreVal})`;
      }
    } catch { /* ignore */ }

    const diagText = (langRef.current === 'en'
      ? [
          '[KKIRI AI Studio 1:1 Support Diagnostics]',
          `• Producer: ${user ? userDisplayName : 'Guest (Not Signed In)'}`,
          `• Shell Balance: ${user ? `${wallet?.tokens ?? 0}` : 'Guest'}`,
          `• Last Analyzed Track: ${recentTrackLine}`,
          `• Device: ${navigator.userAgent}`,
        ]
      : [
          '[KKIRI AI 스튜디오 1:1 문의 진단 정보]',
          `• 닉네임: ${user ? userDisplayName : '비로그인 게스트'}`,
          `• 보유 조개: ${user ? `${wallet?.tokens ?? 0}개` : '비로그인'}`,
          `• 최근 분석 곡: ${recentTrackLine}`,
          `• 접속 기기: ${navigator.userAgent}`,
        ]
    ).join('\n');

    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(diagText);
      }
    } catch { /* ignore clipboard errors */ }

    setCopyNotice(
      langRef.current === 'en'
        ? 'Diagnostic info copied! Paste it into the KakaoTalk support chat window.'
        : '문의용 진단 정보가 복사되었습니다! 열린 카카오톡 창에 붙여넣기 해주세요.'
    );
    setTimeout(() => setCopyNotice(''), 5000);
    window.open(KAKAO_OPENCHAT_URL, '_blank', 'noopener,noreferrer');
  };

  const handleConsumeShells = async (cost = 3) => {
    if (!supabase || !user) return false;
    const { data: rpcRes, error: rpcErr } = await supabase.rpc('consume_shells', { p_cost: cost });
    if (!rpcErr && rpcRes && rpcRes.ok) {
      setWallet((prev) => ({ ...(prev || {}), tokens: Number(rpcRes.tokens ?? 0) }));
      return true;
    }
    return false;
  };

  const handleSyncShellTokens = (nextTokens) => {
    if (nextTokens === null || nextTokens === undefined) return;
    setWallet((prev) => ({ ...(prev || {}), tokens: Number(nextTokens) }));
  };

  const handleCompleteRhymeMission = async () => {
    if (!supabase || !user) return;
    try {
      const token = await getFreshAccessToken();
      if (!token) return;
      const res = await fetch(`${API_BASE_URL}/api/hub/missions/rhyme_checker/complete`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await res.json().catch(() => null);
      if (data?.economy) {
        applyHubEconomyPayload(data.economy);
      }
      if (data && !data.already_completed && Number(data.awarded_shells || 0) > 0) {
        const bal = data.economy?.mission_shells ?? 0;
        setShellToast(
          langRef.current === 'en'
            ? `✍️ Rhyme Checker mission complete! +${data.awarded_shells} 🐚 (Balance: ${bal})`
            : `✍️ 라임 체커 미션 완료! 미션 조개 +${data.awarded_shells}개 지급 (보유 ${bal}/20개)`
        );
        setTimeout(() => setShellToast(''), 5500);
      }
    } catch { /* ignore background mission sync */ }
  };

  const handleAnalysisShellReward = (reward) => {
    if (!reward) return;
    const nextTokens = Number(reward.tokens ?? 0);
    if (reward.tokens !== undefined && reward.tokens !== null) {
      setWallet((prev) => ({ ...(prev || {}), tokens: nextTokens }));
    }
    if (reward.awarded) {
      const added = Number(reward.shells_added || 1);
      const bonusMaster = Number(reward.master_bonus_added || 0);
      setShellToast(
        langRef.current === 'en'
          ? `🐚 Daily track mission complete! +${added} 🐚${bonusMaster > 0 ? ` & +${bonusMaster} Free Mastering` : ''}! (Balance: ${nextTokens})`
          : `🐚 1곡 분석 미션 완료! 미션 조개 +${added}개${bonusMaster > 0 ? ` · 마스터링 무료 +${bonusMaster}회` : ''} 지급! (보유 ${nextTokens}/20개)`
      );
      setTimeout(() => setShellToast(''), 6000);
    }
  };

  const faqItems = isEn ? FAQ_ITEMS_EN : FAQ_ITEMS_KO;
  const guideSteps = isEn ? GUIDE_STEPS_EN : GUIDE_STEPS_KO;

  return (
    <div className="studio-wrapper">
      {splashState !== 'done' && (
        <div
          className={`kkiri-boot-splash ${splashState === 'fading' ? 'fade-out' : ''}`}
          role="status"
          aria-live="polite"
        >
          <div className="kkiri-splash-avatar-wrap">
            <img src={MASCOT_URL} alt="KKIRI" />
          </div>
          <span className="kkiri-splash-badge">KKIRI AI SOUND PRODUCER</span>
          <div className="kkiri-splash-title">KKIRI AI</div>
          <div className="kkiri-splash-sub">
            {isEn
              ? 'KKIRI is warming up the AI audio studio...'
              : 'KKIRI가 스튜디오 사운드 장비를 예열하고 있어요...'}
          </div>
          <div className="kkiri-splash-eq-row" aria-hidden="true">
            <span className="eq-bar" />
            <span className="eq-bar" />
            <span className="eq-bar" />
            <span className="eq-bar" />
            <span className="eq-bar" />
          </div>
        </div>
      )}

      <header className="studio-header">
        <div className="brand-box">
          <div className="kkiri-holo-avatar">
            <img src={MASCOT_URL} alt="KKIRI" />
          </div>
          <div>
            <div className="brand-title">
              KKIRI AI
            </div>
            <div className="brand-subtitle">
              Sound Producer
            </div>
          </div>
        </div>

        <div className="header-right-group" style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap', justifyContent: 'flex-end' }}>
          <div className="lang-toggle-pill" role="group" aria-label={isEn ? 'Language switcher' : '언어 전환'}>
            <button
              type="button"
              className={`lang-toggle-seg ${lang === 'ko' ? 'active' : ''}`}
              onClick={() => handleChangeLang('ko')}
            >
              KR
            </button>
            <span className="lang-toggle-divider" aria-hidden="true" />
            <button
              type="button"
              className={`lang-toggle-seg ${lang === 'en' ? 'active' : ''}`}
              onClick={() => handleChangeLang('en')}
            >
              EN
            </button>
          </div>
          {user ? (
            <>
              <button
                type="button"
                className="header-shell-pill"
                onClick={() => openShellShop()}
                title={isEn ? 'Daily Pass & Missions' : '오늘의 미션 · 일일 패스 열기'}
              >
                <span className="header-shell-count">
                  🐚 {hubEconomy?.mission_shells ?? wallet?.tokens ?? 0}/{hubEconomy?.max_shells ?? 20}
                </span>
                {hubEconomy?.is_admin ? (
                  <span className="header-shell-charge">ADMIN</span>
                ) : (hubEconomy?.remaining_missions_count ?? 0) > 0 ? (
                  <span className="header-shell-charge">{isEn ? 'Missions' : '미션'}</span>
                ) : null}
              </button>
              <button
                type="button"
                className="header-mypage-icon-btn"
                onClick={openMyPage}
                aria-label={isEn ? 'My Page · Support' : '마이페이지 · 고객지원'}
                title={isEn ? 'Studio Pass · Support' : '마이페이지 · 고객지원'}
              >
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
                  <circle cx="12" cy="7" r="4" />
                </svg>
              </button>
              <button type="button" className="header-logout-btn" onClick={handleLogout}>
                {isEn ? 'Sign Out' : '로그아웃'}
              </button>
            </>
          ) : (
            <>
              <button
                type="button"
                className="header-auth-btn"
                onClick={() => setAuthModalOpen(true)}
              >
                {isEn ? 'Sign In / Join' : '로그인 / 가입'}
              </button>
              <button
                type="button"
                className="header-mypage-icon-btn"
                onClick={openMyPage}
                aria-label={isEn ? 'My Page · Support' : '마이페이지 · 고객지원'}
                title={isEn ? "Support · What's New" : '마이페이지 · 고객지원'}
              >
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
                  <circle cx="12" cy="7" r="4" />
                </svg>
              </button>
            </>
          )}
        </div>
      </header>

      {/* 오늘의 🐚 조개 출석 보상 알림 배너 (로그인 유저에게만 1일 1회 노출) */}
      {shellToast && (
        <div
          style={{
            marginBottom: '10px',
            padding: '9px 14px',
            borderRadius: '10px',
            background: 'rgba(56, 189, 248, 0.14)',
            border: '1px solid rgba(56, 189, 248, 0.45)',
            color: '#e0f2fe',
            fontSize: '12px',
            fontWeight: 800,
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            gap: '8px',
          }}
        >
          <span>{shellToast}</span>
          <button
            type="button"
            onClick={() => setShellToast('')}
            style={{ background: 'none', border: 'none', color: '#7dd3fc', cursor: 'pointer', fontSize: '12px', fontWeight: 800 }}
          >
            ✕
          </button>
        </div>
      )}

      {/* 스튜디오 메인 기능 5탭 스위처 (1곡 분석 → AI 마스터링 → 타이틀 선정 → 앨범 커버 → 라임 체커) */}
      <div className="desktop-top-tabs">
        <button
          type="button"
          onClick={() => setActiveStudioTab('single')}
          style={{
            padding: '10px 6px',
            borderRadius: '9px',
            border: activeStudioTab === 'single' ? '1px solid rgba(30, 215, 96, 0.5)' : '1px solid transparent',
            background: activeStudioTab === 'single' ? 'rgba(30, 215, 96, 0.15)' : 'transparent',
            color: activeStudioTab === 'single' ? '#1ed760' : '#a1a1aa',
            fontSize: '12.5px',
            fontWeight: 850,
            cursor: 'pointer',
            transition: 'all 0.15s ease',
          }}
        >
          {isEn ? 'Single Track' : '1곡 분석'}
        </button>
        <button
          type="button"
          onClick={() => setActiveStudioTab('master')}
          style={{
            padding: '10px 6px',
            borderRadius: '9px',
            border: activeStudioTab === 'master' ? '1px solid rgba(52, 211, 153, 0.55)' : '1px solid transparent',
            background: activeStudioTab === 'master' ? 'rgba(16, 185, 129, 0.16)' : 'transparent',
            color: activeStudioTab === 'master' ? '#34d399' : '#a1a1aa',
            fontSize: '12.5px',
            fontWeight: 850,
            cursor: 'pointer',
            transition: 'all 0.15s ease',
          }}
        >
          {isEn ? 'AI Master' : 'AI 마스터링'}
        </button>
        <button
          type="button"
          onClick={() => setActiveStudioTab('title')}
          style={{
            padding: '10px 6px',
            borderRadius: '9px',
            border: activeStudioTab === 'title' ? '1px solid rgba(139, 92, 246, 0.55)' : '1px solid transparent',
            background: activeStudioTab === 'title' ? 'rgba(139, 92, 246, 0.18)' : 'transparent',
            color: activeStudioTab === 'title' ? '#e9d5ff' : '#a1a1aa',
            fontSize: '12.5px',
            fontWeight: 850,
            cursor: 'pointer',
            transition: 'all 0.15s ease',
          }}
        >
          {isEn ? 'Title Picker' : '타이틀 선정'}
        </button>
        <button
          type="button"
          onClick={() => setActiveStudioTab('cover')}
          style={{
            padding: '10px 6px',
            borderRadius: '9px',
            border: activeStudioTab === 'cover' ? '1px solid rgba(244, 114, 182, 0.55)' : '1px solid transparent',
            background: activeStudioTab === 'cover' ? 'rgba(244, 114, 182, 0.18)' : 'transparent',
            color: activeStudioTab === 'cover' ? '#f9a8d4' : '#a1a1aa',
            fontSize: '12.5px',
            fontWeight: 850,
            cursor: 'pointer',
            transition: 'all 0.15s ease',
          }}
        >
          {isEn ? 'Cover Studio' : '앨범 커버'}
        </button>
        <button
          type="button"
          onClick={() => setActiveStudioTab('rhyme')}
          style={{
            padding: '10px 6px',
            borderRadius: '9px',
            border: activeStudioTab === 'rhyme' ? '1px solid rgba(56, 189, 248, 0.55)' : '1px solid transparent',
            background: activeStudioTab === 'rhyme' ? 'rgba(56, 189, 248, 0.16)' : 'transparent',
            color: activeStudioTab === 'rhyme' ? '#7dd3fc' : '#a1a1aa',
            fontSize: '12.5px',
            fontWeight: 850,
            cursor: 'pointer',
            transition: 'all 0.15s ease',
          }}
        >
          {isEn ? 'Rhyme Checker' : '라임 체커'}
        </button>
      </div>

      {/* 3단계 핵심 발매 워크플로우 스트립 (1곡 분석 → AI 마스터링 → 앨범 커버 전용) */}
      {(activeStudioTab === 'single' || activeStudioTab === 'master' || activeStudioTab === 'cover') && (() => {
        const isSingleDone = singleStepDone || singleViewStep === 'result';
        return (
          <div
            className="studio-release-flow"
            role="navigation"
            aria-label={isEn ? 'Release workflow steps' : '음원 발매 3단계 흐름'}
          >
            <button
              type="button"
              className={`release-flow-step ${activeStudioTab === 'single' ? 'active single' : isSingleDone ? 'done' : ''}`}
              onClick={() => setActiveStudioTab('single')}
            >
              <span className="release-flow-num">{isSingleDone && activeStudioTab !== 'single' ? '✓' : '1'}</span>
              <span>{isEn ? 'Analyze' : '1곡 분석'}</span>
            </button>
            <span className="release-flow-sep" aria-hidden="true">›</span>
            <button
              type="button"
              className={`release-flow-step ${activeStudioTab === 'master' ? 'active master' : masterStepDone ? 'done' : ''}`}
              onClick={() => {
                if (activeStudioTab === 'single' && prewarmedMaster?.file) {
                  handleOpenMasterWithTrack({
                    file: prewarmedMaster.file,
                    fileName: prewarmedMaster.fileName,
                    highlightOffset: prewarmedMaster.highlightOffset,
                    masterPreviewId: prewarmedMaster.masterPreviewId,
                  });
                } else {
                  setActiveStudioTab('master');
                }
              }}
            >
              <span className="release-flow-num">{masterStepDone && activeStudioTab !== 'master' ? '✓' : '2'}</span>
              <span>{isEn ? 'AI Master' : 'AI 마스터링'}</span>
            </button>
            <span className="release-flow-sep" aria-hidden="true">›</span>
            <button
              type="button"
              className={`release-flow-step ${activeStudioTab === 'cover' ? 'active cover' : ''}`}
              onClick={() =>
                handleOpenCoverWithTrack({
                  fileName: prewarmedMaster?.fileName || '',
                })
              }
            >
              <span className="release-flow-num">3</span>
              <span>{isEn ? 'Cover Art' : '앨범 커버'}</span>
            </button>
          </div>
        );
      })()}

      <div style={{ display: activeStudioTab === 'single' ? 'block' : 'none' }}>
        <SingleAnalyzer
          user={user}
          paywallActive={false}
          freeCredits={999}
          lang={lang}
          history={history}
          shellTokens={Number(hubEconomy?.mission_shells ?? wallet?.tokens ?? 0)}
          hubEconomy={hubEconomy}
          onApplyEconomy={applyHubEconomyPayload}
          onOpenAuth={() => setAuthModalOpen(true)}
          onSyncShellTokens={handleSyncShellTokens}
          onAnalysisShellReward={handleAnalysisShellReward}
          onOpenShop={openShellShop}
          onSaveHistory={handleSaveHistory}
          onUpdateHistory={handleUpdateHistory}
          onOpenMyPageTracks={openMyPageTracks}
          onOpenMasterWithTrack={handleOpenMasterWithTrack}
          onTrackAnalyzed={handleTrackAnalyzed}
          pendingTrackAction={pendingTrackAction}
          onConsumePendingTrackAction={() => setPendingTrackAction(null)}
          viewStep={singleViewStep}
          setViewStep={setSingleViewStep}
        />
      </div>

      <div style={{ display: activeStudioTab === 'master' ? 'block' : 'none' }}>
        {visitedTabs.master && (
          <Suspense fallback={<div className="glass-panel" style={{ padding: '28px', textAlign: 'center', color: '#a1a1aa', fontSize: '13px' }}>{isEn ? 'Loading AI Mastering Studio...' : 'AI 마스터링 스튜디오 불러오는 중...'}</div>}>
            <MasteringStudio
              user={user}
              shellTokens={Number(hubEconomy?.mission_shells ?? wallet?.tokens ?? 0)}
              hubEconomy={hubEconomy}
              onApplyEconomy={applyHubEconomyPayload}
              onRefreshEconomy={refreshHubEconomy}
              lang={lang}
              incomingTrack={masterIncomingTrack}
              prewarmedMaster={prewarmedMaster}
              onConsumeIncomingTrack={() => setMasterIncomingTrack(null)}
              onCancelPrewarm={cancelMasterPrewarm}
              onMasterReady={() => setMasterStepDone(true)}
              onOpenCoverWithTrack={handleOpenCoverWithTrack}
              onOpenAuth={() => setAuthModalOpen(true)}
              onSyncShellTokens={handleSyncShellTokens}
              onOpenShop={openShellShop}
            />
          </Suspense>
        )}
      </div>

      <div style={{ display: activeStudioTab === 'rhyme' ? 'block' : 'none' }}>
        {visitedTabs.rhyme && (
          <Suspense fallback={<div className="glass-panel" style={{ padding: '28px', textAlign: 'center', color: '#a1a1aa', fontSize: '13px' }}>{isEn ? 'Loading Rhyme Studio...' : '라임 스튜디오 불러오는 중...'}</div>}>
            <RhymeChecker lang={lang} user={user} onCompleteRhymeMission={handleCompleteRhymeMission} />
          </Suspense>
        )}
      </div>

      <div style={{ display: activeStudioTab === 'title' ? 'block' : 'none' }}>
        {visitedTabs.title && (
          <Suspense fallback={<div className="glass-panel" style={{ padding: '28px', textAlign: 'center', color: '#a1a1aa', fontSize: '13px' }}>{isEn ? 'Loading Title Picker...' : '타이틀 선정 스튜디오 불러오는 중...'}</div>}>
            <TitleSelector
              lang={lang}
              user={user}
              shellTokens={Number(hubEconomy?.mission_shells ?? wallet?.tokens ?? 0)}
              hubEconomy={hubEconomy}
              onApplyEconomy={applyHubEconomyPayload}
              onOpenAuth={() => setAuthModalOpen(true)}
              onConsumeShells={handleConsumeShells}
              onSyncShellTokens={handleSyncShellTokens}
              onOpenShop={openShellShop}
            />
          </Suspense>
        )}
      </div>

      <div style={{ display: activeStudioTab === 'cover' ? 'block' : 'none' }}>
        {visitedTabs.cover && (
          <Suspense fallback={<div className="glass-panel" style={{ padding: '28px', textAlign: 'center', color: '#a1a1aa', fontSize: '13px' }}>{isEn ? 'Loading Cover Studio...' : '앨범 커버 스튜디오 불러오는 중...'}</div>}>
            <AlbumCoverStudio
              user={user}
              shellTokens={Number(hubEconomy?.mission_shells ?? wallet?.tokens ?? 0)}
              hubEconomy={hubEconomy}
              onApplyEconomy={applyHubEconomyPayload}
              lang={lang}
              isActive={activeStudioTab === 'cover'}
              incomingTrack={coverIncomingTrack}
              onConsumeIncomingTrack={() => setCoverIncomingTrack(null)}
              onOpenAuth={() => setAuthModalOpen(true)}
              onConsumeShells={handleConsumeShells}
              onSyncShellTokens={handleSyncShellTokens}
              onOpenShop={openShellShop}
            />
          </Suspense>
        )}
      </div>

      <Suspense fallback={null}>
        {authModalOpen && (
          <AuthModal
            isOpen={authModalOpen}
            apiBaseUrl={API_BASE_URL}
            lang={lang}
            onClose={() => setAuthModalOpen(false)}
            onAuthSuccess={(loggedInUser) => {
              setUser(loggedInUser);
              syncUserProfileAndAttendance(loggedInUser);
            }}
          />
        )}

        <WhatsNewModal
          forceOpen={whatsNewOpen}
          onCloseForce={() => setWhatsNewOpen(false)}
          suspendAutoOpen={splashState !== 'done' || Boolean(welcomeModal)}
          lang={lang}
        />

        {shellShopOpen && (
          <DailyMissionsModal
            isOpen={shellShopOpen}
            onClose={closeShellShop}
            user={user}
            economy={hubEconomy}
            loading={economyLoading}
            lang={lang}
            apiBaseUrl={API_BASE_URL}
            contextHint={shellShopHint}
            onOpenAuth={() => {
              closeShellShop();
              setAuthModalOpen(true);
            }}
            onApplyEconomy={applyHubEconomyPayload}
            onRefreshEconomy={refreshHubEconomy}
            onNavigateTab={(tab) => setActiveStudioTab(tab)}
          />
        )}
      </Suspense>

      {myPageOpen && (
        <div className="mypage-modal-backdrop" onClick={closeMyPage}>
          <div
            className="mypage-modal-sheet"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mypage-sheet-handle" />
            <div className="mypage-sheet-head">
              <div>
                <div style={{ fontSize: '15.5px', fontWeight: 900, color: '#ffffff' }}>
                  {myPageView === 'tracks'
                    ? (isEn ? 'Saved Track Archive' : '내 분석 곡 관리 (20곡 아카이브)')
                    : myPageView === 'faq'
                      ? (isEn ? 'Frequently Asked Questions' : '자주 묻는 질문 (FAQ)')
                      : myPageView === 'guide'
                        ? (isEn ? 'KKIRI AI Studio Guide' : 'KKIRI AI 5대 스튜디오 이용 가이드')
                        : user
                          ? (isEn ? 'Studio Pass · Support' : '마이페이지 · 고객지원')
                          : (isEn ? "Support · What's New" : '고객지원 · 새소식')}
                </div>
                <div style={{ fontSize: '11px', color: '#a1a1aa', marginTop: '2px' }}>
                  KKIRI AI Sound Producer · Help Center
                </div>
              </div>
              <button
                type="button"
                className="mypage-close-btn"
                onClick={closeMyPage}
                aria-label={isEn ? 'Close' : '닫기'}
              >
                ✕
              </button>
            </div>

            {myPageView === 'home' && (
              <>
                {/* 1) 내 프로필 & 보유 조개 지갑 */}
                <div className="mypage-pass-card">
                  <div style={{ fontSize: '11px', fontWeight: 800, color: '#1ed760', marginBottom: '6px' }}>
                    KKIRI AI Sound Producer
                  </div>
                  {user ? (
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                      <div>
                        <div style={{ fontSize: '14.5px', fontWeight: 900, color: '#ffffff' }}>
                          {isEn ? userDisplayName : `${userDisplayName} 님`}
                          {hubEconomy?.is_admin && (
                            <span style={{ marginLeft: '7px', fontSize: '10px', padding: '2px 7px', borderRadius: '999px', background: 'rgba(30,215,96,0.16)', border: '1px solid rgba(30,215,96,0.45)', color: '#4ade80' }}>
                              ADMIN 무제한
                            </span>
                          )}
                        </div>
                        <div style={{ fontSize: '11.5px', color: '#d4d4d8', marginTop: '3px' }}>
                          {isEn
                            ? 'Daily free passes reset at midnight KST · Synced with kkiriplug.com'
                            : '매일 자정 무료 일일 패스 리셋 · 통합웹(kkiriplug.com)과 실시간 연동'}
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          closeMyPage();
                          openShellShop();
                        }}
                        style={{
                          padding: '6px 12px',
                          borderRadius: '999px',
                          background: 'rgba(0, 0, 0, 0.36)',
                          border: '1px solid rgba(30, 215, 96, 0.45)',
                          color: '#1ed760',
                          fontSize: '13px',
                          fontWeight: 900,
                          cursor: 'pointer',
                        }}
                      >
                        {isEn
                          ? `🐚 ${hubEconomy?.mission_shells ?? wallet?.tokens ?? 0}/${hubEconomy?.max_shells ?? 20}`
                          : `🐚 ${hubEconomy?.mission_shells ?? wallet?.tokens ?? 0}/${hubEconomy?.max_shells ?? 20}개 · 미션 →`}
                      </button>
                    </div>
                  ) : (
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
                      <div style={{ fontSize: '12.5px', color: '#e4e4e7', fontWeight: 700 }}>
                        {isEn ? 'Sign in for daily free passes & up to 20 Mission Shells' : '로그인하면 매일 무료 일일 패스 + 미션 조개(최대 20개)'}
                      </div>
                      <button
                        type="button"
                        className="header-auth-btn"
                        onClick={() => {
                          closeMyPage();
                          setAuthModalOpen(true);
                        }}
                      >
                        {isEn ? 'Sign In / Join' : '로그인 / 가입하기'}
                      </button>
                    </div>
                  )}
                </div>

                {/* 1-2) 내 분석 곡 관리 바로가기 */}
                <button
                  type="button"
                  className="mypage-tracks-entry-card"
                  onClick={() => {
                    setConfirmClearAll(false);
                    setMyPageView('tracks');
                  }}
                >
                  <div>
                    <div style={{ fontSize: '13px', fontWeight: 900, color: '#ffffff' }}>
                      {isEn ? 'Saved Track Archive & Growth' : '내 분석 곡 관리 · 성장 트래킹'}
                    </div>
                    <div style={{ fontSize: '11px', color: '#a1a1aa', marginTop: '3px' }}>
                      {isEn
                        ? 'Open past reports, compare mix revisions, or delete tracks.'
                        : '저장된 리포트 열기 · 수정본 점수 비교 · 불필요한 곡 개별 삭제'}
                    </div>
                  </div>
                  <span className="mypage-tracks-count-pill">
                    {history.length} / {MAX_HISTORY_ITEMS} →
                  </span>
                </button>

                {/* 1-3) 공식 통합웹(kkiriplug.com) 바로가기 */}
                <button
                  type="button"
                  className="mypage-tracks-entry-card"
                  style={{ borderColor: 'rgba(56, 189, 248, 0.32)', background: 'rgba(14, 24, 38, 0.55)' }}
                  onClick={() => window.open(KKIRI_PLUG_URL, '_blank', 'noopener,noreferrer')}
                >
                  <div>
                    <div style={{ fontSize: '13px', fontWeight: 900, color: '#e0f2fe' }}>
                      {isEn ? '🌐 KKIRI Unified Web Hub (kkiriplug.com)' : '🌐 KKIRI 공식 통합웹 (kkiriplug.com)'}
                    </div>
                    <div style={{ fontSize: '11px', color: '#bae6fd', marginTop: '3px' }}>
                      {isEn
                        ? 'Same account synced · Community, Release Tools & Extra Shell Missions'
                        : '조개가 부족할 땐 통합웹 무료 미션(커뮤니티·발매검수·퀴즈)으로 조개 추가 획득 가능'}
                    </div>
                  </div>
                  <span className="mypage-tracks-count-pill" style={{ color: '#7dd3fc', borderColor: 'rgba(56,189,248,0.4)' }}>
                    {isEn ? 'Open ↗' : '열기 ↗'}
                  </span>
                </button>

                {/* 2) 새소식 다시보기 미니 배너 */}
                <div className="mypage-news-banner">
                  <span style={{ fontSize: '12px', fontWeight: 700, color: '#e4e4e7' }}>
                    {isEn ? '[Guide] KKIRI AI Official Launch & Overview' : '[안내] KKIRI AI 정식 출시 & 앱 소개 다시보기'}
                  </span>
                  <button
                    type="button"
                    className="mypage-news-open-btn"
                    onClick={() => {
                      closeMyPage();
                      setWhatsNewOpen(true);
                    }}
                  >
                    {isEn ? 'Open' : '열기'}
                  </button>
                </div>

                {/* 3-2) KKIRI 고객센터 ([자주 묻는 질문] · [이용 가이드] · 1:1 오픈카카오톡) */}
                <div className="mypage-cs-box">
                  <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                    <div className="kkiri-holo-avatar sm">
                      <img src="/icon-192.png" alt="KKIRI" />
                      <span className="kkiri-live-dot" />
                    </div>
                    <div>
                      <div style={{ fontSize: '13px', fontWeight: 900, color: '#ffffff' }}>
                        {isEn ? 'KKIRI Studio Support' : 'KKIRI 고객센터'}
                      </div>
                      <div style={{ fontSize: '11px', color: '#a1a1aa' }}>
                        {isEn
                          ? 'Browse FAQs & Studio Guides or reach 1:1 live support.'
                          : '자주 묻는 질문과 5대 스튜디오 이용 가이드를 바로 확인하세요.'}
                      </div>
                    </div>
                  </div>

                  <div className="mypage-hub-grid">
                    <button
                      type="button"
                      className="mypage-hub-card"
                      onClick={() => setMyPageView('faq')}
                    >
                      <div className="mypage-hub-title">
                        <span>{isEn ? 'FAQ' : '자주 묻는 질문'}</span>
                        <span className="mypage-hub-arrow">→</span>
                      </div>
                      <div className="mypage-hub-sub">
                        {isEn
                          ? 'Demo privacy · Scoring criteria · Upload fixes · 🐚 Shells'
                          : '미발매 보안 · 점수 산정 기준 · 업로드 오류 · 🐚 조개 안내'}
                      </div>
                    </button>

                    <button
                      type="button"
                      className="mypage-hub-card"
                      onClick={() => setMyPageView('guide')}
                    >
                      <div className="mypage-hub-title">
                        <span>{isEn ? 'Studio Guide' : '이용 가이드'}</span>
                        <span className="mypage-hub-arrow">→</span>
                      </div>
                      <div className="mypage-hub-sub">
                        {isEn
                          ? 'Master all 5 KKIRI AI Studios in 1 minute'
                          : '1분 만에 마스터하는 5대 스튜디오 단계별 가이드'}
                      </div>
                    </button>
                  </div>

                  <div style={{ fontSize: '11px', color: '#a1a1aa', lineHeight: 1.5, padding: '2px 2px 0' }}>
                    {isEn
                      ? '• For bug reports or 1:1 inquiries, clicking below copies your account & recent track diagnostics and opens KakaoTalk.'
                      : '• 버그 제보·기타 문의 시 아래 버튼을 누르면 닉네임·조개·최근 곡·기기 정보가 자동 복사되어 1:1 오픈카카오톡으로 연결됩니다.'}
                  </div>

                  {copyNotice && (
                    <div
                      style={{
                        padding: '8px 10px',
                        borderRadius: '9px',
                        background: 'rgba(30, 215, 96, 0.14)',
                        border: '1px solid rgba(30, 215, 96, 0.45)',
                        color: '#a7f3d0',
                        fontSize: '11.5px',
                        fontWeight: 700,
                      }}
                    >
                      {copyNotice}
                    </div>
                  )}

                  <button
                    type="button"
                    className="mypage-kakao-btn"
                    onClick={handleOpenKakaoSupport}
                  >
                    {isEn ? 'Open 1:1 KakaoTalk Support' : '1:1 오픈카카오톡 문의하기'}
                  </button>
                </div>

                {/* 4) 통합 엔지니어링 스펙 & 법적 고지 (각 탭 바닥에서 마이페이지로 깔끔하게 통합) */}
                <div style={{ marginTop: '4px' }}>
                  <button
                    type="button"
                    className="eng-spec-toggle-btn"
                    onClick={() => setShowMyPageEngSpec((prev) => !prev)}
                  >
                    {showMyPageEngSpec
                      ? (isEn ? 'Hide Studio Engineering Specs ▴' : '스튜디오 엔지니어링 상세 스펙 접기 ▴')
                      : (isEn ? 'View Studio Engineering Specs ▾' : '스튜디오 엔지니어링 상세 스펙 보기 ▾')}
                  </button>
                  {showMyPageEngSpec && (
                    <div className="eng-spec-content">
                      {isEn ? (
                        <>
                          <p>• <strong>Dual-Brain Scoring:</strong> Large-scale chart structure modeling combined with studio-grade acoustic metering &amp; neural audio evaluation</p>
                          <p>• <strong>KKIRI MASTER DSP:</strong> Multi-stage adaptive mastering engine (low-end mono tightening, dynamic EQ, multi-band glue, and true-peak safe limiting)</p>
                          <p>• <strong>Zero-Retention Security:</strong> Uploaded tracks and rendered masters are permanently deleted immediately after processing</p>
                        </>
                      ) : (
                        <>
                          <p>• <strong>듀얼 브레인 채점:</strong> 대규모 차트 데이터 기반 흥행 구조 분석 + 스튜디오 표준 음향 계측 및 오디오 AI 결합</p>
                          <p>• <strong>KKIRI MASTER DSP:</strong> 멀티스테이지 적응형 마스터링 엔진 (저역 모노 정돈 · 다이내믹 EQ · 멀티밴드 컴프레션 · 트루피크 세이프 리미터)</p>
                          <p>• <strong>Zero-Retention 보안:</strong> 업로드 음원과 렌더링 파일은 처리 직후 서버에서 영구 삭제됩니다</p>
                        </>
                      )}
                    </div>
                  )}
                </div>

                {user && deleteAccountOpen && (
                  <div className="mypage-delete-confirm-box" role="region" aria-label={isEn ? 'Delete account confirmation' : '회원 탈퇴 확인'}>
                    <div className="mypage-delete-confirm-title">
                      {isEn ? 'Delete your account permanently?' : '정말 회원 탈퇴하시겠어요?'}
                    </div>
                    <div className="mypage-delete-confirm-desc">
                      {isEn
                        ? `Your profile, check-ins, saved reports (${history.length}), and remaining ${hubEconomy?.mission_shells ?? wallet?.tokens ?? 0} Mission Shells will be permanently deleted right away.`
                        : `프로필·출석 기록·저장된 분석 곡(${history.length}곡)과 보유 미션 조개(${hubEconomy?.mission_shells ?? wallet?.tokens ?? 0}개)가 즉시 영구 삭제되며 복구할 수 없습니다.`}
                    </div>
                    <label className="mypage-delete-check-label">
                      <input
                        type="checkbox"
                        checked={deleteAccountChecked}
                        disabled={deleteAccountLoading}
                        onChange={(e) => setDeleteAccountChecked(e.target.checked)}
                      />
                      <span>
                        {isEn
                          ? 'I understand that remaining Shells and account data cannot be recovered.'
                          : '잔여 조개 소멸 및 계정 데이터 영구 삭제(복구 불가)에 동의합니다.'}
                      </span>
                    </label>
                    {deleteAccountError && (
                      <div className="mypage-delete-err">{deleteAccountError}</div>
                    )}
                    <div className="mypage-delete-actions">
                      <button
                        type="button"
                        className="mypage-track-btn"
                        disabled={deleteAccountLoading}
                        onClick={() => {
                          setDeleteAccountOpen(false);
                          setDeleteAccountChecked(false);
                          setDeleteAccountError('');
                        }}
                      >
                        {isEn ? 'Cancel' : '취소'}
                      </button>
                      <button
                        type="button"
                        className="mypage-delete-submit-btn"
                        disabled={!deleteAccountChecked || deleteAccountLoading}
                        onClick={handleDeleteAccount}
                      >
                        {deleteAccountLoading
                          ? (isEn ? 'Deleting...' : '삭제 중...')
                          : (isEn ? 'Delete Permanently' : '영구 탈퇴하기')}
                      </button>
                    </div>
                  </div>
                )}

                <div style={{ paddingTop: '8px', borderTop: '1px solid rgba(255,255,255,0.06)', display: 'flex', justifyContent: 'center', gap: '12px', flexWrap: 'wrap', fontSize: '11px', color: '#71717a' }}>
                  <a href="/privacy.html" target="_blank" rel="noreferrer" style={{ color: '#71717a', textDecoration: 'none' }}>{isEn ? 'Privacy Policy' : '개인정보처리방침'}</a>
                  <span>·</span>
                  <a href="/terms.html" target="_blank" rel="noreferrer" style={{ color: '#71717a', textDecoration: 'none' }}>{isEn ? 'Terms & Policy' : '이용약관·운영정책'}</a>
                  <span>·</span>
                  <a href="/delete-account.html" target="_blank" rel="noreferrer" style={{ color: '#71717a', textDecoration: 'none' }}>{isEn ? 'Account & Data Deletion' : '계정 및 데이터 삭제 안내'}</a>
                  {user && (
                    <>
                      <span>·</span>
                      <button
                        type="button"
                        className="mypage-delete-account-link"
                        onClick={() => {
                          setDeleteAccountError('');
                          setDeleteAccountChecked(false);
                          setDeleteAccountOpen((prev) => !prev);
                        }}
                      >
                        {isEn ? 'Delete Account' : '회원 탈퇴'}
                      </button>
                    </>
                  )}
                </div>
              </>
            )}

            {myPageView === 'faq' && (
              <div className="mypage-cs-box">
                <div className="mypage-subview-head">
                  <button
                    type="button"
                    className="mypage-back-btn"
                    onClick={() => setMyPageView('home')}
                  >
                    {isEn ? '⬅ Back' : '⬅ 뒤로가기'}
                  </button>
                  <span style={{ fontSize: '12px', fontWeight: 800, color: '#1ed760' }}>
                    {isEn ? '5 Core Questions & Answers' : '핵심 Q&A 5선'}
                  </span>
                </div>

                <div className="mypage-faq-list">
                  {faqItems.map((item) => {
                    const isOpen = openFaqId === item.id;
                    return (
                      <div
                        key={item.id}
                        className={`mypage-faq-card ${isOpen ? 'open' : ''}`}
                      >
                        <button
                          type="button"
                          className="mypage-faq-q"
                          onClick={() => setOpenFaqId(isOpen ? null : item.id)}
                          aria-expanded={isOpen}
                        >
                          <span>{item.q}</span>
                          <span style={{ color: isOpen ? '#1ed760' : '#a1a1aa', flexShrink: 0 }}>
                            {isOpen ? '▴' : '▾'}
                          </span>
                        </button>
                        {isOpen && (
                          <div className="mypage-faq-a">
                            <strong style={{ color: '#1ed760', marginRight: '5px' }}>A.</strong>
                            {item.a}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>

                <div style={{ fontSize: '11px', color: '#a1a1aa', lineHeight: 1.5, marginTop: '2px' }}>
                  {isEn
                    ? 'Need help with a bug or score review? Clicking below auto-copies diagnostic info and opens KakaoTalk.'
                    : '해결되지 않은 버그 제보·기타 문의는 아래 [1:1 오픈카카오톡 문의하기]를 눌러주세요. 진단 정보가 자동 복사됩니다.'}
                </div>

                {copyNotice && (
                  <div
                    style={{
                      padding: '8px 10px',
                      borderRadius: '9px',
                      background: 'rgba(30, 215, 96, 0.14)',
                      border: '1px solid rgba(30, 215, 96, 0.45)',
                      color: '#a7f3d0',
                      fontSize: '11.5px',
                      fontWeight: 700,
                    }}
                  >
                    {copyNotice}
                  </div>
                )}

                <button
                  type="button"
                  className="mypage-kakao-btn"
                  onClick={handleOpenKakaoSupport}
                >
                  {isEn ? 'Open 1:1 KakaoTalk Support' : '1:1 오픈카카오톡 문의하기'}
                </button>
              </div>
            )}

            {myPageView === 'guide' && (
              <div className="mypage-cs-box">
                <div className="mypage-subview-head">
                  <button
                    type="button"
                    className="mypage-back-btn"
                    onClick={() => setMyPageView('home')}
                  >
                    {isEn ? '⬅ Back' : '⬅ 뒤로가기'}
                  </button>
                  <span style={{ fontSize: '12px', fontWeight: 800, color: '#38bdf8' }}>
                    {isEn ? '5-Studio Walkthrough' : '1분 완성 5대 스튜디오'}
                  </span>
                </div>

                <div className="mypage-guide-list">
                  {guideSteps.map((step) => (
                    <div key={step.id} className="mypage-guide-card">
                      <div className="mypage-guide-head">
                        <div style={{ fontSize: '12.5px', fontWeight: 900, color: '#ffffff' }}>
                          {step.title}
                        </div>
                        <button
                          type="button"
                          className="mypage-guide-jump-btn"
                          onClick={() => {
                            setActiveStudioTab(step.tab);
                            closeMyPage();
                          }}
                        >
                          {isEn ? 'Open →' : '이동 →'}
                        </button>
                      </div>
                      <ul className="mypage-guide-bullets">
                        {step.bullets.map((line, bIdx) => (
                          <li key={bIdx}>{line}</li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {myPageView === 'tracks' && (
              <div className="mypage-cs-box">
                <div className="mypage-subview-head">
                  <button
                    type="button"
                    className="mypage-back-btn"
                    onClick={() => {
                      setConfirmClearAll(false);
                      setMyPageView('home');
                    }}
                  >
                    {isEn ? '⬅ Back' : '⬅ 뒤로가기'}
                  </button>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                    <span style={{ fontSize: '12px', fontWeight: 800, color: '#7dd3fc' }}>
                      {history.length} / {MAX_HISTORY_ITEMS}
                    </span>
                    {history.length > 0 && (
                      <button
                        type="button"
                        className="mypage-track-del-btn"
                        style={{ marginLeft: 0 }}
                        onClick={() => setConfirmClearAll((prev) => !prev)}
                      >
                        {isEn ? 'Clear All' : '전체 비우기'}
                      </button>
                    )}
                  </div>
                </div>

                {confirmClearAll && history.length > 0 && (
                  <div className="mypage-clear-confirm-row">
                    <span>
                      {isEn
                        ? `Delete all ${history.length} saved tracks?`
                        : `저장된 ${history.length}곡을 모두 삭제할까요? (복구 불가)`}
                    </span>
                    <div style={{ display: 'flex', gap: '6px', flexShrink: 0 }}>
                      <button
                        type="button"
                        className="mypage-track-btn"
                        onClick={() => setConfirmClearAll(false)}
                      >
                        {isEn ? 'Cancel' : '취소'}
                      </button>
                      <button
                        type="button"
                        className="mypage-track-del-btn"
                        style={{ marginLeft: 0, background: 'rgba(239, 68, 68, 0.25)', color: '#ffffff' }}
                        onClick={handleClearAllHistory}
                      >
                        {isEn ? 'Delete All' : '전체 삭제'}
                      </button>
                    </div>
                  </div>
                )}

                {history.length === 0 ? (
                  <div className="mypage-empty-tracks">
                    {isEn
                      ? 'No saved track analyses yet.\nUpload a demo track in Tab 1 to start tracking your score growth!'
                      : '아직 저장된 분석 곡이 없습니다.\n1번 탭에서 데모 곡을 올리면 버전별 점수 성장 기록이 여기에 차곡차곡 쌓여요!'}
                  </div>
                ) : (
                  <div className="mypage-track-list">
                    {history.map((item) => {
                      const m = extractMetrics(item.data);
                      const badgeColor =
                        item.data.prediction_tier === 2 ? '#1ed760' : item.data.prediction_tier === 1 ? '#a78bfa' : '#a1a1aa';
                      const prevMatch = findBestPreviousMatch(item.data, history, item.id);
                      const delta = prevMatch?.entry
                        ? Math.round((m.overall - extractMetrics(prevMatch.entry.data).overall) * 10) / 10
                        : null;

                      return (
                        <div key={item.id} className="mypage-track-item">
                          <div className="mypage-track-top">
                            <div style={{ minWidth: 0 }}>
                              <div
                                style={{
                                  fontSize: '13px',
                                  fontWeight: 850,
                                  color: '#ffffff',
                                  overflow: 'hidden',
                                  textOverflow: 'ellipsis',
                                  whiteSpace: 'nowrap',
                                }}
                              >
                                {item.data.file_name}
                              </div>
                              <div className="mypage-track-meta">
                                {(item.data.detected_genre || item.data.genre || 'POP').toUpperCase()} · {Math.round(m.tempo || 0)} BPM · {item.dateLabel || item.timestamp}
                              </div>
                            </div>
                            <div style={{ display: 'flex', alignItems: 'center', gap: '5px', flexShrink: 0 }}>
                              {delta !== null && delta !== 0 && (
                                <span
                                  style={{
                                    fontSize: '10.5px',
                                    fontWeight: 900,
                                    color: delta > 0 ? '#1ed760' : '#fbbf24',
                                    background: delta > 0 ? 'rgba(30, 215, 96, 0.14)' : 'rgba(251, 191, 36, 0.14)',
                                    padding: '2px 7px',
                                    borderRadius: '999px',
                                  }}
                                >
                                  {delta > 0 ? `▲+${delta}` : `▼${delta}`}
                                </span>
                              )}
                              <span
                                style={{
                                  color: badgeColor,
                                  border: `1px solid ${badgeColor}55`,
                                  background: `${badgeColor}15`,
                                  padding: '3px 9px',
                                  borderRadius: '999px',
                                  fontSize: '11.5px',
                                  fontWeight: 850,
                                }}
                              >
                                {isEn ? `${m.overall} pts` : `${m.overall}점`}
                              </span>
                            </div>
                          </div>

                          <div className="mypage-track-actions">
                            <button
                              type="button"
                              className="mypage-track-btn primary"
                              onClick={() => {
                                setActiveStudioTab('single');
                                setPendingTrackAction({ type: 'open_report', entry: item });
                                closeMyPage();
                              }}
                            >
                              {isEn ? 'Open Report' : '리포트 열기'}
                            </button>
                            <button
                              type="button"
                              className="mypage-track-btn compare"
                              onClick={() => {
                                setActiveStudioTab('single');
                                setPendingTrackAction({ type: 'pin_compare', entry: item });
                                closeMyPage();
                              }}
                            >
                              {isEn ? '🔄 Compare New Mix' : '🔄 수정본 비교'}
                            </button>
                            <button
                              type="button"
                              className="mypage-track-del-btn"
                              onClick={() => handleDeleteHistoryItem(item.id)}
                            >
                              {isEn ? 'Delete ✕' : '삭제 ✕'}
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {welcomeModal && (
        <div className="kkiri-exit-backdrop" onClick={() => setWelcomeModal(null)}>
          <div
            className="kkiri-exit-card kkiri-welcome-modal"
            onClick={(e) => e.stopPropagation()}
            role="dialog"
            aria-modal="true"
          >
            <div className="kkiri-exit-avatar-wrap">
              <img src="/kkiri-mascot.webp" alt="KKIRI" className="kkiri-mascot-hero" />
            </div>
            <div className="kkiri-welcome-eyebrow">WELCOME TO KKIRI STUDIO</div>
            <div className="kkiri-exit-title">
              {isEn
                ? `Welcome, ${welcomeModal.displayName}! 🎧`
                : `반가워요, ${welcomeModal.displayName}님! 🎧`}
            </div>
            <p className="kkiri-exit-body">
              {isEn
                ? "Your studio is ready — let's polish your next hit together."
                : '당신의 다음 히트곡을 함께 다듬을 스튜디오가 준비됐어요.'}
            </p>
            <div className="kkiri-welcome-gifts">
              <div className="kkiri-welcome-gift-row">
                <span className="kkiri-welcome-gift-label">
                  {isEn ? '🎫 Daily Free Pass' : '🎫 매일 무료 일일 패스'}
                </span>
                <strong className="kkiri-welcome-gift-val">
                  {isEn ? '10 Analyses · 1 Master · 1 Coach' : '분석 10회 · 마스터링 1회 · 코치 1회'}
                </strong>
              </div>
              <div className="kkiri-welcome-gift-row">
                <span className="kkiri-welcome-gift-label">
                  {isEn ? '🐚 Mission Shells' : '🐚 미션 조개 (최대 20개)'}
                </span>
                <strong className="kkiri-welcome-gift-val accent">
                  {isEn ? 'Synced with kkiriplug.com' : '출석·미션 적립 · kkiriplug.com 연동'}
                </strong>
              </div>
            </div>
            <button
              type="button"
              className="kkiri-welcome-cta"
              onClick={() => {
                setWelcomeModal(null);
                setActiveStudioTab('single');
                setSingleViewStep('input');
              }}
            >
              {isEn ? 'Analyze My First Track →' : '내 첫 곡 분석하러 가기 →'}
            </button>
          </div>
        </div>
      )}

      {exitModalOpen && (
        <div className="kkiri-exit-backdrop" onClick={handleStayInStudio}>
          <div className="kkiri-exit-card" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true">
            <div className="kkiri-exit-avatar-wrap">
              <img src="/kkiri-mascot.webp" alt="KKIRI" className="kkiri-mascot-hero" />
            </div>
            <div className="kkiri-exit-title">
              {isEn
                ? 'Wrapping up your studio session already? 🎧'
                : '프로듀서님, 벌써 스튜디오 퇴근하시나요? 🎧'}
            </div>
            <p className="kkiri-exit-body">
              {isEn
                ? "KKIRI's ears are always open in the studio! Come back anytime with a new demo or revised mix to track your growth 🐚"
                : 'KKIRI는 언제든 귀 열어두고 스튜디오에서 기다릴게요! 새 데모나 믹스 수정본이 생기면 언제든 다시 들려주세요 🐚'}
            </p>
            <div className="kkiri-exit-actions">
              <button
                type="button"
                className="kkiri-exit-stay-btn"
                onClick={handleStayInStudio}
              >
                {isEn ? 'Stay in Studio' : '조금 더 작업할래요'}
              </button>
              <button
                type="button"
                className="kkiri-exit-leave-btn"
                onClick={handleConfirmExitApp}
              >
                {isEn ? 'Leave Studio' : '네, 퇴근할게요'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 모바일 전용 하단 고정 5탭 네비게이션 바 (768px 이하: 1곡 분석 · 마스터링 · 타이틀 · 커버 · 라임) */}
      <nav className="mobile-bottom-nav" aria-label={isEn ? 'Studio bottom navigation' : '스튜디오 하단 탭 메뉴'}>
        <button
          type="button"
          className={`mobile-nav-item ${activeStudioTab === 'single' ? 'active-single' : ''}`}
          onClick={() => setActiveStudioTab('single')}
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M3 12h2l2-5 3 10 3-14 3 12 2-3h3" />
          </svg>
          <span>{isEn ? 'Track' : '1곡 분석'}</span>
        </button>

        <button
          type="button"
          className={`mobile-nav-item ${activeStudioTab === 'master' ? 'active-master' : ''}`}
          onClick={() => setActiveStudioTab('master')}
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <line x1="4" y1="21" x2="4" y2="14" />
            <line x1="4" y1="10" x2="4" y2="3" />
            <line x1="12" y1="21" x2="12" y2="12" />
            <line x1="12" y1="8" x2="12" y2="3" />
            <line x1="20" y1="21" x2="20" y2="16" />
            <line x1="20" y1="12" x2="20" y2="3" />
            <line x1="2" y1="14" x2="6" y2="14" />
            <line x1="10" y1="8" x2="14" y2="8" />
            <line x1="18" y1="16" x2="22" y2="16" />
          </svg>
          <span>{isEn ? 'Master' : '마스터링'}</span>
        </button>

        <button
          type="button"
          className={`mobile-nav-item ${activeStudioTab === 'title' ? 'active-title' : ''}`}
          onClick={() => setActiveStudioTab('title')}
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6" />
            <path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18" />
            <path d="M4 22h16" />
            <path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22" />
            <path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22" />
            <path d="M18 2H6v7a6 6 0 0 0 12 0V2Z" />
          </svg>
          <span>{isEn ? 'Title' : '타이틀'}</span>
        </button>

        <button
          type="button"
          className={`mobile-nav-item ${activeStudioTab === 'cover' ? 'active-cover' : ''}`}
          onClick={() => setActiveStudioTab('cover')}
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <circle cx="12" cy="12" r="9" />
            <circle cx="12" cy="12" r="2.5" />
            <path d="M12 7a5 5 0 0 1 5 5" />
          </svg>
          <span>{isEn ? 'Cover' : '커버'}</span>
        </button>

        <button
          type="button"
          className={`mobile-nav-item ${activeStudioTab === 'rhyme' ? 'active-rhyme' : ''}`}
          onClick={() => setActiveStudioTab('rhyme')}
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M4 7h12" />
            <path d="M4 12h16" />
            <path d="M4 17h9" />
            <circle cx="18.5" cy="17" r="2.5" />
          </svg>
          <span>{isEn ? 'Rhyme' : '라임'}</span>
        </button>
      </nav>
    </div>
  );
}
