import { useState, useRef, useEffect } from 'react';
import { supabase, getFreshAccessToken } from '../supabaseClient';
import ShellConfirmModal from './ShellConfirmModal';
import {
  makePredictCacheKey,
  getCachedPrediction,
  setCachedPrediction,
  rememberSessionAudioFile,
  getSessionAudioFile,
} from '../utils/predictCache';
import {
  HISTORY_STORAGE_KEY,
  MAX_HISTORY_ITEMS,
  formatHistoryDateLabel,
  extractMetrics,
  findBestPreviousMatch,
  buildGrowthComparison,
} from '../utils/historyGrowth';
import {
  localizeFeedbackItemEn,
} from '../utils/localizeCoachingEn';
import { validateAudioFileClient } from '../utils/audioValidation';

export const API_BASE_URL =
  import.meta.env.VITE_API_URL || 'https://kkiri722-kkiri722-hit-backend.hf.space';

function getOrCreateKkiriDeviceId() {
  try {
    let devId = localStorage.getItem('kkiri_device_id');
    if (!devId) {
      devId =
        typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
          ? crypto.randomUUID()
          : `${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
      localStorage.setItem('kkiri_device_id', devId);
    }
    return devId;
  } catch {
    return '';
  }
}

const COACH_DAW_OPTIONS = [
  { id: 'universal', ko: '쉽게 보기 (기본)', en: 'Easy Guide', hint: 'Parametric EQ / Compressor / Limiter' },
  { id: 'logic', ko: 'Logic Pro', en: 'Logic Pro', hint: 'Channel EQ · Compressor · Adaptive Limiter' },
  { id: 'ableton', ko: 'Ableton', en: 'Ableton', hint: 'EQ Eight · Glue Comp · Utility · Limiter' },
  { id: 'fl', ko: 'FL Studio', en: 'FL Studio', hint: 'Parametric EQ 2 · Fruity Limiter · Maximus' },
  { id: 'cubase', ko: 'Cubase', en: 'Cubase', hint: 'Frequency 2 · VintageComp · Maximizer' },
  { id: 'free', ko: '무료 플러그인', en: 'Free Plugins', hint: 'TDR Nova · OTT · LoudMax · Supermassive' },
];

function resolveCoachDawKnob(rx, dawKey, isEn) {
  const base = String(rx?.plugin_and_knob || '').trim();
  if (!dawKey || dawKey === 'universal') return base;
  const variant = rx?.daw_plugins?.[dawKey];
  if (typeof variant === 'string' && variant.trim()) {
    return variant.trim();
  }
  const opt = COACH_DAW_OPTIONS.find((o) => o.id === dawKey);
  if (!opt) return base;
  const label = isEn ? opt.en : opt.ko;
  return `[${label} · ${opt.hint}] ${base}`;
}

export const GENRE_LIST = [
  { value: 'auto', label: '✨ AI 자동 장르 감지 (추천)' },
  { value: 'k-pop', label: 'K-Pop (케이팝)' },
  { value: 'pop', label: 'Pop (글로벌 팝)' },
  { value: 'hip-hop', label: 'Hip-Hop (힙합/랩)' },
  { value: 'r-n-b', label: 'R&B / Soul (알앤비)' },
  { value: 'indie', label: 'Indie Pop (인디 팝)' },
  { value: 'edm', label: 'EDM / Dance (일렉트로닉)' },
  { value: 'rock', label: 'Rock / Band (록/밴드)' },
  { value: 'acoustic', label: 'Acoustic / Folk (어쿠스틱)' },
  { value: 'jazz', label: 'Jazz / Groove (재즈)' },
];

export const GENRE_LIST_EN = [
  { value: 'auto', label: '✨ AI Auto-Detect Genre (Recommended)' },
  { value: 'k-pop', label: 'K-Pop' },
  { value: 'pop', label: 'Pop (Global)' },
  { value: 'hip-hop', label: 'Hip-Hop / Rap' },
  { value: 'r-n-b', label: 'R&B / Soul' },
  { value: 'indie', label: 'Indie Pop' },
  { value: 'edm', label: 'EDM / Dance' },
  { value: 'rock', label: 'Rock / Band' },
  { value: 'acoustic', label: 'Acoustic / Folk' },
  { value: 'jazz', label: 'Jazz / Groove' },
];

export const getKeyName = (keyCode, mode) => {
  const keys = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
  const root = keys[keyCode] || 'C';
  const modeStr = mode === 1 ? 'Major' : 'Minor';
  return `${root} ${modeStr}`;
};

const STEPPER_STEPS = [
  '🌊 곡의 45초 하이라이트 & 15초 바이럴 구간 정밀 추출 중...',
  '🧠 대규모 차트 데이터를 학습한 AI가 흥행 공식 분석 중...',
  '🎧 청각 딥러닝 AI가 보컬·사운드 질감 모니터링 중...',
  '📈 최신 음악 인기 차트 트렌드 & 가장 근접한 히트곡 1:1 대조 중...',
];

const STEPPER_STEPS_EN = [
  'Extracting 45s highlight & 15s viral hook...',
  'Analyzing commercial hit formula across large-scale chart data...',
  'Deep audio AI monitoring vocal clarity & mix texture...',
  'Benchmarking against latest global chart trends & reference hits...',
];

function AudioDNAProfileBars({ features, lang = 'ko' }) {
  const isEn = lang === 'en';
  const items = isEn
    ? [
        {
          label: 'Groove / Danceability',
          val: Math.round((features?.danceability ?? 0.5) * 100),
          color: '#1ed760',
          desc: 'Beat regularity & rhythmic pocket (70%+ excels on TikTok & Reels)',
        },
        {
          label: 'Track Energy',
          val: Math.round((features?.energy ?? 0.5) * 100),
          color: '#38bdf8',
          desc: 'Sonic density & dynamic drive (Dance/Rock 75%+, Ballad 45~65%)',
        },
        {
          label: 'Brightness / Valence',
          val: Math.round((features?.valence ?? 0.5) * 100),
          color: '#a855f7',
          desc: 'Higher = bright/upbeat mood; lower = moody, dark, or atmospheric',
        },
        {
          label: 'Acoustic Texture',
          val: Math.round((features?.acousticness ?? 0.3) * 100),
          color: '#fbbf24',
          desc: 'Natural acoustic harmonics (guitar/piano) vs. synth/electronic balance',
        },
        {
          label: 'Vocal / Rap Density (Speechiness)',
          val: Math.min(100, Math.round((features?.speechiness ?? 0.08) * 250)),
          color: '#f472b6',
          desc: 'Lyric articulation density (Pop vocals 10~25%, Hip-Hop/Rap 35%+)',
        },
        {
          label: 'Spatial Room / Liveness',
          val: Math.min(100, Math.round((features?.liveness ?? 0.15) * 180)),
          color: '#60a5fa',
          desc: 'Ambience & reverb depth (Tight studio mix 15~35%, Live room 45%+)',
        },
      ]
    : [
        {
          label: '리듬 바운스 (Danceability)',
          val: Math.round((features?.danceability ?? 0.5) * 100),
          color: '#1ed760',
          desc: '비트의 규칙성과 바운스 강도 (70%↑ 숏폼·댄스 유리)',
        },
        {
          label: '트랙 에너지 (Energy)',
          val: Math.round((features?.energy ?? 0.5) * 100),
          color: '#38bdf8',
          desc: '사운드의 꽉 찬 밀도와 역동성 (댄스/록 75%↑, 발라드 45~65%)',
        },
        {
          label: '곡의 밝기·무드 (Valence)',
          val: Math.round((features?.valence ?? 0.5) * 100),
          color: '#a855f7',
          desc: '높을수록 청량·밝은 무드, 낮을수록 감성·다크·몽환적 무드',
        },
        {
          label: '어쿠스틱 질감 (Acousticness)',
          val: Math.round((features?.acousticness ?? 0.3) * 100),
          color: '#fbbf24',
          desc: '전자음 대비 통기타·피아노 등 자연 배음의 비중',
        },
        {
          label: '보컬·랩 밀도 (Speechiness)',
          val: Math.min(100, Math.round((features?.speechiness ?? 0.08) * 250)),
          color: '#f472b6',
          desc: '가사 발음 어택 밀도 (일반 보컬곡 10~25%, 힙합·랩 35%↑)',
        },
        {
          label: '공간 현장감 (Liveness)',
          val: Math.min(100, Math.round((features?.liveness ?? 0.15) * 180)),
          color: '#60a5fa',
          desc: '리버브 잔향과 현장감 (스튜디오 정밀 녹음 15~35%, 라이브풍 45%↑)',
        },
      ];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', marginTop: '6px' }}>
      {items.map((item, idx) => (
        <div key={idx}>
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px', marginBottom: '2px' }}>
            <span style={{ color: '#e4e4e7', fontWeight: 700 }}>{item.label}</span>
            <strong style={{ color: item.color }}>{item.val}%</strong>
          </div>
          <div style={{ fontSize: '10.5px', color: '#a1a1aa', marginBottom: '5px' }}>{item.desc}</div>
          <div className="bar-track" style={{ height: '7px' }}>
            <div className="bar-fill" style={{ width: `${item.val}%`, background: item.color }} />
          </div>
        </div>
      ))}
    </div>
  );
}

function buildDoctorSummaryLines(result, lang = 'ko') {
  const isEn = lang === 'en';
  const rawList = Array.isArray(result?.feedback) ? result.feedback : [];
  const improvements = rawList.filter((item) => item && item.status !== 'good').slice(0, 3);

  return improvements.map((rawItem, idx) => {
    const item = isEn ? localizeFeedbackItemEn(rawItem, result) : rawItem;
    const isCritical = item?.status === 'critical';
    const isWarning = item?.status === 'warning';
    return {
      id: item.module_id || `imp_${idx}`,
      status: item.status || 'tip',
      badgeCol: isCritical ? '#f87171' : isWarning ? '#fbbf24' : '#38bdf8',
      badge: isEn
        ? (isCritical ? 'CRITICAL' : isWarning ? 'FIX' : 'TIP')
        : (isCritical ? '긴급' : isWarning ? '보완' : '제안'),
      line: String(item.category || '').trim() || (isEn ? `Mix improvement #${idx + 1}` : `사운드 개선 포인트 ${idx + 1}`),
      gain: item.expected_gain || '',
      delta: item.delta_badge || '',
      summary: item.ar_summary || item.text || '',
      action: isEn
        ? (item.steps?.[0] || item.daw_line || '')
        : (item.pro_prescription?.step1 || ''),
    };
  });
}

function buildDoctorGoodSummary(result, lang = 'ko') {
  const isEn = lang === 'en';
  const rawList = Array.isArray(result?.feedback) ? result.feedback : [];
  const rawGood = rawList.find((item) => item && item.status === 'good');
  if (!rawGood) return null;
  const item = isEn ? localizeFeedbackItemEn(rawGood, result) : rawGood;
  return {
    delta: item.delta_badge || '',
    summary: item.ar_summary || item.text || '',
    action: isEn
      ? (item.steps?.[0] || item.daw_line || '')
      : (item.pro_prescription?.step1 || ''),
  };
}

export default function SingleAnalyzer({
  user = null,
  paywallActive = false,
  freeCredits = 3,
  setFreeCredits,
  lang = 'ko',
  history: externalHistory = null,
  shellTokens = 0,
  hubEconomy = null,
  onApplyEconomy = null,
  onOpenAuth = null,
  onSyncShellTokens = null,
  onAnalysisShellReward = null,
  onOpenShop = null,
  onSaveHistory = null,
  onUpdateHistory = null,
  onOpenMyPageTracks = null,
  onOpenMasterWithTrack = null,
  onTrackAnalyzed = null,
  pendingTrackAction = null,
  onConsumePendingTrackAction = null,
  viewStep: externalViewStep = null,
  setViewStep: externalSetViewStep = null,
}) {
  const isEn = lang === 'en';
  const [internalViewStep, setInternalViewStep] = useState('input');
  const viewStep = externalViewStep ?? internalViewStep;
  const setViewStep = externalSetViewStep ?? setInternalViewStep;
  const [file, setFile] = useState(null);
  const [audioUrl, setAudioUrl] = useState(null);
  const [result, setResult] = useState(null);
  const [currentEntryId, setCurrentEntryId] = useState(null);
  const [pinnedCompareEntryId, setPinnedCompareEntryId] = useState(null);
  const [compareTargetId, setCompareTargetId] = useState('auto');

  const [genre, setGenre] = useState('auto');
  const explicit = 0;
  const [loading, setLoading] = useState(false);
  const [loadingStep, setLoadingStep] = useState(0);
  const [showSlowNotice, setShowSlowNotice] = useState(false);
  const [nonMusicNotice, setNonMusicNotice] = useState(null);

  // 앱 첫 진입 시 백엔드 슬립(Cold Start) 조용히 깨우기 + 4초 이상 지연 시 안내 멘트 노출
  useEffect(() => {
    fetch(`${API_BASE_URL}/`).catch(() => {});
  }, []);

  useEffect(() => {
    if (!loading) {
      setShowSlowNotice(false);
      return;
    }
    const timer = setTimeout(() => setShowSlowNotice(true), 4000);
    return () => clearTimeout(timer);
  }, [loading]);

  const [reportTab, setReportTab] = useState('doctor');
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState('0:00');
  const [duration, setDuration] = useState('0:00');
  const [cardExporting, setCardExporting] = useState(false);
  const [expandedDoctorId, setExpandedDoctorId] = useState(null);
  const [coachSubTab, setCoachSubTab] = useState('rx');
  const [deepCoachLoading, setDeepCoachLoading] = useState(false);
  const [deepCoachLoadStep, setDeepCoachLoadStep] = useState(0);
  const [deepCoachElapsedSec, setDeepCoachElapsedSec] = useState(0);
  const [deepCoachError, setDeepCoachError] = useState('');

  useEffect(() => {
    if (!deepCoachLoading) {
      setDeepCoachElapsedSec(0);
      setDeepCoachLoadStep(0);
      return undefined;
    }
    setDeepCoachElapsedSec(0);
    setDeepCoachLoadStep(0);
    const timer = setInterval(() => {
      setDeepCoachElapsedSec((prev) => {
        const next = prev + 1;
        setDeepCoachLoadStep(next >= 10 ? 2 : next >= 4 ? 1 : 0);
        return next;
      });
    }, 1000);
    return () => clearInterval(timer);
  }, [deepCoachLoading]);
  const [deepCoachConfirmOpen, setDeepCoachConfirmOpen] = useState(false);
  const [selectedCoachDaw, setSelectedCoachDaw] = useState(() => {
    try {
      return localStorage.getItem('kkiri_preferred_daw') || 'universal';
    } catch {
      return 'universal';
    }
  });
  const handleSelectCoachDaw = (dawKey) => {
    setSelectedCoachDaw(dawKey);
    try {
      localStorage.setItem('kkiri_preferred_daw', dawKey);
    } catch { /* ignore */ }
  };
  const DEEP_COACH_SHELL_COST = 3;
  const isHubAdmin = Boolean(hubEconomy?.is_admin);
  const singleRemaining = isHubAdmin ? 999 : (hubEconomy?.daily_pass?.single_remaining ?? 10);
  const deepCoachFreeRemaining = isHubAdmin ? 1 : (hubEconomy?.daily_pass?.deep_coach_free_remaining ?? 1);
  const deepCoachDailyRemaining = isHubAdmin ? 999 : (hubEconomy?.daily_pass?.deep_coach_daily_remaining ?? 3);
  const effectiveDeepCoachCost = (isHubAdmin || deepCoachFreeRemaining > 0) ? 0 : DEEP_COACH_SHELL_COST;

  useEffect(() => {
    setDeepCoachError('');
    setDeepCoachConfirmOpen(false);
    setExpandedDoctorId(null);
    setCoachSubTab('rx');
  }, [result]);

  const [localHistory, setLocalHistory] = useState(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(HISTORY_STORAGE_KEY) || '[]');
      return Array.isArray(saved) ? saved.filter((item) => item && item.data).slice(0, MAX_HISTORY_ITEMS) : [];
    } catch {
      return [];
    }
  });
  const history = Array.isArray(externalHistory) ? externalHistory : localHistory;

  const fileInputRef = useRef(null);
  const reattachFileInputRef = useRef(null);
  const reattachIntentRef = useRef('play_only');
  const latestFileRef = useRef(null);
  const fileSelectSeqRef = useRef(0);
  const reportTabsRef = useRef(null);
  const deepCoachSectionRef = useRef(null);
  const waveformRef = useRef(null);
  const wavesurferRef = useRef(null);
  const activeAudioUrlRef = useRef(null);
  const pinnedCompareIdRef = useRef(pinnedCompareEntryId);

  const replaceAudioUrl = (nextUrl) => {
    const prevUrl = activeAudioUrlRef.current;
    if (prevUrl && prevUrl !== nextUrl) {
      try {
        URL.revokeObjectURL(prevUrl);
      } catch { /* ignore */ }
    }
    activeAudioUrlRef.current = nextUrl;
    setAudioUrl(nextUrl);
  };

  const openSavedReportEntry = (entry) => {
    if (!entry?.data) return;
    setNonMusicNotice(null);
    setIsPlaying(false);
    setCurrentTime('0:00');
    setDuration('0:00');
    const restoredFile = getSessionAudioFile(entry.id, entry.data?.file_name);
    if (restoredFile instanceof File) {
      latestFileRef.current = restoredFile;
      setFile(restoredFile);
      replaceAudioUrl(URL.createObjectURL(restoredFile));
    } else {
      latestFileRef.current = null;
      setFile(null);
      replaceAudioUrl(null);
    }
    setResult(entry.data);
    setCurrentEntryId(entry.id);
    setCompareTargetId('auto');
    setReportTab('doctor');
    setViewStep('result');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  useEffect(() => {
    pinnedCompareIdRef.current = pinnedCompareEntryId;
  }, [pinnedCompareEntryId]);

  useEffect(() => {
    if (viewStep === 'input' && wavesurferRef.current) {
      try {
        wavesurferRef.current.stop();
      } catch { /* ignore */ }
      setIsPlaying(false);
    }
  }, [viewStep]);

  useEffect(() => {
    if (!pendingTrackAction) return;
    const { type, entry } = pendingTrackAction;
    if (type === 'open_report' && entry?.data) {
      openSavedReportEntry(entry);
    } else if (type === 'pin_compare' && entry?.data) {
      setNonMusicNotice(null);
      setIsPlaying(false);
      setPinnedCompareEntryId(entry.id);
      setViewStep('input');
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
    if (onConsumePendingTrackAction) onConsumePendingTrackAction();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pendingTrackAction, onConsumePendingTrackAction, setViewStep]);

  const formatTime = (seconds) => {
    if (!seconds || isNaN(seconds)) return '0:00';
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}:${secs < 10 ? '0' : ''}${secs}`;
  };

  useEffect(() => {
    if (!audioUrl || !waveformRef.current) return;
    let cancelled = false;
    let wsInstance = null;

    if (wavesurferRef.current) {
      wavesurferRef.current.destroy();
      wavesurferRef.current = null;
    }

    import('wavesurfer.js').then(({ default: WaveSurfer }) => {
      if (cancelled || !waveformRef.current) return;
      const ws = WaveSurfer.create({
        container: waveformRef.current,
        waveColor: '#3f3f46',
        progressColor: '#1ed760',
        cursorColor: '#ffffff',
        barWidth: 3,
        barGap: 2,
        barRadius: 3,
        height: 40,
        normalize: true,
      });

      ws.load(audioUrl);

      ws.on('ready', () => {
        if (cancelled) return;
        setCurrentTime('0:00');
        setDuration(formatTime(ws.getDuration()));
        setNonMusicNotice(null);
        setIsPlaying(false);
      });
      ws.on('audioprocess', () => !cancelled && setCurrentTime(formatTime(ws.getCurrentTime())));
      ws.on('seeking', () => !cancelled && setCurrentTime(formatTime(ws.getCurrentTime())));
      ws.on('finish', () => !cancelled && setIsPlaying(false));

      wsInstance = ws;
      wavesurferRef.current = ws;
    });

    return () => {
      cancelled = true;
      if (wsInstance) {
        wsInstance.destroy();
      }
      if (wavesurferRef.current === wsInstance) {
        wavesurferRef.current = null;
      }
    };
  }, [audioUrl, viewStep]);

  const togglePlay = () => {
    if (wavesurferRef.current) {
      wavesurferRef.current.playPause();
      setIsPlaying(wavesurferRef.current.isPlaying());
    }
  };

  const seekToSecond = (sec) => {
    if (wavesurferRef.current) {
      const total = wavesurferRef.current.getDuration();
      if (total > 0) {
        wavesurferRef.current.seekTo(Math.min(0.99, Math.max(0, sec / total)));
        wavesurferRef.current.play();
        setIsPlaying(true);
      }
    }
  };

  const handleFileChange = async (selectedFile) => {
    if (!selectedFile) return;
    const seq = ++fileSelectSeqRef.current;
    const check = await validateAudioFileClient(selectedFile, { isEn });
    if (seq !== fileSelectSeqRef.current) return;
    if (!check.ok) {
      alert(check.message);
      if (fileInputRef.current) fileInputRef.current.value = '';
      return;
    }
    setNonMusicNotice(null);
    latestFileRef.current = selectedFile;
    setFile(selectedFile);
    rememberSessionAudioFile(null, selectedFile.name, selectedFile);
    replaceAudioUrl(URL.createObjectURL(selectedFile));
  };

  const handleReattachAudioFile = async (e) => {
    const selectedFile = e.target.files?.[0];
    const intent = reattachIntentRef.current;
    reattachIntentRef.current = 'play_only';
    if (reattachFileInputRef.current) reattachFileInputRef.current.value = '';
    if (!selectedFile) return;
    const seq = ++fileSelectSeqRef.current;
    const check = await validateAudioFileClient(selectedFile, { isEn });
    if (seq !== fileSelectSeqRef.current) return;
    if (!check.ok) {
      alert(check.message);
      return;
    }
    const targetName = result?.file_name;
    if (targetName && selectedFile.name !== targetName) {
      const ok = window.confirm(
        isEn
          ? `The selected file (${selectedFile.name}) has a different filename from this report (${targetName}). Link it anyway?`
          : `선택한 파일(${selectedFile.name})이 현재 리포트 곡명(${targetName})과 다릅니다. 그래도 연결할까요?`
      );
      if (!ok) return;
    }
    setDeepCoachError('');
    setIsPlaying(false);
    latestFileRef.current = selectedFile;
    setFile(selectedFile);
    rememberSessionAudioFile(currentEntryId, targetName || selectedFile.name, selectedFile);
    replaceAudioUrl(URL.createObjectURL(selectedFile));

    if (intent === 'deep_coach') {
      if (!isHubAdmin && deepCoachDailyRemaining <= 0) {
        setDeepCoachError(
          isEn
            ? 'Deep Coach daily limit reached (up to 3 runs/day). Resets at 00:00 KST!'
            : '오늘 Deep Coach 일일 최대 3회 한도를 모두 사용했습니다. 내일 0시(KST)에 리셋됩니다.'
        );
        return;
      }
      if (!isHubAdmin && effectiveDeepCoachCost > 0 && Number(shellTokens) < effectiveDeepCoachCost) {
        setDeepCoachError(
          isEn
            ? `Not enough Shells (Current: 🐚 ${shellTokens}, Required: 🐚 ${effectiveDeepCoachCost}).`
            : `보유 조개가 부족합니다. (현재 🐚 ${shellTokens}개 / 필요 🐚 ${effectiveDeepCoachCost}개)`
        );
        onOpenShop?.({
          requiredShells: effectiveDeepCoachCost,
          featureName: 'Deep Coach',
        });
        return;
      }
      setDeepCoachConfirmOpen(true);
    }
  };

  // 로그인 유저의 클라우드 분석 기록(analysis_history) 동기화 (상위 App 미연동 단독 사용 폴백용)
  useEffect(() => {
    if (onSaveHistory || !supabase || !user?.id) return;
    supabase
      .from('analysis_history')
      .select('*')
      .eq('user_id', user.id)
      .order('created_at', { ascending: false })
      .limit(MAX_HISTORY_ITEMS)
      .then(({ data: rows }) => {
        if (rows && rows.length > 0) {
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
            setLocalHistory(cloudItems);
            localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(cloudItems));
          }
        }
      });
  }, [onSaveHistory, user?.id]);

  const localSaveToHistory = (data) => {
    const now = new Date();
    const newEntry = {
      id: `local_${now.getTime()}_${Math.random().toString(36).slice(2, 7)}`,
      createdAt: now.toISOString(),
      dateLabel: formatHistoryDateLabel(now),
      timestamp: now.toLocaleTimeString('ko-KR', { hour: '2-digit', minute: '2-digit' }),
      data,
    };
    const updated = [newEntry, ...localHistory].slice(0, MAX_HISTORY_ITEMS);
    setLocalHistory(updated);
    localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(updated));
    try {
      localStorage.setItem('anr_last_active_result', JSON.stringify(data));
    } catch { /* 앨범 커버 스튜디오 연동용 (용량 초과 시 무시) */ }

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
        .then(() => {});
    }
    return newEntry.id;
  };

  const localUpdateHistory = (entryId, nextData) => {
    if (!nextData) return;
    let changed = false;
    const updated = localHistory.map((item, idx) => {
      const matched =
        (entryId !== null && entryId !== undefined && String(item.id) === String(entryId)) ||
        ((entryId === null || entryId === undefined) && idx === 0 && item.data?.file_name === nextData.file_name);
      if (matched) {
        changed = true;
        return { ...item, data: nextData };
      }
      return item;
    });
    if (!changed) return;
    setLocalHistory(updated);
    try {
      localStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(updated));
      localStorage.setItem('anr_last_active_result', JSON.stringify(nextData));
    } catch { /* ignore */ }
  };

  const handleRequestDeepCoach = () => {
    setDeepCoachError('');
    if (!user) {
      if (onOpenAuth) onOpenAuth();
      else {
        setDeepCoachError(
          isEn
            ? 'Please sign in first to unlock Deep Coach (1 free/day, then 3 Shells).'
            : '정밀 청음 Deep Coach(매일 1회 무료 · 이후 🐚 3개)를 이용하려면 먼저 로그인해 주세요.'
        );
      }
      return;
    }
    if (!isHubAdmin && deepCoachDailyRemaining <= 0) {
      setDeepCoachError(
        isEn
          ? 'Deep Coach daily limit reached (up to 3 runs/day). Resets at 00:00 KST!'
          : '오늘 Deep Coach 일일 최대 3회 한도를 모두 사용했습니다. 내일 0시(KST)에 리셋됩니다.'
      );
      return;
    }
    const activeAudioFile = (file instanceof File ? file : latestFileRef.current);
    if (!(activeAudioFile instanceof File)) {
      if (isBuiltInSample) {
        setViewStep('input');
        return;
      }
      reattachIntentRef.current = 'deep_coach';
      reattachFileInputRef.current?.click();
      return;
    }
    if (!isHubAdmin && effectiveDeepCoachCost > 0 && Number(shellTokens) < effectiveDeepCoachCost) {
      setDeepCoachError(
        isEn
          ? `Not enough Shells (Current: 🐚 ${shellTokens}, Required: 🐚 ${effectiveDeepCoachCost}).`
          : `보유 조개가 부족합니다. (현재 🐚 ${shellTokens}개 / 필요 🐚 ${effectiveDeepCoachCost}개)`
      );
      onOpenShop?.({
        requiredShells: effectiveDeepCoachCost,
        featureName: 'Deep Coach',
      });
      return;
    }
    setDeepCoachConfirmOpen(true);
  };

  const executeDeepCoach = async () => {
    setDeepCoachConfirmOpen(false);
    const activeAudioFile = (file instanceof File ? file : latestFileRef.current);
    if (!(activeAudioFile instanceof File)) return;
    setDeepCoachLoadStep(0);
    setDeepCoachElapsedSec(0);
    setDeepCoachLoading(true);
    setDeepCoachError('');
    try {
      let accessToken = '';
      if (supabase) {
        accessToken = await getFreshAccessToken();
      }
      if (!accessToken) {
        if (onOpenAuth) onOpenAuth();
        setDeepCoachError(
          isEn ? 'Session expired. Please sign in again.' : '로그인 세션이 만료되었습니다. 다시 로그인해 주세요.'
        );
        return;
      }

      const activeMeter = result?.studio_metering || result?.extracted_features?.studio_metering || {};
      const formData = new FormData();
      formData.append('file', activeAudioFile);
      formData.append('daw_id', 'universal');
      formData.append('lang', lang);
      formData.append('detected_genre', String(result?.detected_genre || result?.genre || 'auto'));
      formData.append('bpm', String(result?.extracted_features?.tempo ?? ''));
      formData.append('key_name', String(result?.extracted_features?.key_name ?? ''));
      if (result?.highlight_offset !== undefined && result?.highlight_offset !== null) {
        formData.append('highlight_offset', String(result.highlight_offset));
      }
      formData.append('studio_metering_json', JSON.stringify(activeMeter));
      formData.append('spectral_profile_json', JSON.stringify(result?.extracted_features?.spectral_profile || {}));
      formData.append('is_instrumental', result?.is_instrumental ? 'true' : 'false');

      const res = await fetch(`${API_BASE_URL}/api/deep-coach`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${accessToken}`,
        },
        body: formData,
      });

      const respData = await res.json().catch(() => ({}));
      if (!res.ok || respData?.status !== 'success' || !respData?.deep_coach) {
        setDeepCoachError(
          respData?.detail ||
          respData?.message ||
          (isEn
            ? `Deep Coach error (HTTP ${res.status}). No Shells were deducted.`
            : `정밀 청음 코칭 오류 (HTTP ${res.status}). 조개는 차감되지 않았습니다.`)
        );
        return;
      }

      if (respData.economy && onApplyEconomy) {
        onApplyEconomy(respData.economy);
      } else if (onSyncShellTokens && respData.tokens_remaining !== undefined && respData.tokens_remaining !== null) {
        onSyncShellTokens(respData.tokens_remaining);
      }

      const nextResult = {
        ...result,
        deep_coach: respData.deep_coach,
        deep_coach_by_lang: {
          ...(result?.deep_coach_by_lang || {}),
          [lang]: respData.deep_coach,
        },
      };
      setResult(nextResult);
      if (onUpdateHistory) onUpdateHistory(currentEntryId, nextResult);
      else localUpdateHistory(currentEntryId, nextResult);

      try {
        setCachedPrediction(makePredictCacheKey(file, genre, explicit), nextResult);
      } catch { /* ignore */ }
    } catch {
      setDeepCoachError(
        isEn
          ? 'Network error while connecting to Deep Coach. No Shells were deducted.'
          : '정밀 청음 서버 연결 중 오류가 발생했습니다. 조개는 차감되지 않았습니다.'
      );
    } finally {
      setDeepCoachLoading(false);
    }
  };

  const clearHistory = () => {
    setLocalHistory([]);
    localStorage.removeItem(HISTORY_STORAGE_KEY);
    if (supabase && user?.id) {
      supabase
        .from('analysis_history')
        .delete()
        .eq('user_id', user.id)
        .then(() => {});
    }
  };

  // 4단계 순환 스테퍼 실행기 (대기 중 멈춰 보이지 않도록 천천히 반복 순환)
  const runWithStepperPacing = async (apiPromise) => {
    setLoading(true);
    setLoadingStep(0);
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
    const cycleTimer = setInterval(() => {
      setLoadingStep((prev) => (prev + 1) % STEPPER_STEPS.length);
    }, 2200);

    try {
      const [data] = await Promise.all([apiPromise, sleep(1600)]);

      if (data && data.status === 'success') {
        setResult(data);
        setReportTab('doctor');
        const savedId = onSaveHistory ? onSaveHistory(data) : localSaveToHistory(data);
        setCurrentEntryId(savedId);
        if (file instanceof File) {
          rememberSessionAudioFile(savedId, data.file_name || file.name, file);
          onTrackAnalyzed?.({
            file,
            highlightOffset: data.highlight_offset ?? null,
            fileName: data.file_name || file.name,
            masterPreviewId: data.master_preview_id || '',
          });
        }
        const pinnedId = pinnedCompareIdRef.current;
        if (pinnedId && String(pinnedId) !== String(savedId)) {
          setCompareTargetId(pinnedId);
          setPinnedCompareEntryId(null);
        } else {
          setCompareTargetId('auto');
        }
        if (paywallActive && setFreeCredits) {
          setFreeCredits((c) => Math.max(0, c - 1));
        }
        setViewStep('result');
        window.scrollTo({ top: 0, behavior: 'smooth' });
      } else if (data && data.status === 'non_music') {
        setNonMusicNotice(data);
        setViewStep('input');
        window.scrollTo({ top: 0, behavior: 'smooth' });
      } else {
        const msg = data?.detail || data?.message || (isEn ? 'Invalid server response' : '응답 형식 오류');
        alert(String(msg).startsWith('⚠️') ? msg : (isEn ? `Analysis error: ${msg}` : `분석 오류: ${msg}`));
      }
    } catch {
      alert(
        isEn
          ? `Failed to connect to AI server (${API_BASE_URL}).`
          : `백엔드 서버(${API_BASE_URL}) 연결 중 오류가 발생했습니다.`
      );
    } finally {
      clearInterval(cycleTimer);
      setLoading(false);
    }
  };

  const handleAnalyze = async () => {
    if (!file) {
      alert(isEn ? 'Please drop or select an audio track (.mp3, .wav) first!' : '분석할 데모 음원(.mp3, .wav) 파일을 먼저 선택해 주세요!');
      return;
    }
    if (!user) {
      try {
        if (localStorage.getItem('kkiri_guest_single_used_v1') === '1') {
          alert(
            isEn
              ? 'Guest accounts get 1 free track analysis. Sign in for 10 free daily analyses & Mission Shells!'
              : '비회원은 1곡 무료 체험만 가능합니다. 로그인하시면 매일 10곡 무료 분석과 미션 조개를 받을 수 있어요!'
          );
          onOpenAuth?.();
          return;
        }
      } catch { /* ignore */ }
    } else if (!isHubAdmin && singleRemaining <= 0) {
      alert(
        isEn
          ? 'Daily limit reached (10 track analyses per day). Resets at 00:00 KST!'
          : '오늘 1곡 기본 분석 일일 한도(10회)를 모두 사용했습니다. 내일 자정(KST)에 다시 열립니다!'
      );
      return;
    }

    setNonMusicNotice(null);
    setIsPlaying(false);
    setCurrentTime('0:00');
    setDuration('0:00');
    const cacheKey = makePredictCacheKey(file, genre, explicit);
    const cached = getCachedPrediction(cacheKey);
    if (cached) {
      await runWithStepperPacing(Promise.resolve(cached));
      if (!user) {
        try {
          localStorage.setItem('kkiri_guest_single_used_v1', '1');
        } catch { /* ignore */ }
      } else if (supabase && user) {
        try {
          const accessToken = await getFreshAccessToken();
          if (accessToken) {
            const rewardHeaders = { Authorization: `Bearer ${accessToken}` };
            const devId = getOrCreateKkiriDeviceId();
            if (devId) rewardHeaders['X-KKIRI-Device'] = devId;
            const rRes = await fetch(`${API_BASE_URL}/api/analysis-reward`, {
              method: 'POST',
              headers: rewardHeaders,
            });
            const rData = await rRes.json().catch(() => ({}));
            if (rData?.economy && onApplyEconomy) {
              onApplyEconomy(rData.economy);
            }
            const dailyReward = rData?.daily_analysis_reward;
            if (dailyReward && typeof dailyReward === 'object') {
              if (!rData?.economy && dailyReward.tokens !== undefined && dailyReward.tokens !== null) {
                onSyncShellTokens?.(dailyReward.tokens);
              }
              if (dailyReward.awarded) {
                onAnalysisShellReward?.(dailyReward);
              }
            }
          }
        } catch { /* ignore cached reward errors */ }
      }
      return;
    }

    const formData = new FormData();
    formData.append('file', file);
    formData.append('genre', genre);
    formData.append('explicit', explicit);

    const headers = {};
    const deviceId = getOrCreateKkiriDeviceId();
    if (deviceId) {
      headers['X-KKIRI-Device'] = deviceId;
    }
    if (supabase && user) {
      try {
        const accessToken = await getFreshAccessToken();
        if (accessToken) {
          headers.Authorization = `Bearer ${accessToken}`;
        }
      } catch { /* ignore auth lookup errors */ }
    }
    const fetchOptions = {
      method: 'POST',
      body: formData,
      headers,
    };

    const fetchPromise = fetch(`${API_BASE_URL}/api/predict`, fetchOptions)
      .then(async (res) => {
        if (res.status === 413) {
          return {
            status: 'error',
            detail: isEn
              ? '⚠️ Audio file is too large (max 25MB). Convert to MP3 and try again!'
              : '⚠️ 음원 파일 용량이 너무 큽니다(최대 25MB). MP3 포맷으로 가볍게 변환 후 다시 시도해 주세요!',
          };
        }
        if (res.status === 503) {
          const errData = await res.json().catch(() => ({}));
          return {
            status: 'error',
            detail:
              errData?.detail ||
              (isEn
                ? '⚠️ Analysis servers are briefly busy right now. Please try again in 10 seconds!'
                : '⚠️ 지금 사운드 분석 요청이 몰려 있어요. 10초 뒤 다시 시도해 주세요!'),
          };
        }
        if (!res.ok) {
          const errData = await res.json().catch(() => ({}));
          return {
            status: 'error',
            detail:
              errData?.detail ||
              errData?.message ||
              (isEn ? `Server error (${res.status})` : `서버 응답 오류 (${res.status})`),
          };
        }
        return res.json();
      })
      .then((data) => {
        if (data?.status === 'success') {
          setCachedPrediction(cacheKey, data);
          if (!user) {
            try {
              localStorage.setItem('kkiri_guest_single_used_v1', '1');
            } catch { /* ignore */ }
          }
          if (data?.economy && onApplyEconomy) {
            onApplyEconomy(data.economy);
          }
          const dailyReward = data?.daily_analysis_reward;
          if (dailyReward && typeof dailyReward === 'object') {
            if (!data?.economy && dailyReward.tokens !== undefined && dailyReward.tokens !== null) {
              onSyncShellTokens?.(dailyReward.tokens);
            }
            if (dailyReward.awarded) {
              onAnalysisShellReward?.(dailyReward);
            }
          }
        }
        return data;
      });

    await runWithStepperPacing(fetchPromise);
  };

  const handleSampleLoad = (type) => {
    const isKpop = type === 'kpop';
    setFile({ name: isKpop ? 'K-Pop_MegaHit_Sample.wav' : 'Indie_Demo_Needs_Mixing.wav' });
    replaceAudioUrl(null);

    const sampleData = isKpop
      ? {
          status: 'success',
          file_name: 'K-Pop_MegaHit_Sample.wav',
          genre: 'k-pop',
          detected_genre: 'k-pop',
          genre_confidence: 94,
          prediction_tier: 2,
          prediction_label: '🔥 차트인 유력 · 상위권 포텐셜',
          dual_scores: { genre_score: 91.6, global_score: 88.4, trend_bonus: 1.1, chart_updated_at: '최신 차트' },
          dual_brain: {
            final_hit_score: 91.6,
            left_brain_ml: { score: 92.5, global_score: 89.0, weight: '55%' },
            right_brain_dl: {
              score: 88.0,
              weight: '45%',
              comment: '보컬 선명도와 사운드 텍스처가 최신 글로벌 상업 차트 기준에 부합합니다.',
            },
          },
          extracted_features: {
            tempo: 128, key: 1, mode: 0, loudness: -5.4,
            danceability: 0.85, energy: 0.90, valence: 0.78,
            acousticness: 0.06, liveness: 0.14, speechiness: 0.09, duration_ms: 195000,
          },
          studio_metering: {
            loudness_standard: { integrated_lufs: -6.8, short_term_max_lufs: -5.2, lra_lu: 3.8, streaming_delta_db: -7.2 },
            true_peak: { sample_peak_dbfs: -0.9, true_peak_dbtp: -0.75, headroom_db: 0.75, clipping_status: 'LOUD_MASTER_BORDERLINE' },
            stereo_phase: { is_mono_source: false, phase_correlation: 0.824, min_phase_corr_1s: 0.64, low_120hz_phase_corr: 0.96, low_120hz_side_pct: 2.4, mono_status: 'CLEAN_STEREO_IMAGE' },
            mix_separation_proxy: { center_vocal_focus_db: 5.8, vocal_to_mud_db: 0.9, perc_to_harm_db: -4.2, transient_punch_db: 12.1, vocal_pocket_status: 'FORWARD_CLEAR_POCKET' },
            structure_analysis: { duration_sec: 195.0, intro_end_sec: 15.0, first_chorus_sec: 45.0, outro_start_sec: 145.0, chorus_vs_verse_db: 2.4, hook_timing_status: 'STANDARD_BUILDUP', sections: [] },
          },
          timeline: [
            { name: 'Intro', time_label: '0:00~0:15', start_sec: 0, energy: 50 },
            { name: 'Verse', time_label: '0:15~0:45', start_sec: 15, energy: 68 },
            { name: 'Chorus', time_label: '0:45~1:30', start_sec: 45, energy: 94 },
            { name: 'Outro', time_label: '1:30~3:15', start_sec: 90, energy: 72 },
          ],
          viral_hook: { label: '1:05 ~ 1:20', start_sec: 65, viral_score: 96 },
          similar_tracks: [
            { title: 'Supernova', artist: 'aespa', genre: 'K-POP', similarity: 89.2, ref_specs: '128 BPM · 음압 -5.4dB · 에너지 90% · 그루브 85%' },
            { title: 'Seven (feat. Latto)', artist: 'Jung Kook', genre: 'K-POP', similarity: 86.5, ref_specs: '125 BPM · 음압 -4.5dB · 에너지 83% · 그루브 80%' },
            { title: 'Super Shy', artist: 'NewJeans', genre: 'K-POP', similarity: 84.1, ref_specs: '150 BPM · 음압 -6.0dB · 에너지 82% · 그루브 78%' },
          ],
          vocal_match: {
            tone: '트렌디한 에어리(Airy) 하이틴 팝 보컬',
            artists: 'NewJeans(하니), aespa, Sabrina Carpenter 스타일',
            reason: '통통 튀는 신스 플럭과 리듬 바운스를 살려줄 가볍고 엣지있는 보컬 톤이 숏폼 타율을 극대화합니다.',
          },
          feedback: [
            {
              status: 'good',
              priority: '✅ 차트 강점 유지',
              expected_gain: '최상위 밸런스 유지',
              delta_badge: '1위 레퍼런스 [Supernova (aespa)] 대비 음압 +0.0dB · 에너지 +0%p · 그루브 +0%p | 내 곡 -5.4dB',
              category: '🎚️ [모듈 15] 1위 레퍼런스 [Supernova (aespa)] 부합 스펙트럼 & 마스터 완성도',
              ar_summary: '사운드 밀도, 주파수 밸런스, 128BPM 그루브가 상업 차트 기준선에 완벽히 들어와 있습니다. 15초 숏폼 구간을 중심으로 즉시 음원 유통 및 프로모션을 진행하기에 충분한 체급입니다.',
              text: '평균 음압(-5.4dB)과 벌스→코러스 에너지 상승폭(+26%p)이 최신 K-POP 차트 상위 10% 기준에 완벽히 부합합니다.',
              pro_prescription: {
                step1: '스테레오 저역 정렬: Side 채널 90Hz 이하를 모노화하여 대형 시스템 위상 캔슬 방지',
                step2: '스트리밍 코덱 방어: 라우드니스 노멀라이제이션 왜곡 방지를 위해 -1.0dBTP 마진 유지',
              },
            },
          ],
        }
      : {
          status: 'success',
          file_name: 'Indie_Demo_Needs_Mixing.wav',
          genre: 'indie',
          detected_genre: 'indie',
          genre_confidence: 87,
          prediction_tier: 0,
          prediction_label: '🛠️ 사운드 보강 권장 · 원석 단계',
          dual_scores: { genre_score: 42.5, global_score: 36.8, trend_bonus: -1.9, chart_updated_at: '최신 차트' },
          dual_brain: {
            final_hit_score: 42.5,
            left_brain_ml: { score: 41.0, global_score: 35.0, weight: '55%' },
            right_brain_dl: {
              score: 48.5,
              weight: '45%',
              comment: '데모 수준의 믹싱 질감이 감지됩니다. 보컬 톤 정리 및 마스터링 보강이 필요합니다.',
            },
          },
          extracted_features: {
            tempo: 95, key: 4, mode: 1, loudness: -12.4,
            danceability: 0.45, energy: 0.38, valence: 0.35,
            acousticness: 0.72, liveness: 0.15, speechiness: 0.06, duration_ms: 210000,
          },
          studio_metering: {
            loudness_standard: { integrated_lufs: -14.2, short_term_max_lufs: -11.4, lra_lu: 7.9, streaming_delta_db: 0.2 },
            true_peak: { sample_peak_dbfs: -1.8, true_peak_dbtp: -1.5, headroom_db: 1.5, clipping_status: 'OPTIMAL_STREAMING_CEILING' },
            stereo_phase: { is_mono_source: false, phase_correlation: 0.78, min_phase_corr_1s: 0.52, low_120hz_phase_corr: 0.91, low_120hz_side_pct: 5.1, mono_status: 'CLEAN_STEREO_IMAGE' },
            mix_separation_proxy: { center_vocal_focus_db: 6.4, vocal_to_mud_db: -6.9, perc_to_harm_db: -7.8, transient_punch_db: 13.2, vocal_pocket_status: 'LOW_MID_MUD_MASKING' },
            structure_analysis: { duration_sec: 210.0, intro_end_sec: 20.0, first_chorus_sec: 50.0, outro_start_sec: 158.0, chorus_vs_verse_db: 0.9, hook_timing_status: 'STANDARD_BUILDUP', sections: [] },
          },
          timeline: [
            { name: 'Intro', time_label: '0:00~0:20', start_sec: 0, energy: 30 },
            { name: 'Verse', time_label: '0:20~0:50', start_sec: 20, energy: 45 },
            { name: 'Chorus', time_label: '0:50~1:20', start_sec: 50, energy: 51 },
            { name: 'Outro', time_label: '1:20~2:10', start_sec: 80, energy: 35 },
          ],
          viral_hook: { label: '0:55 ~ 1:10', start_sec: 55, viral_score: 68 },
          similar_tracks: [
            { title: '밤양갱', artist: '비비(BIBI)', genre: 'INDIE', similarity: 81.4, ref_specs: '100 BPM · 음압 -8.2dB · 에너지 45% · 그루브 60%' },
          ],
          vocal_match: {
            tone: '담백한 중저음 브레스 & 감성 인디 보컬',
            artists: '백예린, 아이유(IU), 10CM 스타일',
            reason: '미니멀한 어쿠스틱 편성 위에서 숨소리와 공간감이 몰입도를 주도하는 트랙입니다.',
          },
          feedback: [
            {
              status: 'warning',
              priority: '🚨 우선순위 1 · HIGH',
              expected_gain: '+6.5%p 상승 기대',
              delta_badge: '1위 레퍼런스 [밤양갱 (비비)] 대비 음압 -4.2dB · 에너지 -7%p · 그루브 -15%p',
              category: '🎚️ [모듈 08] 상업 차트 표준 음압 확보 (내 곡 -12.4dB vs 레퍼런스 -8.2dB)',
              ar_summary: '상업 차트 평균(-8.2dB) 다음에 내 곡(-12.4dB)이 재생되면 볼륨과 체급이 확 줄어들어 데모곡처럼 느껴집니다. 상업 마스터링 음압 기준까지 밀도를 끌어올려야 차트 경쟁력이 생깁니다.',
              text: '레퍼런스 대비 음압이 4.2dB 낮아 플레이리스트 연속 재생 시 소리가 작고 힘없게 들립니다.',
              pro_prescription: {
                step1: '목표 음압 세팅: 소프트 클리퍼 + 마스터 리미터 2단 체인으로 -9.0 LUFS 수준까지 음압 확보',
                step2: '초저역 정리: 32Hz 이하 불필요한 Sub-rumble을 하이패스 필터로 컷하여 헤드룸 확보',
              },
            },
            {
              status: 'warning',
              priority: '⚠️ 우선순위 2 · HIGH',
              expected_gain: '+5.0%p 상승 기대',
              delta_badge: '1위 레퍼런스 [밤양갱 (비비)] 대비 | 현재 Verse→Chorus 상승폭 +6% vs 권장 +15% 이상',
              category: '📈 [모듈 10] 후렴구(Chorus) 킬링파트 폭발력 & 기승전결 낙차 설계',
              ar_summary: '벌스와 후렴의 에너지 차이가 작아 리스너가 여기가 하이라이트라고 느낄 카타르시스가 부족합니다. 후렴 직전 반 박자 정적(Silence)과 좌우 더블링 보컬을 투입해 15초 숏폼 구간을 터뜨려야 합니다.',
              text: '벌스(45%)와 후렴구(51%) 에너지 차이가 작아 킬링파트 임팩트가 약합니다.',
              pro_prescription: {
                step1: '전환부 대비: Pre-Chorus 마지막 1박자 드럼을 뮤트(Mute Drop) 처리해 후렴 대비 극대화',
                step2: '스테레오 확장: 코러스 진입 시 신스/코러스 패드 스테레오 폭을 125%로 확장',
              },
            },
          ],
        };

    runWithStepperPacing(Promise.resolve(sampleData));
  };

  // ④ 컴팩트 인포그래픽 「🖼️ 리포트 카드 (PNG)」 Canvas 직접 렌더링 & 즉시 저장 (QR코드 포함)
  const handleDownloadReportCard = async () => {
    if (!result) return;
    setCardExporting(true);
    try {
      const doctorImps = buildDoctorSummaryLines(result, lang).slice(0, 3);
      const activeCoachEntry = result?.deep_coach_by_lang?.[lang] || result?.deep_coach || null;
      const activeCoaching = activeCoachEntry?.coaching || null;
      const hasDeepCoach = Boolean(
        activeCoaching &&
        (activeCoaching.headline ||
          (Array.isArray(activeCoaching.daw_prescriptions) && activeCoaching.daw_prescriptions.length > 0))
      );

      const W = 1080;
      const canvas = document.createElement('canvas');
      canvas.width = W;
      canvas.height = 100;
      const ctx = canvas.getContext('2d');
      const FONT = '"Pretendard", "Malgun Gothic", "Apple SD Gothic Neo", sans-serif';

      const roundRect = (x, y, w, h, r, fill, stroke, lineW = 1.5) => {
        ctx.beginPath();
        ctx.roundRect(x, y, w, h, r);
        if (fill) {
          ctx.fillStyle = fill;
          ctx.fill();
        }
        if (stroke) {
          ctx.lineWidth = lineW;
          ctx.strokeStyle = stroke;
          ctx.stroke();
        }
      };

      const fitText = (text, maxW) => {
        const s = String(text || '');
        if (!s || ctx.measureText(s).width <= maxW) return s;
        let lo = 0;
        let hi = s.length;
        while (lo < hi) {
          const mid = Math.ceil((lo + hi) / 2);
          if (ctx.measureText(s.slice(0, mid) + '…').width <= maxW) {
            lo = mid;
          } else {
            hi = mid - 1;
          }
        }
        return lo > 0 ? s.slice(0, lo) + '…' : '…';
      };

      const wrapLines = (text, maxW, maxLines = 2) => {
        const words = String(text || '').trim().split(/\s+/).filter(Boolean);
        if (words.length === 0) return [];
        const lines = [];
        let current = '';
        for (let i = 0; i < words.length; i += 1) {
          const word = words[i];
          const candidate = current ? `${current} ${word}` : word;
          if (ctx.measureText(candidate).width <= maxW) {
            current = candidate;
            continue;
          }
          if (!current) {
            // Single overlong token: slice cleanly on character boundary
            if (lines.length === maxLines - 1) {
              lines.push(fitText(words.slice(i).join(' '), maxW));
              return lines;
            }
            const chunk = fitText(word, maxW).replace(/…$/, '');
            lines.push(chunk || word.slice(0, 1));
            const rest = word.slice((chunk || word.slice(0, 1)).length);
            if (rest) words.splice(i + 1, 0, rest);
            current = '';
            continue;
          }
          if (lines.length === maxLines - 1) {
            const remainder = [current, ...words.slice(i)].join(' ');
            lines.push(fitText(remainder, maxW));
            return lines;
          }
          lines.push(current);
          current = word;
          if (ctx.measureText(current).width > maxW && lines.length === maxLines - 1) {
            lines.push(fitText(words.slice(i).join(' '), maxW));
            return lines;
          }
        }
        if (current) lines.push(fitText(current, maxW));
        return lines.slice(0, maxLines);
      };

      const scoreY = 228;
      const scoreH = 136;
      const specY = 382;
      const specH = 92;
      const doctorY = 492;
      const itemH = 78;
      const itemGap = 10;
      const itemsBlockH =
        doctorImps.length === 0
          ? 74
          : doctorImps.length * itemH + (doctorImps.length - 1) * itemGap;
      const doctorH = 54 + itemsBlockH + (hasDeepCoach ? 18 : 44);

      // Deep Coach 동적 높이 계산 (실행 완료 시에만 표시)
      let coachLayout = null;
      let coachY = doctorY + doctorH + 18;
      let coachH = 0;
      if (hasDeepCoach) {
        const dawOpt = COACH_DAW_OPTIONS.find((o) => o.id === selectedCoachDaw) || COACH_DAW_OPTIONS[0];
        const dawBadgeText =
          dawOpt.id === 'universal'
            ? (isEn ? 'EASY GUIDE' : '쉬운 가이드')
            : (isEn ? dawOpt.en : dawOpt.ko);

        ctx.font = `800 16px ${FONT}`;
        const headlineLines = wrapLines(activeCoaching.headline || '', W - 188, 2);
        const headlineBoxH = headlineLines.length > 0 ? 22 + headlineLines.length * 24 : 0;

        ctx.font = `700 13.5px ${FONT}`;
        const rxCards = (Array.isArray(activeCoaching.daw_prescriptions) ? activeCoaching.daw_prescriptions : [])
          .slice(0, 3)
          .map((rx, idx) => {
            const knobText = resolveCoachDawKnob(rx, selectedCoachDaw, isEn);
            const knobLines = wrapLines(knobText, W - 188, 2);
            const cardH = 44 + Math.max(1, knobLines.length) * 20;
            return {
              prioLabel: isEn ? `STEP ${idx + 1}` : `${idx + 1}순위`,
              target: String(rx?.target_element || ''),
              fact: String(rx?.measured_fact || ''),
              knobLines,
              cardH,
            };
          });

        const coachNotes = (Array.isArray(activeCoaching.timecode_notes) ? activeCoaching.timecode_notes : []).slice(0, 3);
        const notesBlockH = coachNotes.length > 0 ? 24 + coachNotes.length * 32 + (coachNotes.length - 1) * 6 : 0;

        const rel = activeCoaching.release_action || null;
        const releaseRows = [];
        if (rel?.mastering_target) {
          releaseRows.push({
            label: isEn ? '🎯 Mastering Target: ' : '🎯 마스터링 타겟: ',
            labelColor: '#4ade80',
            text: String(rel.mastering_target),
          });
        }
        if (rel?.shortform_cut_strategy) {
          releaseRows.push({
            label: isEn ? '🎬 15s Short-Form: ' : '🎬 15초 숏폼: ',
            labelColor: '#38bdf8',
            text: String(rel.shortform_cut_strategy),
          });
        }
        const releaseBoxH = releaseRows.length > 0 ? 20 + releaseRows.length * 24 : 0;

        const blocks = [];
        if (headlineBoxH > 0) blocks.push(headlineBoxH);
        if (rxCards.length > 0) {
          const rxTotalH = rxCards.reduce((acc, c) => acc + c.cardH, 0) + (rxCards.length - 1) * 8;
          blocks.push(rxTotalH);
        }
        if (notesBlockH > 0) blocks.push(notesBlockH);
        if (releaseBoxH > 0) blocks.push(releaseBoxH);

        const contentH = blocks.reduce((acc, h) => acc + h, 0) + Math.max(0, blocks.length - 1) * 12;
        coachH = 52 + contentH + 18;
        coachLayout = {
          dawBadgeText,
          headlineLines,
          headlineBoxH,
          rxCards,
          coachNotes,
          notesBlockH,
          releaseRows,
          releaseBoxH,
        };
      }

      const qrY = hasDeepCoach ? coachY + coachH + 18 : doctorY + doctorH + 18;
      const qrH = 148;
      const H = qrY + qrH + 44;

      canvas.height = H;

      // 1. 배경 그라데이션 & 네온 글로우
      ctx.fillStyle = '#09090b';
      ctx.fillRect(0, 0, W, H);
      const g1 = ctx.createRadialGradient(160, 120, 20, 160, 120, 440);
      g1.addColorStop(0, 'rgba(30, 215, 96, 0.16)');
      g1.addColorStop(1, 'rgba(9, 9, 11, 0)');
      ctx.fillStyle = g1;
      ctx.fillRect(0, 0, W, H);
      const g2 = ctx.createRadialGradient(920, 360, 20, 920, 360, 420);
      g2.addColorStop(0, 'rgba(139, 92, 246, 0.14)');
      g2.addColorStop(1, 'rgba(9, 9, 11, 0)');
      ctx.fillStyle = g2;
      ctx.fillRect(0, 0, W, H);

      // 외곽 프레임
      roundRect(24, 24, W - 48, H - 48, 28, 'rgba(18, 18, 24, 0.72)', 'rgba(255, 255, 255, 0.10)', 2);

      // 2. 상단 헤더 (마스코트 + 타이틀 + 장르 배지)
      try {
        const mascot = await new Promise((res, rej) => {
          const im = new Image();
          im.crossOrigin = 'anonymous';
          im.onload = () => res(im);
          im.onerror = rej;
          im.src = '/icon-192.png';
        });
        ctx.save();
        ctx.beginPath();
        ctx.arc(92, 90, 30, 0, Math.PI * 2);
        ctx.clip();
        ctx.drawImage(mascot, 62, 60, 60, 60);
        ctx.restore();
      } catch { /* fallback */ }

      ctx.fillStyle = '#ffffff';
      ctx.font = `900 26px ${FONT}`;
      ctx.fillText('KKIRI AI SOUND PRODUCER', 136, 84);
      ctx.fillStyle = '#1ed760';
      ctx.font = `800 15.5px ${FONT}`;
      ctx.fillText('DUAL-BRAIN AI · SOUND & HIT REPORT', 136, 110);

      const gBadgeText = `✨ ${detectedGenreStr} (${genreConf}%)`;
      ctx.font = `800 17.5px ${FONT}`;
      const gbW = Math.max(166, ctx.measureText(gBadgeText).width + 36);
      roundRect(W - 56 - gbW, 64, gbW, 44, 22, 'rgba(30, 215, 96, 0.16)', 'rgba(30, 215, 96, 0.5)');
      ctx.fillStyle = '#1ed760';
      ctx.textAlign = 'center';
      ctx.fillText(gBadgeText, W - 56 - gbW / 2, 92);
      ctx.textAlign = 'left';

      // 3. 곡 제목 & 등급 배지
      const trackTitle = (result.file_name || 'Untitled Track').replace(/\.[^/.]+$/, '');
      ctx.fillStyle = '#ffffff';
      ctx.font = `900 34px ${FONT}`;
      ctx.fillText(fitText(trackTitle, W - 120), 58, 174);

      ctx.fillStyle = tierTheme?.color || '#1ed760';
      ctx.font = `800 19px ${FONT}`;
      ctx.fillText(tierTheme?.badge || (isEn ? 'AI Analysis Complete' : '🎧 AI 분석 완료'), 58, 206);

      // 4. 듀얼 스코어 카드 2분할
      const cardW = (W - 136) / 2;
      const leftML = result.dual_scores?.engine_a_score ?? result.engine_a_score ?? result.dual_brain?.left_brain_ml?.score ?? hitProbPercent;
      const rightDL = result.dual_scores?.engine_b_score ?? result.engine_b_score ?? result.dual_brain?.right_brain_dl?.score ?? 72;
      const meter = result?.studio_metering || result?.extracted_features?.studio_metering || null;
      const intLufs = meter?.loudness_standard?.integrated_lufs;
      const tpVal = meter?.true_peak?.true_peak_dbtp;
      const hasMeterSummary = intLufs !== undefined && intLufs !== null && tpVal !== undefined && tpVal !== null;

      roundRect(56, scoreY, cardW, scoreH, 20, 'rgba(30, 215, 96, 0.10)', 'rgba(30, 215, 96, 0.45)', 2);
      ctx.fillStyle = '#a1a1aa';
      ctx.font = `700 16.5px ${FONT}`;
      ctx.fillText(
        isEn ? 'HIT SCORE (Composition + Sound)' : 'HIT SCORE (작곡·편곡 + 사운드)',
        80,
        scoreY + 32
      );
      ctx.fillStyle = '#1ed760';
      ctx.font = `900 54px ${FONT}`;
      ctx.fillText(isEn ? `${hitProbPercent} pts` : `${hitProbPercent}점`, 80, scoreY + 94);
      ctx.fillStyle = '#d4d4d8';
      ctx.font = `700 14.5px ${FONT}`;
      ctx.fillText(
        isEn ? `Composition Spec: ${leftML} pts` : `작곡·편곡 점수: ${leftML}점`,
        80,
        scoreY + 120
      );

      const rx = 56 + cardW + 24;
      roundRect(rx, scoreY, cardW, scoreH, 20, 'rgba(139, 92, 246, 0.10)', 'rgba(139, 92, 246, 0.45)', 2);
      ctx.fillStyle = '#a1a1aa';
      ctx.font = `700 16.5px ${FONT}`;
      ctx.fillText(
        isEn ? 'Sound Quality (Deep Audio Scan)' : '사운드 완성도 (청각 정밀 스캔)',
        rx + 24,
        scoreY + 32
      );
      ctx.fillStyle = '#c084fc';
      ctx.font = `900 54px ${FONT}`;
      ctx.fillText(isEn ? `${rightDL} pts` : `${rightDL}점`, rx + 24, scoreY + 94);
      ctx.fillStyle = '#d8b4fe';
      ctx.font = `700 14.5px ${FONT}`;
      ctx.fillText(
        hasMeterSummary
          ? `${Number(intLufs).toFixed(1)} LUFS · TP ${Number(tpVal) > 0 ? '+' : ''}${Number(tpVal).toFixed(1)} dBTP`
          : (isEn ? 'Audio Neural Fidelity Analysis' : '청각 딥러닝 정밀 분석'),
        rx + 24,
        scoreY + 120
      );

      // 5. 핵심 사운드 스펙 4칸 그리드
      const f = result.extracted_features || {};
      const boxW = (W - 152) / 4;
      const loudPrimary =
        intLufs !== undefined && intLufs !== null
          ? `${Number(intLufs).toFixed(1)} LUFS`
          : `${f.loudness ?? '-'} dB`;
      const specs = isEn
        ? [
            ['TEMPO / KEY', `${f.tempo ?? '-'} BPM`, getKeyName(f.key, f.mode)],
            ['LOUDNESS', loudPrimary, `Energy ${Math.round((f.energy ?? 0.5) * 100)}%`],
            ['GROOVE / MOOD', `${Math.round((f.danceability ?? 0.5) * 100)}%`, `Valence ${Math.round((f.valence ?? 0.5) * 100)}%`],
            ['15s VIRAL HOOK', result.viral_hook?.label || '0:45 ~ 1:00', `Viral ${result.viral_hook?.viral_score ?? 80}%`],
          ]
        : [
            ['템포 / 조성', `${f.tempo ?? '-'} BPM`, getKeyName(f.key, f.mode)],
            ['마스터링 음압', loudPrimary, `에너지 ${Math.round((f.energy ?? 0.5) * 100)}%`],
            ['그루브 / 밝기', `${Math.round((f.danceability ?? 0.5) * 100)}%`, `밝기 ${Math.round((f.valence ?? 0.5) * 100)}%`],
            ['🎯 15초 숏폼 훅', result.viral_hook?.label || '0:45 ~ 1:00', `타율 ${result.viral_hook?.viral_score ?? 80}%`],
          ];
      specs.forEach(([lbl, val1, val2], idx) => {
        const bx = 56 + idx * (boxW + 13.3);
        roundRect(bx, specY, boxW, specH, 14, 'rgba(255, 255, 255, 0.04)', 'rgba(255, 255, 255, 0.10)');
        ctx.fillStyle = '#a1a1aa';
        ctx.font = `700 13.5px ${FONT}`;
        ctx.fillText(fitText(lbl, boxW - 28), bx + 14, specY + 25);
        ctx.fillStyle = idx === 3 ? '#1ed760' : '#ffffff';
        ctx.font = `900 19.5px ${FONT}`;
        ctx.fillText(fitText(val1, boxW - 28), bx + 14, specY + 54);
        ctx.fillStyle = '#d4d4d8';
        ctx.font = `600 13.5px ${FONT}`;
        ctx.fillText(fitText(val2, boxW - 28), bx + 14, specY + 78);
      });

      // 6. AI Sound Doctor 핵심 개선 요약 박스 (컴팩트 동적 높이)
      roundRect(56, doctorY, W - 112, doctorH, 18, 'rgba(255, 255, 255, 0.03)', 'rgba(255, 255, 255, 0.10)');
      ctx.fillStyle = '#1ed760';
      ctx.font = `900 17.5px ${FONT}`;
      ctx.fillText(
        isEn ? 'AI SOUND DOCTOR · KEY IMPROVEMENT SUMMARY' : '🛠️ AI SOUND DOCTOR · 핵심 개선 포인트 요약',
        78,
        doctorY + 34
      );

      if (doctorImps.length === 0) {
        roundRect(76, doctorY + 54, W - 152, 74, 12, 'rgba(30, 215, 96, 0.08)', 'rgba(30, 215, 96, 0.35)');
        ctx.fillStyle = '#1ed760';
        ctx.font = `800 16.5px ${FONT}`;
        ctx.fillText(
          fitText(
            isEn
              ? '✅ No urgent sonic bottlenecks detected — release-ready balance.'
              : '✅ 뚜렷한 음향 결함이 감지되지 않았습니다 (상업 발매 가능 밸런스)',
            W - 196
          ),
          98,
          doctorY + 97
        );
      } else {
        let fy = doctorY + 54;
        doctorImps.forEach((imp, idx) => {
          roundRect(76, fy, W - 152, itemH, 12, 'rgba(0, 0, 0, 0.38)', `${imp.badgeCol}55`);

          let gainW = 0;
          if (imp.gain) {
            ctx.fillStyle = '#1ed760';
            ctx.font = `800 14px ${FONT}`;
            gainW = ctx.measureText(String(imp.gain)).width + 18;
            ctx.textAlign = 'right';
            ctx.fillText(String(imp.gain), W - 94, fy + 31);
            ctx.textAlign = 'left';
          }

          ctx.fillStyle = imp.badgeCol;
          ctx.font = `800 15px ${FONT}`;
          const titleMaxW = W - 188 - gainW;
          ctx.fillText(fitText(`[${imp.badge}] ${idx + 1}. ${imp.line}`, titleMaxW), 94, fy + 31);

          if (imp.delta) {
            ctx.fillStyle = '#a1a1aa';
            ctx.font = `600 13.5px ${FONT}`;
            ctx.fillText(fitText(imp.delta, W - 188), 94, fy + 58);
          }
          fy += itemH + itemGap;
        });
      }

      if (!hasDeepCoach) {
        ctx.fillStyle = '#94a3b8';
        ctx.font = `700 13.5px ${FONT}`;
        ctx.fillText(
          fitText(
            isEn
              ? '🎧 Timestamps & precision mix/master fixes available via KKIRI Deep Coach'
              : '🎧 초 단위 직접 청음 & 정밀 믹싱·마스터링 처방은 KKIRI Deep Coach에서 확인하세요',
            W - 156
          ),
          78,
          doctorY + doctorH - 16
        );
      }

      // 6.5. KKIRI Deep Coach 실전 청음 리포트 (Deep Coach 실행 완료 시에만 확장 렌더링)
      if (hasDeepCoach && coachLayout) {
        roundRect(56, coachY, W - 112, coachH, 18, 'rgba(139, 92, 246, 0.08)', 'rgba(168, 85, 247, 0.45)', 1.5);

        ctx.fillStyle = '#c084fc';
        ctx.font = `900 17.5px ${FONT}`;
        ctx.fillText(
          isEn ? '🎧 KKIRI DEEP COACH · AUDITION REPORT' : '🎧 KKIRI DEEP COACH · 실전 청음 리포트',
          78,
          coachY + 34
        );

        ctx.font = `800 13px ${FONT}`;
        const badgeLabel = fitText(coachLayout.dawBadgeText, 210);
        const badgeW = Math.max(88, ctx.measureText(badgeLabel).width + 24);
        roundRect(W - 76 - badgeW, coachY + 14, badgeW, 26, 13, 'rgba(30, 215, 96, 0.14)', 'rgba(30, 215, 96, 0.45)', 1);
        ctx.fillStyle = '#4ade80';
        ctx.textAlign = 'center';
        ctx.fillText(badgeLabel, W - 76 - badgeW / 2, coachY + 31);
        ctx.textAlign = 'left';

        let cy = coachY + 52;

        if (coachLayout.headlineBoxH > 0) {
          roundRect(76, cy, W - 152, coachLayout.headlineBoxH, 12, 'rgba(255, 255, 255, 0.05)', null);
          roundRect(76, cy + 4, 4, coachLayout.headlineBoxH - 8, 2, '#1ed760', null);
          ctx.fillStyle = '#ffffff';
          ctx.font = `800 16px ${FONT}`;
          coachLayout.headlineLines.forEach((line, lIdx) => {
            ctx.fillText(line, 96, cy + 28 + lIdx * 24);
          });
          cy += coachLayout.headlineBoxH + 12;
        }

        if (coachLayout.rxCards.length > 0) {
          coachLayout.rxCards.forEach((card) => {
            roundRect(76, cy, W - 152, card.cardH, 12, 'rgba(9, 9, 14, 0.58)', 'rgba(168, 85, 247, 0.28)', 1.2);

            ctx.font = `800 12.5px ${FONT}`;
            const prioW = Math.max(54, ctx.measureText(card.prioLabel).width + 18);
            roundRect(92, cy + 12, prioW, 22, 7, 'rgba(168, 85, 247, 0.24)', 'rgba(168, 85, 247, 0.45)', 1);
            ctx.fillStyle = '#e9d5ff';
            ctx.textAlign = 'center';
            ctx.fillText(card.prioLabel, 92 + prioW / 2, cy + 27);
            ctx.textAlign = 'left';

            let factW = 0;
            if (card.fact) {
              ctx.font = `700 12.5px ${FONT}`;
              const factStr = fitText(card.fact, 260);
              factW = ctx.measureText(factStr).width + 16;
              ctx.fillStyle = '#93c5fd';
              ctx.textAlign = 'right';
              ctx.fillText(factStr, W - 94, cy + 27);
              ctx.textAlign = 'left';
            }

            const targetX = 92 + prioW + 10;
            const targetMaxW = Math.max(120, W - 94 - factW - targetX);
            ctx.fillStyle = '#ffffff';
            ctx.font = `800 14.5px ${FONT}`;
            ctx.fillText(fitText(card.target, targetMaxW), targetX, cy + 28);

            ctx.fillStyle = '#4ade80';
            ctx.font = `700 13.5px ${FONT}`;
            card.knobLines.forEach((kLine, kIdx) => {
              ctx.fillText(kLine, 94, cy + 51 + kIdx * 20);
            });

            cy += card.cardH + 8;
          });
          cy += 4;
        }

        if (coachLayout.coachNotes.length > 0) {
          ctx.fillStyle = '#a1a1aa';
          ctx.font = `800 13px ${FONT}`;
          ctx.fillText(
            isEn ? '⏱️ TIMECODE EAR NOTES' : '⏱️ 초 단위 청음 노트',
            78,
            cy + 15
          );
          let ny = cy + 24;
          coachLayout.coachNotes.forEach((note) => {
            roundRect(76, ny, W - 152, 32, 9, 'rgba(255, 255, 255, 0.035)', 'rgba(255, 255, 255, 0.08)', 1);

            const tLabel = fitText(String(note?.time_label || '0:00'), 54);
            roundRect(84, ny + 5, 62, 22, 6, 'rgba(30, 215, 96, 0.14)', 'rgba(30, 215, 96, 0.32)', 1);
            ctx.fillStyle = '#1ed760';
            ctx.font = `800 12.5px ${FONT}`;
            ctx.textAlign = 'center';
            ctx.fillText(tLabel, 84 + 31, ny + 20);
            ctx.textAlign = 'left';

            const rawTag = String(note?.tag || 'ARRANGEMENT_TIP').toUpperCase();
            const tagSpec =
              rawTag === 'KILLING_PART'
                ? {
                    text: isEn ? 'KILLING' : '킬링파트',
                    fill: 'rgba(30, 215, 96, 0.14)',
                    stroke: 'rgba(30, 215, 96, 0.36)',
                    col: '#86efac',
                  }
                : rawTag === 'MIX_BOTTLENECK'
                  ? {
                      text: isEn ? 'MIX FIX' : '믹스 체크',
                      fill: 'rgba(251, 113, 133, 0.14)',
                      stroke: 'rgba(251, 113, 133, 0.36)',
                      col: '#fda4af',
                    }
                  : {
                      text: isEn ? 'ARRANGE' : '편곡 팁',
                      fill: 'rgba(56, 189, 248, 0.14)',
                      stroke: 'rgba(56, 189, 248, 0.36)',
                      col: '#7dd3fc',
                    };

            ctx.font = `800 11.5px ${FONT}`;
            const tagW = Math.max(58, ctx.measureText(tagSpec.text).width + 16);
            const tagX = 154;
            roundRect(tagX, ny + 5, tagW, 22, 6, tagSpec.fill, tagSpec.stroke, 1);
            ctx.fillStyle = tagSpec.col;
            ctx.textAlign = 'center';
            ctx.fillText(tagSpec.text, tagX + tagW / 2, ny + 20);
            ctx.textAlign = 'left';

            const commentX = tagX + tagW + 10;
            const commentMaxW = Math.max(120, W - 92 - commentX);
            ctx.fillStyle = '#e4e4e7';
            ctx.font = `600 13px ${FONT}`;
            ctx.fillText(fitText(String(note?.comment || ''), commentMaxW), commentX, ny + 21);

            ny += 38;
          });
          cy += coachLayout.notesBlockH + 12;
        }

        if (coachLayout.releaseBoxH > 0) {
          roundRect(76, cy, W - 152, coachLayout.releaseBoxH, 11, 'rgba(30, 215, 96, 0.07)', 'rgba(30, 215, 96, 0.26)', 1);
          coachLayout.releaseRows.forEach((row, rIdx) => {
            const ry = cy + 25 + rIdx * 24;
            ctx.font = `800 13px ${FONT}`;
            const lblW = ctx.measureText(row.label).width;
            ctx.fillStyle = row.labelColor;
            ctx.fillText(row.label, 92, ry);
            ctx.fillStyle = '#e4e4e7';
            ctx.font = `600 13px ${FONT}`;
            ctx.fillText(fitText(row.text, Math.max(120, W - 188 - lblW)), 92 + lblW, ry);
          });
        }
      }

      // 7. 하단 QR 코드 배너 (앱 미설치자 즉시 접속)
      roundRect(56, qrY, W - 112, qrH, 18, 'rgba(30, 215, 96, 0.08)', 'rgba(30, 215, 96, 0.35)', 1.5);
      const qrCanvas = document.createElement('canvas');
      const { default: QRCode } = await import('qrcode');
      await QRCode.toCanvas(qrCanvas, 'https://kkiri-ai.netlify.app', {
        width: 116,
        margin: 1,
        color: { dark: '#09090b', light: '#ffffff' },
      });
      roundRect(76, qrY + 16, 116, 116, 10, '#ffffff');
      ctx.drawImage(qrCanvas, 76, qrY + 16, 116, 116);

      ctx.fillStyle = '#ffffff';
      ctx.font = `900 21.5px ${FONT}`;
      ctx.fillText(
        fitText(
          isEn ? 'Scan QR for instant AI track analysis!' : '📱 앱 없이 QR 스캔으로 내 곡도 10초 무료 AI 분석!',
          W - 290
        ),
        214,
        qrY + 50
      );
      ctx.fillStyle = '#1ed760';
      ctx.font = `800 17.5px ${FONT}`;
      ctx.fillText('https://kkiri-ai.netlify.app', 214, qrY + 82);
      ctx.fillStyle = '#a1a1aa';
      ctx.font = `600 14px ${FONT}`;
      ctx.fillText(
        fitText(
          isEn
            ? '* Commercial fit measured purely via audio DNA & chart specs—zero hype bias'
            : '※ 외부 마케팅·팬덤 변수를 배제한 순수 오디오 스펙·딥러닝 기반 상업 시장 부합도',
          W - 290
        ),
        214,
        qrY + 114
      );

      // 9. OS 공유 팝업 없이 즉시 PNG 파일 다운로드
      const cleanName = (result.file_name || 'Track').replace(/\.[^/.]+$/, '');
      const fileName = `KKIRI_AR_Card_${cleanName}.png`;
      canvas.toBlob((blob) => {
        if (!blob) {
          setCardExporting(false);
          return;
        }
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = fileName;
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 2000);
        setCardExporting(false);
      }, 'image/png');
    } catch {
      alert(isEn ? 'An error occurred while generating the report card image.' : '리포트 카드 이미지 생성 중 오류가 발생했습니다.');
      setCardExporting(false);
    }
  };

  const getScoreValue = (res) => {
    if (!res) return 0;
    if (res.dual_scores?.genre_score !== undefined) return Math.round(res.dual_scores.genre_score);
    if (res.dual_brain?.final_hit_score !== undefined) return Math.round(res.dual_brain.final_hit_score);
    if (res.probabilities?.tier_2 !== undefined) return Math.round(res.probabilities.tier_2 * 100);
    return 70;
  };

  const getTierTheme = (tier) => {
    if (tier === 2) {
      return {
        badge: isEn ? '🔥 Chart-Ready Hit Potential' : '🔥 차트인 유력 (Hit Potential)',
        color: '#1ed760',
        comment: isEn
          ? 'Strong commercial punch and sonic texture. Recommended as a priority title track.'
          : '대중적 타격감과 사운드 질감이 뛰어납니다. 타이틀곡 선정 및 적극적인 투자를 권장합니다.',
      };
    }
    if (tier === 1) {
      return {
        badge: isEn ? '✨ Promising Commercial Track' : '✨ 상업 발매 유망 (Promising Track)',
        color: '#8b5cf6',
        comment: isEn
          ? 'Distinct sonic character with solid specs. Fine-tune with the mix prescriptions below to level up.'
          : '뚜렷한 장르적 색채와 준수한 스펙을 갖춘 트랙입니다. 아래 처방전으로 디테일을 다듬으면 완성도가 급상승합니다.',
      };
    }
    return {
      badge: isEn ? '🛠️ Mix Rebuild Recommended (Demo Stage)' : '🛠️ 사운드 리빌딩 권장 (Demo Stage)',
      color: '#a1a1aa',
      comment: isEn
        ? 'Currently sits outside commercial chart benchmarks. Check [AI Sound Doctor] below for priority fixes.'
        : '현재 상업 차트 기준과 다소 편차가 있습니다. 아래 [AI 사운드 닥터]에서 시급한 보강 처방전을 확인하세요.',
    };
  };

  const hitProbPercent = getScoreValue(result);
  const detectedGenreStr = (result?.detected_genre || result?.genre || 'k-pop').toUpperCase();
  const genreConf = result?.genre_confidence || 92;
  const tierTheme = result ? getTierTheme(result.prediction_tier) : null;
  const activeSteps = isEn ? STEPPER_STEPS_EN : STEPPER_STEPS;
  const activeGenres = isEn ? GENRE_LIST_EN : GENRE_LIST;
  const doctorImprovements = result ? buildDoctorSummaryLines(result, lang) : [];
  const doctorGoodSummary = result ? buildDoctorGoodSummary(result, lang) : null;
  const activeDeepCoach = result?.deep_coach_by_lang?.[lang] || result?.deep_coach || null;
  const coaching = activeDeepCoach?.coaching || null;
  const deepCoachTagLabels = {
    KILLING_PART: isEn ? 'KILLING PART' : '킬링 파트',
    MIX_BOTTLENECK: isEn ? 'MIX BOTTLENECK' : '믹싱 병목',
    ARRANGEMENT_TIP: isEn ? 'ARRANGEMENT TIP' : '편곡 팁',
  };
  const triggerReattachAudio = () => {
    reattachIntentRef.current = 'play_only';
    reattachFileInputRef.current?.click();
  };
  const openDoctorFromDna = () => {
    setReportTab('doctor');
    reportTabsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };
  const isBuiltInSample =
    result?.file_name === 'K-Pop_MegaHit_Sample.wav' ||
    result?.file_name === 'Indie_Demo_Needs_Mixing.wav';

  // =====================================================================
  // [로딩 화면] 4단계 라이브 파이프라인 스테퍼
  // =====================================================================
  if (loading) {
    return (
      <div className="app-stage-container">
        <div className="glass-panel loading-studio-card">
          <div className="kkiri-loading-stage">
            <img src="/kkiri-loading.webp" alt="KKIRI" />
          </div>
          <h3 className="loading-dynamic-title">{activeSteps[loadingStep]}</h3>
          <p className="loading-sub-desc">
            {isEn
              ? 'Dual-Brain Engines (Chart Structure AI & Deep Audio AI) are scanning your highlight.'
              : '좌뇌(차트 스펙 분석 엔진)와 우뇌(청각 딥러닝 엔진)가 하이라이트 구간을 정밀 분석 중입니다'}
          </p>
          <div className="loading-step-bar">
            <div
              className="loading-step-fill"
              style={{ width: `${((loadingStep + 1) / activeSteps.length) * 100}%` }}
            />
          </div>

          <div className="stepper-checklist" style={{ marginTop: '16px' }}>
            {activeSteps.map((msg, idx) => (
              <div
                key={idx}
                className={`stepper-item ${loadingStep === idx ? 'active' : loadingStep > idx ? 'done' : ''}`}
              >
                {loadingStep > idx ? '✓ ' : loadingStep === idx ? '● ' : '○ '}
                {msg}
              </div>
            ))}
          </div>

          {showSlowNotice && (
            <div
              style={{
                marginTop: '16px',
                padding: '11px 14px',
                borderRadius: '10px',
                background: 'rgba(56, 189, 248, 0.1)',
                border: '1px solid rgba(56, 189, 248, 0.28)',
                fontSize: '12.5px',
                color: '#bae6fd',
                lineHeight: 1.55,
              }}
            >
              <strong>
                {isEn
                  ? 'First-run analysis can take a few extra seconds.'
                  : '처음 분석할 땐 조금 오래 기다려도 걱정 마세요!'}
              </strong>
              <br />
              {isEn
                ? 'KKIRI is waking up the AI audio engine — '
                : 'KKIRI가 음악을 정밀하게 분석하는 중이니까요 '}
              <span style={{ color: '#94a3b8' }}>
                {isEn
                  ? '(Subsequent tracks run much faster!)'
                  : '(두 번째 곡부터는 훨씬 빨라집니다!)'}
              </span>
            </div>
          )}
        </div>
      </div>
    );
  }

  // =====================================================================
  // [STEP 1] 첫 화면: 미니멀 스튜디오 업로드 라운지
  // =====================================================================
  if (viewStep === 'input') {
    return (
      <div className="app-stage-container">
        <section className="glass-panel lounge-card">
          {nonMusicNotice && (
            <div
              style={{
                marginBottom: '16px',
                padding: '16px',
                borderRadius: '14px',
                background: 'linear-gradient(135deg, rgba(16, 20, 32, 0.96) 0%, rgba(28, 18, 42, 0.94) 100%)',
                border: '1px solid rgba(139, 92, 246, 0.45)',
                boxShadow: '0 8px 26px rgba(0, 0, 0, 0.35)',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                textAlign: 'center',
                gap: '10px',
              }}
            >
              <div className="kkiri-holo-avatar">
                <img src="/icon-192.png" alt="KKIRI" />
                <span className="kkiri-live-dot" />
              </div>
              <div style={{ fontSize: '14.5px', fontWeight: 900, color: '#ffffff', lineHeight: 1.45 }}>
                {nonMusicNotice.title}
              </div>
              <div style={{ fontSize: '12.5px', color: '#d4d4d8', lineHeight: 1.55, maxWidth: '460px' }}>
                {nonMusicNotice.message}
              </div>
              <button
                type="button"
                onClick={() => {
                  setNonMusicNotice(null);
                  fileInputRef.current?.click();
                }}
                style={{
                  marginTop: '4px',
                  padding: '9px 16px',
                  borderRadius: '999px',
                  border: '1px solid rgba(30, 215, 96, 0.6)',
                  background: 'rgba(30, 215, 96, 0.16)',
                  color: '#1ed760',
                  fontSize: '12.5px',
                  fontWeight: 850,
                  cursor: 'pointer',
                }}
              >
                {isEn ? 'Select Another Audio Track' : '다른 음악 파일 선택하기'}
              </button>
            </div>
          )}

          <div className="lounge-header">
            <h2 className="lounge-title">
              {isEn ? 'Upload a track to analyze' : '분석할 음원을 올려주세요'}
            </h2>
            <p className="lounge-subtitle">
              {isEn
                ? 'Get instant chart potential scores and mixing prescriptions.'
                : '차트 경쟁력과 믹싱 처방을 바로 분석합니다.'}
            </p>
          </div>

          <input
            type="file"
            ref={fileInputRef}
            accept="audio/*,.mp3,.wav,.m4a"
            style={{ display: 'none' }}
            onChange={(e) => handleFileChange(e.target.files[0])}
          />

          {/* 수정본 비교 대기 배너 */}
          {(() => {
            const pinnedCompareEntry = pinnedCompareEntryId
              ? history.find((h) => String(h.id) === String(pinnedCompareEntryId))
              : null;
            if (!pinnedCompareEntry?.data) return null;
            const prevScore = extractMetrics(pinnedCompareEntry.data).overall;
            return (
              <div className="pinned-compare-banner">
                <div className="pinned-compare-left">
                  <span style={{ fontSize: '11px', fontWeight: 850, color: '#1ed760' }}>
                    {isEn ? '🔄 REVISION COMPARE MODE' : '🔄 수정본 성장 비교 대기 중'}
                  </span>
                  <span
                    style={{
                      fontSize: '12px',
                      fontWeight: 700,
                      color: '#ffffff',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                    }}
                  >
                    {isEn
                      ? `Next upload compares vs. "${pinnedCompareEntry.data.file_name}" (${prevScore} pts)`
                      : `다음에 올릴 곡을 "${pinnedCompareEntry.data.file_name}" (${prevScore}점)과 바로 비교합니다`}
                  </span>
                </div>
                <button
                  type="button"
                  className="pinned-compare-clear-btn"
                  onClick={() => setPinnedCompareEntryId(null)}
                >
                  {isEn ? 'Cancel ✕' : '해제 ✕'}
                </button>
              </div>
            );
          })()}

          {/* 음원 업로드 + 미리듣기 파형 일체형 카드 */}
          <div
            className={`lounge-dropzone ${file ? 'has-file' : ''}`}
            onClick={() => {
              if (!file) fileInputRef.current?.click();
            }}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              handleFileChange(e.dataTransfer.files[0]);
            }}
          >
            {file ? (
              <div onClick={(e) => e.stopPropagation()}>
                <div className="lounge-dropzone-file-bar">
                  <div className="selected-file-pill">✓ {file.name}</div>
                  <button
                    type="button"
                    className="change-file-btn"
                    onClick={() => fileInputRef.current?.click()}
                  >
                    {isEn ? 'Change File' : '다른 음원 변경'}
                  </button>
                </div>

                {audioUrl && (
                  <div className="lounge-dropzone-waveform">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                      <span style={{ fontSize: '11px', fontWeight: 800, color: '#1ed760' }}>
                        PRE-LISTEN STUDIO WAVEFORM
                      </span>
                      <span style={{ fontSize: '11px', color: '#a1a1aa' }}>
                        {currentTime} / {duration}
                      </span>
                    </div>
                    <div ref={waveformRef} className="waveform-container" />
                    <button
                      type="button"
                      className="analyze-btn"
                      style={{ marginTop: '8px', marginBottom: 0, padding: '9px', fontSize: '12.5px' }}
                      onClick={togglePlay}
                    >
                      {isPlaying
                        ? (isEn ? '⏸ Pause' : '⏸ 일시정지 (Pause)')
                        : (isEn ? '▶ Pre-Listen Waveform' : '▶ 분석 전 음원 파형 미리 들어보기')}
                    </button>
                  </div>
                )}
              </div>
            ) : (
              <>
                <div className="bounce-pulse-ring">
                  <span className="eq-bar"></span>
                  <span className="eq-bar"></span>
                  <span className="eq-bar"></span>
                  <span className="eq-bar"></span>
                  <span className="eq-bar"></span>
                </div>
                <div className="dropzone-main-text">
                  {isEn
                    ? 'Tap to select an audio file (.mp3 / .wav) or drag & drop here'
                    : '터치하여 데모 음원(.mp3 / .wav) 선택 또는 마우스로 끌어다 놓기'}
                </div>
                <div className="dropzone-sub-text">
                  {isEn
                    ? 'Studio Waveform Scan · Up to 6 min / 25MB (.mp3, .wav, .m4a, .flac)'
                    : '고해상도 파형 스캔 · 최대 6분 / 25MB 이하 (.mp3, .wav, .m4a, .flac)'}
                </div>
              </>
            )}
          </div>

          {/* 타겟 발매 장르 (AI 자동 감지 기본) */}
          <div style={{ marginBottom: '12px' }}>
            <label className="control-label">
              {isEn ? 'Target Release Genre' : '타겟 발매 장르'}
            </label>
            <select
              className="custom-select"
              value={genre}
              onChange={(e) => setGenre(e.target.value)}
            >
              {activeGenres.map((g) => (
                <option key={g.value} value={g.value}>
                  {g.label}
                </option>
              ))}
            </select>
          </div>

          <button className="analyze-btn" onClick={handleAnalyze}>
            {isEn ? 'Start Track Analysis' : '곡 정밀 분석 시작'}
          </button>

          <div
            style={{
              marginTop: '8px',
              fontSize: '11.5px',
              color: '#71717a',
              textAlign: 'center',
              lineHeight: 1.45,
            }}
          >
            <span style={{ color: '#4ade80', fontWeight: 700 }}>
              {isEn ? '🔒 Zero-Retention' : '🔒 Zero-Retention'}
            </span>
            {' · '}
            {isEn
              ? 'Deleted right after analysis · Never used for AI training'
              : '분석 직후 음원 즉시 파기 · AI 학습 미사용'}
          </div>

          {/* 최근 분석 아카이브 (최신 5곡 + 마이페이지 전체 관리 바로가기) */}
          {history.length > 0 && (
            <div style={{ marginTop: '16px', paddingTop: '12px', borderTop: '1px solid rgba(255,255,255,0.08)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px', fontSize: '12px', fontWeight: 800 }}>
                <span>
                  {isEn ? 'Recent Tracks (Tap to Open Report)' : '최근 분석 트랙 (터치 시 리포트 열기)'}
                </span>
                {onOpenMyPageTracks ? (
                  <button
                    type="button"
                    style={{ background: 'none', border: 'none', color: '#7dd3fc', fontSize: '11.5px', fontWeight: 800, cursor: 'pointer' }}
                    onClick={onOpenMyPageTracks}
                  >
                    {isEn ? `Manage All (${history.length}/${MAX_HISTORY_ITEMS}) →` : `전체 관리 (${history.length}/${MAX_HISTORY_ITEMS}) →`}
                  </button>
                ) : (
                  <button type="button" style={{ background: 'none', border: 'none', color: '#71717a', fontSize: '11px', cursor: 'pointer' }} onClick={clearHistory}>
                    {isEn ? 'Clear' : '비우기'}
                  </button>
                )}
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                {history.slice(0, 5).map((item) => {
                  const score = extractMetrics(item.data).overall;
                  const badgeColor =
                    item.data.prediction_tier === 2 ? '#1ed760' : item.data.prediction_tier === 1 ? '#a78bfa' : '#a1a1aa';

                  return (
                    <div
                      key={item.id}
                      className="recent-track-row"
                      onClick={() => openSavedReportEntry(item)}
                    >
                      <div style={{ minWidth: 0 }}>
                        <div
                          style={{
                            fontSize: '12.5px',
                            fontWeight: 700,
                            color: '#fff',
                            overflow: 'hidden',
                            textOverflow: 'ellipsis',
                            whiteSpace: 'nowrap',
                          }}
                        >
                          {item.data.file_name}
                        </div>
                        <div style={{ fontSize: '10.5px', color: '#a1a1aa' }}>
                          {(item.data.detected_genre || item.data.genre || 'POP').toUpperCase()} · {item.dateLabel || item.timestamp}
                        </div>
                      </div>
                      <div className="recent-track-actions">
                        <button
                          type="button"
                          className="recent-compare-btn"
                          onClick={(e) => {
                            e.stopPropagation();
                            setPinnedCompareEntryId(item.id);
                            window.scrollTo({ top: 0, behavior: 'smooth' });
                          }}
                        >
                          {isEn ? '🔄 Revise' : '🔄 수정본 비교'}
                        </button>
                        <div
                          style={{
                            color: badgeColor,
                            border: `1px solid ${badgeColor}55`,
                            background: `${badgeColor}15`,
                            padding: '3px 9px',
                            borderRadius: '999px',
                            fontSize: '12px',
                            fontWeight: 800,
                          }}
                        >
                          {isEn ? `${score} pts →` : `${score}점 →`}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </section>
      </div>
    );
  }

  // =====================================================================
  // [STEP 2] 전용 결과 리포트 화면 (Wavesurfer + 원형 게이지 + 3단 탭 + PNG 포토카드)
  // =====================================================================
  return (
    <div className="app-stage-container result-dashboard">
      <input
        ref={reattachFileInputRef}
        type="file"
        accept="audio/*,.mp3,.wav,.m4a,.flac,.ogg,.aac"
        style={{ display: 'none' }}
        onChange={handleReattachAudioFile}
      />
      {/* 상단 네비게이션 바 (PDF 대신 리포트 카드 PNG 저장) */}
      <div className="report-nav-header">
        <button
          type="button"
          className="back-to-lounge-btn"
          onClick={() => {
            if (wavesurferRef.current) {
              try { wavesurferRef.current.stop(); } catch { /* ignore */ }
            }
            setNonMusicNotice(null);
            setIsPlaying(false);
            setCurrentTime('0:00');
            setDuration('0:00');
            setViewStep('input');
          }}
        >
          {isEn ? '← Analyze Another Track' : '← 다른 곡 분석하기'}
        </button>

        <button
          type="button"
          className="pdf-export-btn"
          style={{ width: 'auto', marginTop: 0, padding: '8px 14px' }}
          onClick={handleDownloadReportCard}
          disabled={cardExporting}
        >
          {cardExporting
            ? (isEn ? 'Exporting Card...' : '이미지 생성 중...')
            : (isEn ? '↓ Save Report Card (PNG)' : '↓ 리포트 카드 저장 (PNG)')}
        </button>
      </div>

      {/* 히스토리 성장 비교 카드 (AI 자동 매칭 또는 수동 선택) */}
      {(() => {
        const otherHistoryItems = history.filter((item) => {
          if (!item?.data) return false;
          if (currentEntryId !== null && currentEntryId !== undefined) {
            return String(item.id) !== String(currentEntryId);
          }
          return item.data !== result;
        });
        if (otherHistoryItems.length === 0) return null;

        let activeMatch = null;
        let matchSource = 'auto';
        if (compareTargetId === 'none') {
          activeMatch = null;
        } else if (compareTargetId !== 'auto') {
          const found = otherHistoryItems.find((h) => String(h.id) === String(compareTargetId));
          if (found) {
            activeMatch = { entry: found, matchReason: 'manual' };
            matchSource = 'manual';
          }
        } else {
          activeMatch = findBestPreviousMatch(result, history, currentEntryId);
          matchSource = activeMatch?.matchReason || 'auto';
        }

        const growth = activeMatch?.entry
          ? buildGrowthComparison(result, activeMatch.entry, lang, {
              includeChecklist: matchSource !== 'manual',
            })
          : null;
        const checklist = growth?.revisionChecklist || null;
        const hasRevisionChecklist = Boolean(checklist && checklist.totalCount > 0);
        const selectValue = activeMatch?.entry ? String(activeMatch.entry.id) : 'none';

        const formatOptionLabel = (item) => {
          const m = extractMetrics(item.data);
          const dt = item.dateLabel || item.timestamp || '';
          const nm = String(item.data?.file_name || 'Track').slice(0, 26);
          return `${nm} (${m.overall}${isEn ? 'pts' : '점'}${dt ? ` · ${dt}` : ''})`;
        };

        const renderDeltaText = (val, unit = '', invertGood = false) => {
          if (val === 0) return { text: `±0${unit}`, color: '#7dd3fc' };
          const positive = val > 0;
          const isGood = invertGood ? !positive : positive;
          const sign = positive ? '+' : '';
          return {
            text: `${positive ? '▲' : '▼'} ${sign}${val}${unit}`,
            color: isGood ? '#1ed760' : '#fbbf24',
          };
        };

        if (!growth) {
          return (
            <div className="growth-manual-bar">
              <span style={{ fontSize: '11.5px', fontWeight: 800, color: '#bae6fd', whiteSpace: 'nowrap' }}>
                {isEn ? '📈 Compare' : '📈 이전 곡 비교'}
              </span>
              <select
                className="growth-compare-select"
                value="none"
                onChange={(e) => setCompareTargetId(e.target.value)}
                aria-label={isEn ? 'Select previous track to compare' : '비교할 이전 분석 곡 선택'}
              >
                <option value="none">
                  {isEn ? 'Select previous track...' : '이전 곡 선택 ▾'}
                </option>
                {otherHistoryItems.map((item) => (
                  <option key={item.id} value={String(item.id)}>
                    {formatOptionLabel(item)}
                  </option>
                ))}
              </select>
            </div>
          );
        }

        const badgeText =
          matchSource === 'manual'
            ? (isEn ? '📌 Selected Comparison' : '📌 직접 선택 비교')
            : hasRevisionChecklist
              ? (isEn ? '🔄 v1 → v2 Mix Revision' : '🔄 v1 → v2 리비전 체크')
              : matchSource === 'audio_dna'
                ? (isEn ? '🧬 Audio Skeleton Match' : '🧬 오디오 골격 자동 매칭')
                : (isEn ? '📈 AI Auto Growth Match' : '📈 AI 이전 버전 자동 감지');

        const deltaClass = growth.overallDelta > 0 ? 'up' : growth.overallDelta < 0 ? 'down' : 'same';
        const overallBadge =
          growth.overallDelta > 0
            ? (isEn ? `▲ +${growth.overallDelta} pts Growth 🔥` : `▲ +${growth.overallDelta}점 성장! 🔥`)
            : growth.overallDelta < 0
              ? (isEn ? `▼ ${growth.overallDelta} pts vs. Prev` : `▼ ${growth.overallDelta}점 변동`)
              : (isEn ? '±0.0 pts Steady' : '±0.0점 동일 유지');

        const structD = renderDeltaText(growth.structureDelta, isEn ? '' : '점');
        const soundD = renderDeltaText(growth.soundDelta, isEn ? '' : '점');
        const loudD = renderDeltaText(growth.loudnessDelta, 'dB');
        const energyD = renderDeltaText(growth.energyDelta, '%p');

        return (
          <div className="growth-compare-card">
            <div className="growth-compare-head">
              <span className="growth-compare-badge">{badgeText}</span>
              <select
                className="growth-compare-select"
                value={selectValue}
                onChange={(e) => setCompareTargetId(e.target.value)}
                aria-label={isEn ? 'Change comparison track' : '비교 기준 곡 변경'}
              >
                {otherHistoryItems.map((item) => (
                  <option key={item.id} value={String(item.id)}>
                    {isEn ? `vs. ${formatOptionLabel(item)}` : `비교: ${formatOptionLabel(item)}`}
                  </option>
                ))}
                <option value="none">
                  {isEn ? 'Hide comparison (View as new track)' : '비교 끄기 (새 곡으로 보기)'}
                </option>
              </select>
            </div>

            <div className="growth-hero-row">
              <div className="growth-score-trail">
                <span style={{ fontSize: '12px', color: '#a1a1aa', fontWeight: 700 }}>
                  {isEn ? 'Overall Hit Score' : '종합 히트 점수'}
                </span>
                <strong style={{ fontSize: '15px', color: '#d4d4d8' }}>
                  {isEn ? `${growth.prev.overall}` : `${growth.prev.overall}점`}
                </strong>
                <span style={{ color: '#71717a', fontWeight: 800 }}>→</span>
                <strong style={{ fontSize: '19px', color: '#ffffff' }}>
                  {isEn ? `${growth.cur.overall} pts` : `${growth.cur.overall}점`}
                </strong>
              </div>
              <span className={`growth-delta-pill ${deltaClass}`}>{overallBadge}</span>
            </div>

            {hasRevisionChecklist ? (
              <div className="growth-revision-box">
                <div className="growth-compact-strip">
                  <span>
                    {isEn ? 'Mix Quality' : '사운드 완성도'}{' '}
                    <strong>{growth.prev.sound} → {growth.cur.sound}</strong>{' '}
                    <span style={{ color: soundD.color }}>({soundD.text})</span>
                  </span>
                  <span style={{ opacity: 0.45 }}>·</span>
                  <span>
                    {isEn ? 'Loudness' : '음압'}{' '}
                    <strong>{growth.prev.loudness} → {growth.cur.loudness}dB</strong>
                  </span>
                </div>

                <div className="growth-revision-head">
                  <span className="growth-revision-title">
                    {isEn ? '🎯 Mix Prescription Check' : '🎯 직전 처방 해결 리포트'}
                  </span>
                  <span
                    className={`growth-revision-summary ${
                      checklist.remainingCount === 0 ? 'clear' : 'progress'
                    }`}
                  >
                    {checklist.remainingCount === 0
                      ? (isEn ? `All ${checklist.totalCount} fixed ✓` : `${checklist.totalCount}건 모두 해결 ✓`)
                      : (isEn
                          ? `${checklist.resolvedCount}/${checklist.totalCount} Fixed`
                          : `${checklist.totalCount}건 중 ${checklist.resolvedCount}건 해결`)}
                  </span>
                </div>

                <div className="growth-revision-list">
                  {checklist.items.map((item) => {
                    const stateClass = item.solved
                      ? 'solved'
                      : item.improved
                        ? 'improved'
                        : 'pending';
                    const pillText = item.solved
                      ? (isEn ? '✓ Fixed' : '✓ 해결')
                      : item.improved
                        ? (isEn ? '↗ Better' : '↗ 개선중')
                        : (isEn ? '⏳ Left' : '⏳ 남음');
                    return (
                      <div key={item.id} className={`growth-revision-row ${stateClass}`}>
                        <span className={`growth-revision-pill ${stateClass}`}>{pillText}</span>
                        <div className="growth-revision-copy">
                          <div className="growth-revision-label">{item.label}</div>
                          <div className="growth-revision-detail">{item.detail}</div>
                        </div>
                      </div>
                    );
                  })}
                </div>

                {checklist.remainingCount > 0 ? (
                  <button
                    type="button"
                    className="growth-revision-cta"
                    onClick={() => {
                      setReportTab('doctor');
                      setTimeout(() => {
                        deepCoachSectionRef.current?.scrollIntoView({
                          behavior: 'smooth',
                          block: 'center',
                        });
                      }, 80);
                    }}
                  >
                    {isEn
                      ? `🎛️ Fix remaining ${checklist.remainingCount} in your DAW · Deep Coach (${isHubAdmin ? 'ADMIN ∞' : effectiveDeepCoachCost === 0 ? 'Daily Free 1x' : `🐚 ${effectiveDeepCoachCost}`}) →`
                      : `🎛️ 남은 ${checklist.remainingCount}건 DAW 노브 처방 받기 · Deep Coach (${isHubAdmin ? 'ADMIN 무제한' : effectiveDeepCoachCost === 0 ? '오늘 1회 무료' : `🐚 ${effectiveDeepCoachCost}`}) →`}
                  </button>
                ) : (
                  <div className="growth-revision-clear-note">
                    {isEn
                      ? '🏆 Every prior mix check passed! Ready for AI Mastering & Cover Art below.'
                      : '🏆 직전 믹스 처방을 모두 해결했어요! 이제 AI 마스터링·앨범 커버로 마무리해 보세요.'}
                  </div>
                )}
              </div>
            ) : (
              <>
                <div className="growth-metrics-grid">
                  <div className="growth-metric-box">
                    <span className="growth-metric-label">{isEn ? 'Composition' : '작곡·편곡'}</span>
                    <span className="growth-metric-vals">{growth.prev.structure} → {growth.cur.structure}</span>
                    <span className="growth-metric-delta" style={{ color: structD.color }}>{structD.text}</span>
                  </div>
                  <div className="growth-metric-box">
                    <span className="growth-metric-label">{isEn ? 'Mix Quality' : '사운드 완성도'}</span>
                    <span className="growth-metric-vals">{growth.prev.sound} → {growth.cur.sound}</span>
                    <span className="growth-metric-delta" style={{ color: soundD.color }}>{soundD.text}</span>
                  </div>
                  <div className="growth-metric-box">
                    <span className="growth-metric-label">{isEn ? 'Loudness' : '평균 음압'}</span>
                    <span className="growth-metric-vals">{growth.prev.loudness} → {growth.cur.loudness}dB</span>
                    <span className="growth-metric-delta" style={{ color: loudD.color }}>{loudD.text}</span>
                  </div>
                  <div className="growth-metric-box">
                    <span className="growth-metric-label">{isEn ? 'Energy' : '트랙 에너지'}</span>
                    <span className="growth-metric-vals">{growth.prev.energy}% → {growth.cur.energy}%</span>
                    <span className="growth-metric-delta" style={{ color: energyD.color }}>{energyD.text}</span>
                  </div>
                </div>

                <div className="growth-kkiri-note">
                  <div className="kkiri-holo-avatar sm" style={{ flexShrink: 0 }}>
                    <img src="/icon-192.png" alt="KKIRI" />
                  </div>
                  <div>
                    <strong style={{ color: '#c4b5fd', marginRight: '5px' }}>KKIRI:</strong>
                    {growth.kkiriComment}
                  </div>
                </div>
              </>
            )}
          </div>
        );
      })()}

      {/* 1. 컴팩트 듀얼 브레인 판정 카드 */}
      <div className="hero-verdict-card">
        <div className="verdict-header-row">
          <div className="verdict-title-col">
            <div className="verdict-title-inline">
              <div className="verdict-headline" title={result.file_name}>
                {result.file_name}
              </div>
              <span className="mini-tier-prob-chips">{detectedGenreStr}</span>
            </div>
          </div>

          <div className="verdict-score-cluster" title={isEn ? 'Hit Score' : '히트 스코어'}>
            <span className="verdict-score-eyebrow">HIT SCORE</span>
            <div className="verdict-score-value-row">
              <span className="verdict-score-num">{hitProbPercent}</span>
              <span className="verdict-score-unit">{isEn ? '/100' : '점'}</span>
            </div>
          </div>
        </div>

        {(() => {
          const leftScore = result.dual_scores?.engine_a_score ?? result.engine_a_score ?? result.dual_brain?.left_brain_ml?.score ?? hitProbPercent;
          const rightScore = result.dual_scores?.engine_b_score ?? result.engine_b_score ?? result.dual_brain?.right_brain_dl?.score ?? 72;
          const feat = result.extracted_features || {};
          const studioMeter = result.studio_metering || feat.studio_metering || null;
          const tempoVal = Math.round(feat.tempo ?? 120);
          const grooveVal = Math.round((feat.danceability ?? 0.65) * 100);
          const energyVal = Math.round((feat.energy ?? 0.65) * 100);
          const loudVal = Number(feat.loudness ?? -8.5).toFixed(1);
          const firstChorusSec = studioMeter?.structure_analysis?.first_chorus_sec;
          const intLufs = studioMeter?.loudness_standard?.integrated_lufs;
          const tpVal = studioMeter?.true_peak?.true_peak_dbtp;

          return (
            <div className="dual-brain-breakdown-grid">
              <div className="brain-score-card blue">
                <div className="brain-card-head">
                  <span style={{ color: '#38bdf8', fontWeight: 800 }}>
                    {isEn ? 'Composition & Arrangement' : '작곡·편곡'}
                  </span>
                  <strong style={{ color: '#fff', fontSize: '13.5px' }}>
                    {isEn ? `${leftScore} pts` : `${leftScore}점`}
                  </strong>
                </div>
                <div className="bar-track" style={{ height: '4px', marginBottom: '4px' }}>
                  <div className="bar-fill" style={{ width: `${leftScore}%`, background: '#38bdf8' }} />
                </div>
                <div className="brain-card-sub">
                  {firstChorusSec !== undefined && firstChorusSec !== null
                    ? (isEn
                        ? `${tempoVal} BPM · 1st Hook ${formatTime(Math.round(firstChorusSec))} · Groove ${grooveVal}%`
                        : `${tempoVal} BPM · 첫 후렴 ${formatTime(Math.round(firstChorusSec))} · 그루브 ${grooveVal}%`)
                    : (isEn
                        ? `${tempoVal} BPM · Groove ${grooveVal}% · Energy ${energyVal}%`
                        : `${tempoVal} BPM · 그루브 ${grooveVal}% · 에너지 ${energyVal}%`)}
                </div>
              </div>

              <div className="brain-score-card purple">
                <div className="brain-card-head">
                  <span style={{ color: '#c084fc', fontWeight: 800 }}>
                    {isEn ? 'Sound Quality' : '사운드 완성도'}
                  </span>
                  <strong style={{ color: '#fff', fontSize: '13.5px' }}>
                    {isEn ? `${rightScore} pts` : `${rightScore}점`}
                  </strong>
                </div>
                <div className="bar-track" style={{ height: '4px', marginBottom: '4px' }}>
                  <div className="bar-fill" style={{ width: `${rightScore}%`, background: '#a855f7' }} />
                </div>
                <div className="brain-card-sub" style={{ color: '#d8b4fe' }}>
                  {intLufs !== undefined && intLufs !== null && tpVal !== undefined && tpVal !== null
                    ? `${Number(intLufs).toFixed(1)} LUFS · True Peak ${Number(tpVal) > 0 ? '+' : ''}${Number(tpVal).toFixed(1)} dBTP`
                    : (isEn
                        ? `Loudness ${loudVal}dB · Energy ${energyVal}%`
                        : `음압 ${loudVal}dB · 트랙 에너지 ${energyVal}%`)}
                </div>
              </div>
            </div>
          );
        })()}
      </div>

      {/* 2. 스튜디오 파형 & 15초 바이럴 클립 & 4구간 타임라인 카드 */}
      {(audioUrl || result?.viral_hook || result?.timeline) && (
        <div className="waveform-player-card">
          {audioUrl ? (
            <div style={{ marginBottom: '8px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '4px' }}>
                <span style={{ fontSize: '11.5px', fontWeight: 800, color: '#1ed760' }}>STUDIO WAVEFORM PLAYER</span>
                <span style={{ fontSize: '11.5px', color: '#a1a1aa' }}>{currentTime} / {duration}</span>
              </div>
              <div ref={waveformRef} className="waveform-container" />
              <button type="button" className="analyze-btn" style={{ marginTop: '6px', marginBottom: 0, padding: '7px 10px', fontSize: '12px' }} onClick={togglePlay}>
                {isPlaying
                  ? (isEn ? '⏸ Pause' : '⏸ 일시정지 (Pause)')
                  : (isEn ? '▶ Play Waveform & Highlight' : '▶ 파형 재생 및 하이라이트 들어보기')}
              </button>
            </div>
          ) : (
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: '10px',
                flexWrap: 'wrap',
                padding: '9px 12px',
                marginBottom: '10px',
                borderRadius: '10px',
                background: 'rgba(255, 255, 255, 0.04)',
                border: '1px solid rgba(255, 255, 255, 0.09)',
              }}
            >
              <span style={{ fontSize: '11.5px', color: '#a1a1aa', lineHeight: 1.4 }}>
                {isBuiltInSample
                  ? (isEn
                      ? 'Built-in sample preview (upload your own track for live waveform playback).'
                      : '체험용 샘플 데이터입니다 (내 음원을 업로드하면 파형·구간 재생이 활성화됩니다).')
                  : (isEn
                      ? 'Saved report — link the original audio file to restore waveform & instant jump.'
                      : '저장된 분석 기록입니다. 원음 파일을 연결하면 파형 및 구간 점프 재생이 바로 켜집니다.')}
              </span>
              <button
                type="button"
                className="change-file-btn"
                style={{ whiteSpace: 'nowrap' }}
                onClick={() => (isBuiltInSample ? setViewStep('input') : reattachFileInputRef.current?.click())}
              >
                {isBuiltInSample
                  ? (isEn ? 'Upload My Track' : '내 음원 업로드')
                  : (isEn ? '📎 Link Audio to Play' : '📎 원음 연결 · 바로 재생')}
              </button>
            </div>
          )}

          {result?.viral_hook && (
            <div
              onClick={() => (audioUrl ? seekToSecond(result.viral_hook.start_sec) : (!isBuiltInSample && reattachFileInputRef.current?.click()))}
              style={{
                padding: '7px 11px', borderRadius: '10px', marginBottom: '8px',
                background: 'rgba(139, 92, 246, 0.14)', border: '1px solid rgba(139, 92, 246, 0.4)',
                display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '10px',
                cursor: audioUrl || !isBuiltInSample ? 'pointer' : 'default',
              }}
            >
              <div>
                <div style={{ fontSize: '11px', color: '#c4b5fd', fontWeight: 800 }}>
                  {audioUrl
                    ? (isEn
                        ? 'AI 15s Viral Hook (Reels · TikTok · Shorts) · Click to Jump'
                        : 'AI 추천 15초 숏폼(릴스·틱톡·쇼츠) 킬링파트 · 클릭 시 즉시 재생')
                    : isBuiltInSample
                      ? (isEn
                          ? 'AI 15s Viral Hook (Reels · TikTok · Shorts)'
                          : 'AI 추천 15초 숏폼(릴스·틱톡·쇼츠) 킬링파트')
                      : (isEn
                          ? 'AI 15s Viral Hook (Reels · TikTok · Shorts) · Link audio to play'
                          : 'AI 추천 15초 숏폼(릴스·틱톡·쇼츠) 킬링파트 · 원음 연결 시 즉시 재생')}
                </div>
                <div style={{ fontSize: '13.5px', color: '#fff', fontWeight: 800, marginTop: '2px' }}>
                  {result.viral_hook.label}{' '}
                  {result.viral_hook.viral_score && (
                    <span style={{ fontSize: '11.5px', color: '#1ed760', marginLeft: '4px' }}>
                      ({isEn ? `Viral Score ${result.viral_hook.viral_score}%` : `바이럴 타율 ${result.viral_hook.viral_score}%`})
                    </span>
                  )}
                </div>
              </div>
              {audioUrl ? (
                <span style={{ fontSize: '11.5px', color: '#1ed760', fontWeight: 800, whiteSpace: 'nowrap', flexShrink: 0 }}>
                  {isEn ? '▶ Jump' : '▶ 구간 점프'}
                </span>
              ) : !isBuiltInSample ? (
                <span style={{ fontSize: '11.5px', color: '#c4b5fd', fontWeight: 800, whiteSpace: 'nowrap', flexShrink: 0 }}>
                  {isEn ? '📎 Link Audio' : '📎 원음 연결'}
                </span>
              ) : null}
            </div>
          )}

          {result?.timeline && (
            <div>
              <div style={{ fontSize: '11.5px', color: '#a1a1aa', fontWeight: 700, marginBottom: '4px' }}>
                {audioUrl
                  ? (isEn
                      ? 'Full-Track 4-Section Energy Timeline · Click to Jump'
                      : '전곡 4구간 에너지 빌드업 타임라인 · 클릭 시 즉시 재생')
                  : (isEn
                      ? 'Full-Track 4-Section Energy Timeline'
                      : '전곡 4구간 에너지 빌드업 타임라인')}
              </div>
              <div className="timeline-4col-grid">
                {result.timeline.map((sec, idx) => (
                  <div
                    key={idx}
                    className="timeline-mini-item"
                    style={{ cursor: audioUrl ? 'pointer' : 'default' }}
                    onClick={() => audioUrl && seekToSecond(sec.start_sec)}
                  >
                    <div style={{ fontSize: '11px', fontWeight: 800, color: '#fff' }}>{sec.name.split(' ')[0]}</div>
                    <div style={{ fontSize: '9.5px', color: '#a1a1aa', margin: '2px 0 5px' }}>{sec.time_label}</div>
                    <div className="bar-track" style={{ height: '5px' }}>
                      <div
                        className="bar-fill"
                        style={{
                          width: `${sec.energy}%`,
                          background: sec.energy >= 75 ? '#1ed760' : '#8b5cf6',
                        }}
                      />
                    </div>
                    <div style={{ fontSize: '10.5px', color: '#1ed760', fontWeight: 800, marginTop: '4px' }}>
                      {sec.energy}%
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* 3. 결과 화면 2단 탭 스위처 (기본: AI 사운드 닥터 / 상세: 오디오 DNA) */}
      <div ref={reportTabsRef} className="report-2tab-bar">
        <button
          type="button"
          className={`report-tab-btn ${reportTab === 'doctor' ? 'active' : ''}`}
          onClick={() => setReportTab('doctor')}
        >
          {doctorImprovements.length > 0
            ? (isEn
                ? `🩺 AI Sound Doctor (${doctorImprovements.length})`
                : `🩺 AI 사운드 닥터 (${doctorImprovements.length})`)
            : (isEn ? '🩺 AI Sound Doctor' : '🩺 AI 사운드 닥터')}
        </button>
        <button
          type="button"
          className={`report-tab-btn ${reportTab === 'dna' ? 'active' : ''}`}
          onClick={() => setReportTab('dna')}
        >
          {isEn ? '📊 Audio DNA' : '📊 오디오 DNA'}
        </button>
      </div>

      {/* 탭 1 (기본): KKIRI AI 사운드 닥터(상세 진단 + 1차 처방) → Deep Coach(초 단위 + DAW 풀 처방전) */}
      {reportTab === 'doctor' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            <div className="doctor-lite-card">
              <div className="doctor-lite-header">
                <div className="doctor-lite-identity">
                  <div className="kkiri-holo-avatar">
                    <img src="/icon-192.png" alt="KKIRI" />
                    <span className="kkiri-live-dot" />
                  </div>
                  <div className="doctor-lite-title-wrap">
                    {result?.is_instrumental && (
                      <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                        <span
                          className="doctor-free-pill"
                          style={{
                            color: '#c4b5fd',
                            background: 'rgba(139, 92, 246, 0.16)',
                            border: '1px solid rgba(139, 92, 246, 0.4)',
                          }}
                        >
                          {isEn ? 'INSTRUMENTAL · NO VOCALS' : '인스트루멘탈 감지'}
                        </span>
                      </div>
                    )}
                    <h4 className="doctor-lite-title">
                      {isEn ? 'KKIRI AI Sound Doctor - Key Improvements' : 'KKIRI AI 사운드 닥터 - 핵심 개선 포인트'}
                    </h4>
                  </div>
                </div>
                <span className="doctor-lite-count">
                  {doctorImprovements.length > 0
                    ? (isEn ? `${doctorImprovements.length} fixes` : `${doctorImprovements.length}건 개선 필요`)
                    : (isEn ? 'Release Ready' : '밸런스 양호')}
                </span>
              </div>

              {doctorImprovements.length > 0 ? (
                <div className="doctor-1line-list">
                  {doctorImprovements.map((item) => {
                    const isExpanded = expandedDoctorId === item.id;
                    return (
                      <div key={item.id} className={`doctor-detail-card${isExpanded ? ' is-open' : ''}`}>
                        <button
                          type="button"
                          className="doctor-accordion-btn"
                          onClick={() => setExpandedDoctorId((prev) => (prev === item.id ? null : item.id))}
                          aria-expanded={isExpanded}
                        >
                          <div className="doctor-summary-left">
                            <span
                              className="doctor-status-badge"
                              style={{
                                color: item.badgeCol,
                                background: `${item.badgeCol}18`,
                                border: `1px solid ${item.badgeCol}44`,
                              }}
                            >
                              {item.badge}
                            </span>
                            <span className="doctor-summary-title">{item.line}</span>
                          </div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexShrink: 0 }}>
                            {item.gain && (
                              <span className="doctor-gain-pill">{item.gain}</span>
                            )}
                            <span className="doctor-accordion-chevron" aria-hidden="true">
                              {isExpanded ? '▴' : '▾'}
                            </span>
                          </div>
                        </button>
                        {isExpanded && (
                          <div className="doctor-detail-body">
                            {item.delta && (
                              <div className="doctor-detail-meta">
                                {isEn ? `Measured: ${item.delta}` : `실측 근거 · ${item.delta}`}
                              </div>
                            )}
                            {item.summary && (
                              <div className="doctor-detail-summary">{item.summary}</div>
                            )}
                            {item.action && (
                              <div className="doctor-detail-action">
                                <strong>{isEn ? 'Quick Fix: ' : '1차 처방: '}</strong>
                                <span>{item.action}</span>
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className="doctor-detail-card ok">
                  <div className="doctor-detail-head">
                    <div className="doctor-summary-left">
                      <span
                        className="doctor-status-badge"
                        style={{
                          color: '#1ed760',
                          background: 'rgba(30, 215, 96, 0.14)',
                          border: '1px solid rgba(30, 215, 96, 0.4)',
                        }}
                      >
                        OK
                      </span>
                      <span className="doctor-summary-title">
                        {result?.is_instrumental
                          ? (isEn
                              ? 'Instrumental (no vocals detected) — backing mix balance and topline headroom look clean.'
                              : '보컬 미검출(인스트루멘탈) — 반주 밸런스와 탑라인 포켓 여유도가 양호합니다.')
                          : (isEn
                              ? 'No urgent sonic defects detected — commercially balanced master.'
                              : '뚜렷한 음향 결함 없이 상업 발매 가능한 밸런스를 갖췄습니다.')}
                      </span>
                    </div>
                  </div>
                  {doctorGoodSummary?.delta && (
                    <div className="doctor-detail-meta">
                      {isEn ? `Measured: ${doctorGoodSummary.delta}` : `실측 근거 · ${doctorGoodSummary.delta}`}
                    </div>
                  )}
                  {doctorGoodSummary?.summary && (
                    <div className="doctor-detail-summary">{doctorGoodSummary.summary}</div>
                  )}
                  {doctorGoodSummary?.action && (
                    <div className="doctor-detail-action">
                      <strong>{isEn ? 'Pro Polish: ' : '마무리 팁: '}</strong>
                      <span>{doctorGoodSummary.action}</span>
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* STEP 2. 다음 단계 선택지: 직접 DAW 믹싱(Deep Coach) vs 자동 해결(AI 마스터링) */}
            <div ref={deepCoachSectionRef} className="deep-coach-wrap">
              {!coaching && deepCoachLoading ? (() => {
                const coachPct = Math.min(94, Math.round(14 + 80 * (1 - Math.exp(-deepCoachElapsedSec / 11))));
                const coachTimeLabel = `${Math.floor(deepCoachElapsedSec / 60)}:${String(deepCoachElapsedSec % 60).padStart(2, '0')}`;
                const coachSteps = isEn
                  ? [
                      { pill: '1. Audition', status: 'Listening closely to your highlight balance...' },
                      { pill: '2. Diagnose', status: 'Pinpointing muddy spots and exact 0:00 moments...' },
                      { pill: '3. Prescribe', status: 'Writing easy step-by-step fixes for your DAW...' },
                    ]
                  : [
                      { pill: '1. 하이라이트 청음', status: '하이라이트 구간을 직접 들으며 밸런스를 살피고 있어요...' },
                      { pill: '2. 문제 구간 진단', status: '보컬·저음 뭉침과 귀에 걸리는 타임코드를 찾고 있어요...' },
                      { pill: '3. 쉬운 처방 작성', status: '내 DAW에 맞춰 쉽게 따라 할 처방전을 정리하고 있어요...' },
                    ];
                const activeCoachStep = coachSteps[Math.min(deepCoachLoadStep, coachSteps.length - 1)];
                return (
                  <div className="deep-coach-loading-card" role="status" aria-live="polite">
                    <div className="deep-coach-loading-head">
                      <div className="kkiri-loading-stage sm" style={{ flexShrink: 0 }}>
                        <img src="/kkiri-loading.webp" alt="KKIRI" />
                      </div>
                      <div style={{ minWidth: 0, flex: 1 }}>
                        <div className="deep-coach-loading-title-row">
                          <div className="deep-coach-loading-title">
                            {isEn ? 'KKIRI is auditioning your track' : 'KKIRI가 곡을 직접 들으며 분석 중이에요'}
                          </div>
                          <span className="deep-coach-loading-meta">
                            {isEn ? `${coachPct}% · ${coachTimeLabel}` : `${coachPct}% · 경과 ${coachTimeLabel}`}
                          </span>
                        </div>
                        <div className="deep-coach-loading-status">
                          <span className="deep-coach-live-spinner" aria-hidden="true" />
                          <span>{activeCoachStep.status}</span>
                        </div>
                      </div>
                    </div>

                    <div className="loading-step-bar deep-coach-loading-bar">
                      <div
                        className="loading-step-fill"
                        style={{ width: `${coachPct}%`, transition: 'width 0.7s ease' }}
                      />
                    </div>

                    <div className="deep-coach-loading-steps">
                      {coachSteps.map((step, idx) => {
                        const isDone = idx < deepCoachLoadStep;
                        const isActive = idx === deepCoachLoadStep;
                        return (
                          <div
                            key={step.pill}
                            className={`deep-coach-loading-pill${isActive ? ' active' : isDone ? ' done' : ''}`}
                          >
                            {isDone ? `✓ ${step.pill}` : isActive ? `● ${step.pill}` : step.pill}
                          </div>
                        );
                      })}
                    </div>

                    <div className="deep-coach-loading-note">
                      {deepCoachElapsedSec >= 18
                        ? (isEn
                            ? `Still listening carefully — not frozen, hang tight a few more seconds! · ${effectiveDeepCoachCost === 0 ? 'Free pass applied' : `${effectiveDeepCoachCost} Shells only deducted on completion`}`
                            : `정밀 청음 중이에요 · 멈춘 것이 아니니 잠시만 기다려 주세요! · ${effectiveDeepCoachCost === 0 ? '일일 무료 패스 적용' : `완료될 때만 조개 ${effectiveDeepCoachCost}개가 차감됩니다`}`)
                        : (isEn
                            ? `Usually takes 10–25s · ${effectiveDeepCoachCost === 0 ? 'Free pass applied' : `${effectiveDeepCoachCost} Shells only deducted on completion`}`
                            : `보통 10~25초 정도 걸려요 · ${effectiveDeepCoachCost === 0 ? '일일 무료 패스 적용' : `완료될 때만 조개 ${effectiveDeepCoachCost}개가 차감됩니다`}`)}
                    </div>
                  </div>
                );
              })() : !coaching ? (
                <div className="doctor-next-section">
                  <div className="doctor-next-label">
                    {isEn ? 'NEXT STEP · HOW WOULD YOU LIKE TO FIX IT?' : '다음 단계 · 어떻게 개선할까요?'}
                  </div>

                  <div className={`doctor-next-grid ${onOpenMasterWithTrack ? 'two-col' : ''}`}>
                    {/* 선택지 1: 직접 믹싱 (Deep Coach) */}
                    <div className="doctor-next-card coach">
                      <div className="doctor-next-eyebrow coach">
                        {isEn ? 'MANUAL MIX · DAW KNOBS' : '직접 믹싱 · DAW 처방'}
                      </div>
                      <h4 className="doctor-next-title">
                        {isEn ? 'Timestamp & Knob Prescriptions' : '초 단위 정밀 처방전'}
                      </h4>
                      <p className="doctor-next-desc">
                        {isEn
                          ? 'See exact 0:00 problem moments and EQ, Comp & Limiter settings to dial yourself.'
                          : '문제 타임코드와 EQ·컴프·리미터 실전 수치를 바로 확인합니다.'}
                      </p>

                      {deepCoachError && (
                        <div className="deep-coach-error-box" style={{ marginBottom: '8px' }}>{deepCoachError}</div>
                      )}

                      <div className="doctor-next-footer">
                        {isBuiltInSample ? (
                          <button
                            type="button"
                            className="deep-coach-cta-btn"
                            onClick={() => setViewStep('input')}
                          >
                            {isEn ? 'Upload My Track for Prescriptions' : '내 음원 올리고 처방 열기'}
                          </button>
                        ) : (
                          <>
                            <button
                              type="button"
                              className="deep-coach-cta-btn"
                              onClick={handleRequestDeepCoach}
                              disabled={deepCoachLoading}
                            >
                              {!user ? (
                                <>
                                  <span>{isEn ? 'Sign In & Open Deep Coach' : '로그인하고 Deep Coach 열기'}</span>
                                  <span className="btn-shell-badge">{isEn ? '1 Free/Day' : '매일 1회 무료'}</span>
                                </>
                              ) : isHubAdmin ? (
                                <>
                                  <span>{isEn ? 'Open Deep Coach' : 'Deep Coach 열기'}</span>
                                  <span className="btn-shell-badge">ADMIN ∞</span>
                                </>
                              ) : !isHubAdmin && deepCoachDailyRemaining <= 0 ? (
                                <>
                                  <span>{isEn ? 'Daily Limit Used (3/3)' : '오늘 한도 완료 (3/3회)'}</span>
                                  <span className="btn-shell-badge muted">0 / 3</span>
                                </>
                              ) : effectiveDeepCoachCost === 0 ? (
                                <>
                                  <span>{isEn ? 'Open Deep Coach (Free)' : 'Deep Coach 무료 열기'}</span>
                                  <span className="btn-shell-badge">{isEn ? 'Daily 1x Free' : '오늘 무료 1회'}</span>
                                </>
                              ) : (
                                <>
                                  <span>{isEn ? 'Open Deep Coach' : 'Deep Coach 열기'}</span>
                                  <span className="btn-shell-badge">🐚 {effectiveDeepCoachCost}</span>
                                </>
                              )}
                            </button>
                            {!(file instanceof File) && user && (
                              <div className="deep-coach-relink-hint" style={{ marginTop: '6px' }}>
                                {isEn
                                  ? 'Saved report — tap above to re-select your audio file.'
                                  : '저장된 기록입니다. 클릭 후 원음 파일을 선택하면 바로 시작됩니다.'}
                              </div>
                            )}
                          </>
                        )}
                      </div>
                    </div>

                    {/* 선택지 2: 자동 해결 (AI 마스터링) */}
                    {onOpenMasterWithTrack && (
                      <div className="doctor-next-card master">
                        <div className="doctor-next-eyebrow master">
                          {isEn ? 'AUTO MASTER · FREE 30s A/B' : '자동 해결 · 30초 무료'}
                        </div>
                        <h4 className="doctor-next-title">
                          {isEn ? 'KKIRI AI Mastering' : 'KKIRI AI 마스터링'}
                        </h4>
                        <p className="doctor-next-desc">
                          {isEn
                            ? 'Skip the manual knobs—audition a pro 30s Before / After master right away.'
                            : '직접 만지기 번거롭다면 지금 곡을 바로 마스터링해 비교합니다.'}
                        </p>
                        <div className="doctor-next-footer">
                          <button
                            type="button"
                            className="doctor-next-master-btn"
                            onClick={() =>
                              onOpenMasterWithTrack(
                                file instanceof File
                                  ? {
                                      file,
                                      highlightOffset: result?.highlight_offset ?? null,
                                      fileName: result?.file_name || file.name,
                                      masterPreviewId: result?.master_preview_id || '',
                                    }
                                  : null
                              )
                            }
                          >
                            {isEn ? 'AI Mastering A/B →' : '마스터링 비교 →'}
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              ) : (
                  <div className="deep-coach-report-card">
                    <div className="deep-coach-report-top">
                      <span className="deep-coach-badge verified">
                        {isEn
                          ? 'DEEP COACH · EAR AUDITION VERIFIED'
                          : 'DEEP COACH · 실전 청음 완료'}
                      </span>
                      <span className="deep-coach-meta-pill">
                        {activeDeepCoach?.daw_id && activeDeepCoach.daw_id !== 'universal'
                          ? activeDeepCoach.daw_id.toUpperCase()
                          : (isEn ? 'EASY GUIDE' : '쉬운 가이드')}
                      </span>
                    </div>

                    <div className="deep-coach-headline">{coaching.headline}</div>

                    {/* 3분할 서브 탭: 실전 처방 | 구간 노트 | 3축 정밀 청음 */}
                    <div className="deep-coach-subtabs" role="tablist">
                      <button
                        type="button"
                        role="tab"
                        aria-selected={coachSubTab === 'rx'}
                        className={`deep-coach-subtab-btn ${coachSubTab === 'rx' ? 'active' : ''}`}
                        onClick={() => setCoachSubTab('rx')}
                      >
                        {isEn ? 'DAW Fixes' : '실전 처방'}
                        {Array.isArray(coaching.daw_prescriptions) && coaching.daw_prescriptions.length > 0 && (
                          <span> ({coaching.daw_prescriptions.length})</span>
                        )}
                      </button>
                      <button
                        type="button"
                        role="tab"
                        aria-selected={coachSubTab === 'notes'}
                        className={`deep-coach-subtab-btn ${coachSubTab === 'notes' ? 'active' : ''}`}
                        onClick={() => setCoachSubTab('notes')}
                      >
                        {isEn ? 'Timestamps' : '구간 노트'}
                        {Array.isArray(coaching.timecode_notes) && coaching.timecode_notes.length > 0 && (
                          <span> ({coaching.timecode_notes.length})</span>
                        )}
                      </button>
                      <button
                        type="button"
                        role="tab"
                        aria-selected={coachSubTab === 'audit'}
                        className={`deep-coach-subtab-btn ${coachSubTab === 'audit' ? 'active' : ''}`}
                        onClick={() => setCoachSubTab('audit')}
                      >
                        {isEn ? '3-Axis Audit' : '3축 정밀 청음'}
                      </button>
                    </div>

                    {coachSubTab === 'audit' && coaching.ear_audit && (
                      <div className="deep-coach-audit-grid">
                        <div className="deep-coach-audit-item">
                          <div className="deep-coach-audit-label">
                            {result?.is_instrumental
                              ? (isEn ? 'Lead Sound & Vocal Pocket' : '리드 사운드 · 보컬 포켓 여유도')
                              : (isEn ? 'Vocal Tone & Diction' : '보컬 톤 · 가사 전달력')}
                          </div>
                          <div className="deep-coach-audit-text">{coaching.ear_audit.vocal_tone_and_diction}</div>
                        </div>
                        <div className="deep-coach-audit-item">
                          <div className="deep-coach-audit-label">
                            {isEn ? 'Arrangement & Groove' : '편곡 · 리듬 그루브'}
                          </div>
                          <div className="deep-coach-audit-text">{coaching.ear_audit.arrangement_and_groove}</div>
                        </div>
                        <div className="deep-coach-audit-item">
                          <div className="deep-coach-audit-label">
                            {isEn ? 'Hook Memorability' : '후렴 각인력 · 훅'}
                          </div>
                          <div className="deep-coach-audit-text">{coaching.ear_audit.hook_memorability}</div>
                        </div>
                      </div>
                    )}

                    {coachSubTab === 'notes' && Array.isArray(coaching.timecode_notes) && coaching.timecode_notes.length > 0 && (
                      <div className="deep-coach-section">
                        <div className="deep-coach-sec-title">
                          {isEn ? 'Timecode Ear Notes (Tap to Jump)' : '초 단위 청음 구간 노트 (터치 시 파형 이동)'}
                        </div>
                        <div className="deep-coach-timecode-list">
                          {coaching.timecode_notes.map((note, nIdx) => (
                            <div key={nIdx} className="deep-coach-timecode-row">
                              <button
                                type="button"
                                className="deep-coach-jump-btn"
                                onClick={() => audioUrl && seekToSecond(note.song_sec)}
                                disabled={!audioUrl}
                                title={audioUrl ? (isEn ? 'Jump to timestamp' : '해당 구간으로 이동') : ''}
                              >
                                ▶ {note.time_label}
                              </button>
                              <div style={{ flex: 1, minWidth: 0 }}>
                                <span className={`deep-coach-tag ${String(note.tag || '').toLowerCase()}`}>
                                  {deepCoachTagLabels[note.tag] || note.tag}
                                </span>
                                <div className="deep-coach-note-text">{note.comment}</div>
                                {note.action_fix && (
                                  <div className="deep-coach-note-fix">
                                    <strong>{isEn ? 'Prescription: ' : '즉시 처방: '}</strong>
                                    <span>{note.action_fix}</span>
                                  </div>
                                )}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {coachSubTab === 'rx' && Array.isArray(coaching.daw_prescriptions) && coaching.daw_prescriptions.length > 0 && (
                      <div className="deep-coach-section">
                        <div className="deep-coach-sec-title">
                          {isEn ? '3-Step Easy Mix Fixes (Pick Your DAW)' : '쉽게 따라 하는 3단계 사운드 처방 (내 DAW 선택)'}
                        </div>
                        <div className="deep-coach-daw-bar" role="tablist" aria-label="DAW Selector">
                          {COACH_DAW_OPTIONS.map((opt) => (
                            <button
                              key={opt.id}
                              type="button"
                              className={`deep-coach-daw-pill ${selectedCoachDaw === opt.id ? 'active' : ''}`}
                              onClick={() => handleSelectCoachDaw(opt.id)}
                            >
                              {isEn ? opt.en : opt.ko}
                            </button>
                          ))}
                        </div>
                        <div className="deep-coach-rx-list">
                          {coaching.daw_prescriptions.map((rx, rIdx) => (
                            <div key={rIdx} className="deep-coach-rx-card">
                              <div className="deep-coach-rx-head">
                                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                                  <span className="deep-coach-rx-prio">
                                    {isEn ? `STEP ${rIdx + 1}` : `${rIdx + 1}순위`}
                                  </span>
                                  <span className="deep-coach-rx-target">{rx.target_element}</span>
                                </div>
                                <span className="deep-coach-rx-fact">{rx.measured_fact}</span>
                              </div>
                              {rx.why_and_effect && (
                                <div className="deep-coach-rx-why">{rx.why_and_effect}</div>
                              )}
                              <div className="deep-coach-rx-knob">
                                {resolveCoachDawKnob(rx, selectedCoachDaw, isEn)}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {coachSubTab === 'rx' && coaching.release_action && (
                      <div className="deep-coach-release-box">
                        <div>
                          <strong style={{ color: '#1ed760' }}>
                            {isEn ? 'Mastering Target:' : '마스터링 타겟:'}{' '}
                          </strong>
                          <span>{coaching.release_action.mastering_target}</span>
                        </div>
                        <div>
                          <strong style={{ color: '#38bdf8' }}>
                            {isEn ? '15s Short-Form Cut:' : '15초 숏폼 공략:'}{' '}
                          </strong>
                          <span>{coaching.release_action.shortform_cut_strategy}</span>
                        </div>
                      </div>
                    )}

                    {onOpenMasterWithTrack && (
                      <div className="doctor-report-master-bar">
                        <span>
                          {isEn ? 'Want KKIRI to apply mastering automatically?' : '직접 수정 대신 바로 마스터링해 볼까요?'}
                        </span>
                        <button
                          type="button"
                          onClick={() =>
                            onOpenMasterWithTrack(
                              file instanceof File
                                ? {
                                    file,
                                    highlightOffset: result?.highlight_offset ?? null,
                                    fileName: result?.file_name || file.name,
                                    masterPreviewId: result?.master_preview_id || '',
                                  }
                                : null
                            )
                          }
                        >
                          {isEn ? 'AI Mastering A/B →' : '마스터링 비교 →'}
                        </button>
                      </div>
                    )}
                  </div>
                )}

                <ShellConfirmModal
                  isOpen={deepCoachConfirmOpen}
                  onClose={() => setDeepCoachConfirmOpen(false)}
                  onConfirm={executeDeepCoach}
                  cost={effectiveDeepCoachCost}
                  currentBalance={shellTokens}
                  isAdmin={isHubAdmin}
                  lang={lang}
                  onOpenShop={onOpenShop}
                  title={isEn ? 'Unlock Deep Coach DAW Prescriptions?' : 'Deep Coach 초 단위 · DAW 정밀 처방을 열까요?'}
                  message={
                    isEn
                      ? `Combines studio audio measurements with highlight ear auditioning to generate timestamped mix notes and DAW knob settings.\n(${effectiveDeepCoachCost === 0 ? 'Uses your daily free Deep Coach pass (no Shells spent).' : `Only deducted after completion · 🐚 ${effectiveDeepCoachCost} Shells`})`
                      : `실측 스튜디오 수치와 하이라이트 정밀 청음을 결합해 초 단위 타임코드 노트와 DAW 실전 노브 세팅표를 생성합니다.\n(${effectiveDeepCoachCost === 0 ? '오늘의 무료 일일 패스가 적용되어 조개가 차감되지 않습니다.' : `리포트 생성이 정상 완료된 후에만 조개 ${effectiveDeepCoachCost}개가 차감됩니다.`})`
                  }
                  confirmLabel={
                    isHubAdmin
                      ? (isEn ? 'Unlock (ADMIN ∞)' : '정밀 처방 열기 (ADMIN)')
                      : effectiveDeepCoachCost === 0
                        ? (isEn ? 'Unlock with Daily Free Pass' : '오늘 무료 패스로 열기')
                        : (isEn ? `Unlock Prescriptions (🐚 ${effectiveDeepCoachCost})` : `정밀 처방 열기 (🐚 ${effectiveDeepCoachCost}개)`)
                  }
                />
              </div>
            </div>
      )}

      {/* 탭 1 (메인): 오디오 DNA 6축 바 & 스튜디오 마스터링 미터 + 사운드 진단 유도 CTA */}
      {reportTab === 'dna' && (() => {
        const meter = result?.studio_metering || result?.extracted_features?.studio_metering || null;
        const ls = meter?.loudness_standard;
        const tp = meter?.true_peak;
        const sp = meter?.stereo_phase;
        const mx = meter?.mix_separation_proxy;

        const tpStatusText = {
          ISP_CLIPPING_RISK: isEn ? 'ISP Clipping Risk' : '클리핑 위험 (ISP 초과)',
          LOUD_MASTER_BORDERLINE: isEn ? 'Loud Master Ceiling' : '고음압 마스터 경계',
          OPTIMAL_STREAMING_CEILING: isEn ? 'Optimal Ceiling' : '스트리밍 적정 헤드룸',
          EXCESS_HEADROOM: isEn ? 'Extra Headroom' : '음압 보강 여력 있음',
        };
        const monoStatusText = {
          CRITICAL_PHASE_CANCEL: isEn ? 'Phase Cancel Risk' : '위상 역전 주의',
          LOW_END_SIDE_LEAK: isEn ? 'Low-End Side Leak' : '저역 사이드 누수',
          NARROW_CENTER_HEAVY: isEn ? 'Center-Focused' : '모노 중심 이미지',
          CLEAN_STEREO_IMAGE: isEn ? 'Clean Mono Compat' : '모노 호환 양호',
          MONO_SOURCE: isEn ? 'Mono Source' : '모노 음원',
        };
        const pocketStatusText = {
          VOCAL_MASKED_BY_SIDES: isEn ? 'Masked by Sides' : '사이드 반주에 묻힘',
          LOW_MID_MUD_MASKING: isEn ? 'Low-Mid Mud Masking' : '중저역 마스킹 주의',
          FORWARD_CLEAR_POCKET: isEn ? 'Clear Vocal Pocket' : '보컬 포켓 선명',
        };

        const tpColor = tp?.clipping_status === 'ISP_CLIPPING_RISK' ? '#fb7185' : tp?.clipping_status === 'LOUD_MASTER_BORDERLINE' ? '#fbbf24' : '#1ed760';
        const monoColor = sp?.mono_status === 'CRITICAL_PHASE_CANCEL' ? '#fb7185' : sp?.mono_status === 'LOW_END_SIDE_LEAK' ? '#fbbf24' : '#1ed760';
        const pocketColor = mx?.vocal_pocket_status === 'FORWARD_CLEAR_POCKET' ? '#1ed760' : '#fbbf24';
        const lufsColor = (ls?.integrated_lufs ?? -14) > -8.0 ? '#fbbf24' : '#1ed760';

        return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          {meter && ls && tp && sp && mx && (
            <div className="studio-meter-board">
              <div className="studio-meter-board-title">
                {isEn ? 'STUDIO MASTERING METER' : 'STUDIO MASTERING METER · 스튜디오 표준 계측'}
              </div>
              <div className="studio-meter-grid">
                <div className="studio-meter-card">
                  <div className="studio-meter-label">
                    <span className="studio-meter-dot" style={{ background: lufsColor }} />
                    {isEn ? 'INTEGRATED LUFS' : '통합 음압 (LUFS)'}
                  </div>
                  <div className="studio-meter-val" style={{ color: lufsColor }}>
                    {ls.integrated_lufs} LUFS
                  </div>
                  <div className="studio-meter-sub">
                    LRA {ls.lra_lu} LU · {isEn ? 'Stream' : '스트리밍'} {ls.streaming_delta_db > 0 ? `+${ls.streaming_delta_db}` : ls.streaming_delta_db} dB
                  </div>
                </div>

                <div className="studio-meter-card">
                  <div className="studio-meter-label">
                    <span className="studio-meter-dot" style={{ background: tpColor }} />
                    {isEn ? 'TRUE PEAK' : '트루 피크'}
                  </div>
                  <div className="studio-meter-val" style={{ color: tpColor }}>
                    {tp.true_peak_dbtp > 0 ? `+${tp.true_peak_dbtp}` : tp.true_peak_dbtp} dBTP
                  </div>
                  <div className="studio-meter-sub">
                    {tpStatusText[tp.clipping_status] || tp.clipping_status}
                  </div>
                </div>

                <div className="studio-meter-card">
                  <div className="studio-meter-label">
                    <span className="studio-meter-dot" style={{ background: monoColor }} />
                    {isEn ? 'STEREO PHASE & SUB' : '스테레오 위상 & 저역'}
                  </div>
                  <div className="studio-meter-val" style={{ color: monoColor }}>
                    {sp.phase_correlation >= 0 ? `+${sp.phase_correlation}` : sp.phase_correlation}
                  </div>
                  <div className="studio-meter-sub">
                    120Hz Side {sp.low_120hz_side_pct}% · {monoStatusText[sp.mono_status] || sp.mono_status}
                  </div>
                </div>

                <div className="studio-meter-card">
                  <div className="studio-meter-label">
                    <span className="studio-meter-dot" style={{ background: pocketColor }} />
                    {result?.is_instrumental
                      ? (isEn ? 'CENTER POCKET FOCUS' : '센터 멜로디 포켓')
                      : (isEn ? 'VOCAL POCKET FOCUS' : '보컬 포켓 선명도')}
                  </div>
                  <div className="studio-meter-val" style={{ color: pocketColor }}>
                    {mx.center_vocal_focus_db !== null && mx.center_vocal_focus_db !== undefined
                      ? `${mx.center_vocal_focus_db >= 0 ? '+' : ''}${mx.center_vocal_focus_db} dB`
                      : (isEn ? 'Mono' : '모노 음원')}
                  </div>
                  <div className="studio-meter-sub">
                    vs Mud {mx.vocal_to_mud_db >= 0 ? `+${mx.vocal_to_mud_db}` : mx.vocal_to_mud_db} dB · {pocketStatusText[mx.vocal_pocket_status] || mx.vocal_pocket_status}
                  </div>
                </div>
              </div>
            </div>
          )}

          <div className="dna-profile-box">
            <div className="dna-profile-header">
              <div style={{ fontSize: '13px', fontWeight: 850, color: '#fff' }}>
                {isEn ? '🧬 AUDIO DNA 6-AXIS PROFILE' : '🧬 AUDIO DNA 6대 핵심 프로필'}
              </div>
              <div className="dna-meta-chips">
                <span className="dna-meta-chip">{result.extracted_features.tempo} BPM</span>
                <span className="dna-meta-chip">
                  {result.extracted_features.key_name || getKeyName(result.extracted_features.key, result.extracted_features.mode)}
                </span>
              </div>
            </div>
            <AudioDNAProfileBars features={result.extracted_features} lang={lang} />
          </div>

          <div className="dna-doctor-invite-card">
            <div className="dna-doctor-invite-left">
              <div className="kkiri-holo-avatar">
                <img src="/icon-192.png" alt="KKIRI" />
                <span className="kkiri-live-dot" />
              </div>
              <div style={{ minWidth: 0 }}>
                <div className="dna-doctor-invite-title">
                  {doctorImprovements.length > 0
                    ? (isEn
                        ? `${doctorImprovements.length} Mix Improvements Found in Sound Doctor`
                        : `개선 포인트 ${doctorImprovements.length}건 · 사운드 닥터에서 처방 확인`)
                    : (isEn
                        ? 'Core Balance Solid — View Full Doctor Notes'
                        : '기초 밸런스 양호 · 사운드 닥터 리포트 확인')}
                </div>
                <div className="dna-doctor-invite-sub">
                  {isEn
                    ? 'Switch back to AI Sound Doctor for measured causes, quick fixes, and Deep Coach DAW settings.'
                    : 'AI 사운드 닥터 탭에서 실측 근거, 1차 처방 및 Deep Coach DAW 세팅값을 확인하세요.'}
                </div>
              </div>
            </div>
            <button
              type="button"
              className="dna-doctor-invite-btn"
              onClick={openDoctorFromDna}
            >
              {isEn ? 'Open Sound Doctor →' : '🩺 사운드 닥터 보기 →'}
            </button>
          </div>
        </div>
        );
      })()}

    </div>
  );
}