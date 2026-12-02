import { useState, useRef, useEffect } from 'react';
import { supabase } from '../supabaseClient';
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
  localizeVocalMatchEn,
} from '../utils/localizeCoachingEn';

export const API_BASE_URL =
  import.meta.env.VITE_API_URL || 'https://kkiri722-kkiri722-hit-backend.hf.space';

const COACH_DAW_OPTIONS = [
  { id: 'universal', ko: '범용 DSP', en: 'Universal', hint: 'Parametric EQ / Compressor / Limiter' },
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

const GENRE_GOLDEN_SPECS = {
  auto: { bpm: 'AI 자동 매칭', loudness: '-6.5 dB 내외', groove: '70% 이상', point: '우뇌 CLAP과 좌뇌 물리 피처가 곡에 맞는 최적 장르 기준점을 자동 선택합니다' },
  'k-pop': { bpm: '122 ~ 134 BPM', loudness: '-6.5 dB', groove: '74% 이상', point: '초반 34초 내 1st Hook 진입 & 고밀도 음압' },
  pop: { bpm: '108 ~ 124 BPM', loudness: '-7.2 dB', groove: '72% 이상', point: '이지리스닝 리듬 바운스와 선명한 보컬 밸런스' },
  'hip-hop': { bpm: '88 ~ 108 BPM', loudness: '-7.0 dB', groove: '80% 이상', point: '808 서브베이스 타격감과 랩 딜리버리 선명도' },
  'r-n-b': { bpm: '82 ~ 105 BPM', loudness: '-8.4 dB', groove: '68% 이상', point: '레이백(Lay-back) 그루브와 세련된 공간감' },
  indie: { bpm: '96 ~ 120 BPM', loudness: '-9.2 dB', groove: '62% 이상', point: '자연스러운 다이내믹 레인지와 어쿠스틱 배음' },
  edm: { bpm: '124 ~ 132 BPM', loudness: '-5.8 dB', groove: '82% 이상', point: '강력한 드롭(Drop) 에너지와 사이드체인 펌핑' },
  rock: { bpm: '115 ~ 142 BPM', loudness: '-6.5 dB', groove: '54% 이상', point: '후렴구 밴드 사운드 폭발력과 보컬 벨팅' },
  acoustic: { bpm: '78 ~ 110 BPM', loudness: '-11.5 dB', groove: '52% 이상', point: '따뜻한 중저음 브레스와 악기 정위감' },
  jazz: { bpm: '90 ~ 115 BPM', loudness: '-13.0 dB', groove: '56% 이상', point: '스윙 그루브와 자연스러운 어쿠스틱 공간감' },
};

const GENRE_GOLDEN_SPECS_EN = {
  auto: { bpm: 'AI Matched', loudness: 'Around -6.5 dB', groove: '70%+' },
  'k-pop': { bpm: '122 ~ 134 BPM', loudness: '-6.5 dB', groove: '74%+' },
  pop: { bpm: '108 ~ 124 BPM', loudness: '-7.2 dB', groove: '72%+' },
  'hip-hop': { bpm: '88 ~ 108 BPM', loudness: '-7.0 dB', groove: '80%+' },
  'r-n-b': { bpm: '82 ~ 105 BPM', loudness: '-8.4 dB', groove: '68%+' },
  indie: { bpm: '96 ~ 120 BPM', loudness: '-9.2 dB', groove: '62%+' },
  edm: { bpm: '124 ~ 132 BPM', loudness: '-5.8 dB', groove: '82%+' },
  rock: { bpm: '115 ~ 142 BPM', loudness: '-6.5 dB', groove: '54%+' },
  acoustic: { bpm: '78 ~ 110 BPM', loudness: '-11.5 dB', groove: '52%+' },
  jazz: { bpm: '90 ~ 115 BPM', loudness: '-13.0 dB', groove: '56%+' },
};

export const getKeyName = (keyCode, mode) => {
  const keys = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
  const root = keys[keyCode] || 'C';
  const modeStr = mode === 1 ? 'Major' : 'Minor';
  return `${root} ${modeStr}`;
};

const STEPPER_STEPS = [
  '🌊 곡의 45초 하이라이트 & 15초 바이럴 구간 정밀 추출 중...',
  '🧠 7만 곡 이상을 학습한 AI가 흥행 공식 분석 중...',
  '🎧 청각 딥러닝 AI가 보컬·사운드 질감 모니터링 중...',
  '📈 최신 음악 인기 차트 트렌드 & 가장 근접한 히트곡 1:1 대조 중...',
];

const STEPPER_STEPS_EN = [
  'Extracting 45s highlight & 15s viral hook...',
  'Analyzing commercial hit formula across 73,975 chart tracks...',
  '48kHz Deep Learning monitoring vocal clarity & mix texture...',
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
  onOpenAuth = null,
  onSyncShellTokens = null,
  onOpenShop = null,
  onSaveHistory = null,
  onUpdateHistory = null,
  onOpenMyPageTracks = null,
  onOpenMasterWithTrack = null,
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
  const [explicit, setExplicit] = useState(0);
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
  const [deepCoachError, setDeepCoachError] = useState('');

  useEffect(() => {
    if (!deepCoachLoading) return undefined;
    const timer = setInterval(() => {
      setDeepCoachLoadStep((prev) => (prev + 1) % 3);
    }, 2600);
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
  const reportTabsRef = useRef(null);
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
        height: 52,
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

  const handleFileChange = (selectedFile) => {
    if (!selectedFile) return;
    if (selectedFile.size > 25 * 1024 * 1024) {
      alert(
        isEn
          ? '⚠️ File size exceeds 25MB. Please convert to MP3 or compress below 25MB before uploading.'
          : '⚠️ 파일 용량이 25MB를 초과합니다. 원활한 AI 분석을 위해 MP3 파일로 변환하거나 용량을 줄여서 업로드해 주세요!'
      );
      if (fileInputRef.current) fileInputRef.current.value = '';
      return;
    }
    setNonMusicNotice(null);
    latestFileRef.current = selectedFile;
    setFile(selectedFile);
    rememberSessionAudioFile(null, selectedFile.name, selectedFile);
    replaceAudioUrl(URL.createObjectURL(selectedFile));
  };

  const handleReattachAudioFile = (e) => {
    const selectedFile = e.target.files?.[0];
    const intent = reattachIntentRef.current;
    reattachIntentRef.current = 'play_only';
    if (reattachFileInputRef.current) reattachFileInputRef.current.value = '';
    if (!selectedFile) return;
    if (selectedFile.size > 25 * 1024 * 1024) {
      alert(
        isEn
          ? '⚠️ File size exceeds 25MB. Please convert to MP3 or compress below 25MB before uploading.'
          : '⚠️ 파일 용량이 25MB를 초과합니다. 원활한 처리를 위해 25MB 이하 파일로 연결해 주세요.'
      );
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
      if (Number(shellTokens) < DEEP_COACH_SHELL_COST) {
        setDeepCoachError(
          isEn
            ? `Not enough Shells (Current: 🐚 ${shellTokens}, Required: 🐚 ${DEEP_COACH_SHELL_COST}).`
            : `보유 조개가 부족합니다. (현재 🐚 ${shellTokens}개 / 필요 🐚 ${DEEP_COACH_SHELL_COST}개)`
        );
        onOpenShop?.({
          requiredShells: DEEP_COACH_SHELL_COST,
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
            ? 'Please sign in first to unlock Deep Coach (3 Shells).'
            : '정밀 청음 Deep Coach(🐚 3개)를 이용하려면 먼저 로그인해 주세요.'
        );
      }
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
    if (Number(shellTokens) < DEEP_COACH_SHELL_COST) {
      setDeepCoachError(
        isEn
          ? `Not enough Shells (Current: 🐚 ${shellTokens}, Required: 🐚 ${DEEP_COACH_SHELL_COST}).`
          : `보유 조개가 부족합니다. (현재 🐚 ${shellTokens}개 / 필요 🐚 ${DEEP_COACH_SHELL_COST}개)`
      );
      onOpenShop?.({
        requiredShells: DEEP_COACH_SHELL_COST,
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
    setDeepCoachLoading(true);
    setDeepCoachError('');
    try {
      let accessToken = '';
      if (supabase) {
        const { data: sData } = await supabase.auth.getSession();
        accessToken = sData?.session?.access_token || '';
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

      if (onSyncShellTokens && respData.tokens_remaining !== undefined && respData.tokens_remaining !== null) {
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
    if (paywallActive && freeCredits <= 0) {
      const ok = window.confirm(
        isEn
          ? '⚡ Free daily credits reached. Watch a quick promo for +1 analysis credit?'
          : '⚡ 오늘 무료 분석 횟수를 모두 사용했습니다. 광고 시청으로 무료 분석권 +1회를 충전하시겠습니까?'
      );
      if (ok && setFreeCredits) setFreeCredits(1);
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
      return;
    }

    const formData = new FormData();
    formData.append('file', file);
    formData.append('genre', genre);
    formData.append('explicit', explicit);

    const fetchPromise = fetch(`${API_BASE_URL}/api/predict`, {
      method: 'POST',
      body: formData,
    })
      .then(async (res) => {
        if (res.status === 413) {
          return {
            status: 'error',
            detail: isEn
              ? '⚠️ Audio file is too large (max 25MB). Convert to MP3 and try again!'
              : '⚠️ 음원 파일 용량이 너무 큽니다(최대 25MB). MP3 포맷으로 가볍게 변환 후 다시 시도해 주세요!',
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
        if (data?.status === 'success') setCachedPrediction(cacheKey, data);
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

  // ④ 고해상도 인포그래픽 「🖼️ A&R 리포트 카드 (1080×1350 PNG)」 Canvas 직접 렌더링 & 즉시 저장 (QR코드 포함)
  const handleDownloadReportCard = async () => {
    if (!result) return;
    setCardExporting(true);
    try {
      const W = 1080;
      const H = 1350;
      const canvas = document.createElement('canvas');
      canvas.width = W;
      canvas.height = H;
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

      const wrapText = (text, x, y, maxW, lineH, maxLines = 2) => {
        const words = String(text || '').split('');
        let line = '';
        let curY = y;
        let count = 0;
        for (let i = 0; i < words.length; i++) {
          const test = line + words[i];
          if (ctx.measureText(test).width > maxW && line.length > 0) {
            count++;
            if (count >= maxLines) {
              ctx.fillText(line.slice(0, -1) + '…', x, curY);
              return curY + lineH;
            }
            ctx.fillText(line, x, curY);
            line = words[i];
            curY += lineH;
          } else {
            line = test;
          }
        }
        if (line) ctx.fillText(line, x, curY);
        return curY + lineH;
      };

      // 1. 배경 그라데이션 & 네온 글로우
      ctx.fillStyle = '#09090b';
      ctx.fillRect(0, 0, W, H);
      const g1 = ctx.createRadialGradient(160, 120, 20, 160, 120, 460);
      g1.addColorStop(0, 'rgba(30, 215, 96, 0.16)');
      g1.addColorStop(1, 'rgba(9, 9, 11, 0)');
      ctx.fillStyle = g1;
      ctx.fillRect(0, 0, W, H);
      const g2 = ctx.createRadialGradient(920, 420, 20, 920, 420, 440);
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
        ctx.arc(92, 92, 32, 0, Math.PI * 2);
        ctx.clip();
        ctx.drawImage(mascot, 60, 60, 64, 64);
        ctx.restore();
      } catch { /* fallback */ }

      ctx.fillStyle = '#ffffff';
      ctx.font = `900 28px ${FONT}`;
      ctx.fillText('KKIRI A&R LAB', 138, 86);
      ctx.fillStyle = '#1ed760';
      ctx.font = `800 16px ${FONT}`;
      ctx.fillText('DUAL-BRAIN AI · SOUND & HIT REPORT', 138, 113);

      const gBadgeText = `✨ ${detectedGenreStr} (${genreConf}%)`;
      ctx.font = `800 18px ${FONT}`;
      const gbW = Math.max(170, ctx.measureText(gBadgeText).width + 36);
      roundRect(W - 56 - gbW, 66, gbW, 46, 23, 'rgba(30, 215, 96, 0.16)', 'rgba(30, 215, 96, 0.5)');
      ctx.fillStyle = '#1ed760';
      ctx.textAlign = 'center';
      ctx.fillText(gBadgeText, W - 56 - gbW / 2, 95);
      ctx.textAlign = 'left';

      // 3. 곡 제목 & 등급 배지
      const trackTitle = (result.file_name || 'Untitled Track').replace(/\.[^/.]+$/, '');
      ctx.fillStyle = '#ffffff';
      ctx.font = `900 34px ${FONT}`;
      const titleDisp = ctx.measureText(trackTitle).width > W - 120 ? trackTitle.slice(0, 28) + '…' : trackTitle;
      ctx.fillText(titleDisp, 58, 180);

      ctx.fillStyle = tierTheme?.color || '#1ed760';
      ctx.font = `800 20px ${FONT}`;
      ctx.fillText(tierTheme?.badge || (isEn ? 'AI Analysis Complete' : '🎧 AI 분석 완료'), 58, 214);

      // 4. 듀얼 스코어 카드 2분할
      const cardW = (W - 136) / 2;
      const leftML = result.dual_brain?.left_brain_ml?.score ?? hitProbPercent;
      const rightDL = result.dual_brain?.right_brain_dl?.score ?? 72;

      roundRect(56, 240, cardW, 146, 20, 'rgba(30, 215, 96, 0.10)', 'rgba(30, 215, 96, 0.45)', 2);
      ctx.fillStyle = '#a1a1aa';
      ctx.font = `700 17px ${FONT}`;
      ctx.fillText(
        isEn ? 'Genre Hit Score (55% Eng A + 45% Eng B)' : '장르 내 히트 스코어 (작곡 55% + 사운드 45%)',
        80,
        274
      );
      ctx.fillStyle = '#1ed760';
      ctx.font = `900 56px ${FONT}`;
      ctx.fillText(isEn ? `${hitProbPercent} pts` : `${hitProbPercent}점`, 80, 340);
      ctx.fillStyle = '#d4d4d8';
      ctx.font = `700 15px ${FONT}`;
      ctx.fillText(
        isEn ? `CatBoost Spec Score: ${leftML} pts` : `CatBoost 스펙 점수: ${leftML}점`,
        80,
        368
      );

      const rx = 56 + cardW + 24;
      roundRect(rx, 240, cardW, 146, 20, 'rgba(139, 92, 246, 0.10)', 'rgba(139, 92, 246, 0.45)', 2);
      ctx.fillStyle = '#a1a1aa';
      ctx.font = `700 17px ${FONT}`;
      ctx.fillText(
        isEn ? 'Global Percentile · 48kHz Deep Scan' : '글로벌 전체 백분위 · 48kHz 청음',
        rx + 24,
        274
      );
      ctx.fillStyle = '#c084fc';
      ctx.font = `900 56px ${FONT}`;
      ctx.fillText(isEn ? `${globalScorePercent} pts` : `${globalScorePercent}점`, rx + 24, 340);
      ctx.fillStyle = '#d8b4fe';
      ctx.font = `700 15px ${FONT}`;
      ctx.fillText(
        isEn ? `CLAP 48kHz Audio AI: ${rightDL} pts` : `CLAP 48kHz 청각 딥러닝: ${rightDL}점`,
        rx + 24,
        368
      );

      // 5. 핵심 사운드 스펙 4칸 그리드
      const f = result.extracted_features || {};
      const boxW = (W - 152) / 4;
      const specs = isEn
        ? [
            ['TEMPO / KEY', `${f.tempo ?? '-'} BPM`, getKeyName(f.key, f.mode)],
            ['LOUDNESS', `${f.loudness ?? '-'} dB`, `Energy ${Math.round((f.energy ?? 0.5) * 100)}%`],
            ['GROOVE / MOOD', `${Math.round((f.danceability ?? 0.5) * 100)}%`, `Valence ${Math.round((f.valence ?? 0.5) * 100)}%`],
            ['15s VIRAL HOOK', result.viral_hook?.label || '0:45 ~ 1:00', `Viral ${result.viral_hook?.viral_score ?? 80}%`],
          ]
        : [
            ['템포 / 조성', `${f.tempo ?? '-'} BPM`, getKeyName(f.key, f.mode)],
            ['마스터링 음압', `${f.loudness ?? '-'} dB`, `에너지 ${Math.round((f.energy ?? 0.5) * 100)}%`],
            ['그루브 / 밝기', `${Math.round((f.danceability ?? 0.5) * 100)}%`, `밝기 ${Math.round((f.valence ?? 0.5) * 100)}%`],
            ['🎯 15초 숏폼 훅', result.viral_hook?.label || '0:45 ~ 1:00', `타율 ${result.viral_hook?.viral_score ?? 80}%`],
          ];
      specs.forEach(([lbl, val1, val2], idx) => {
        const bx = 56 + idx * (boxW + 13.3);
        roundRect(bx, 404, boxW, 96, 14, 'rgba(255, 255, 255, 0.04)', 'rgba(255, 255, 255, 0.10)');
        ctx.fillStyle = '#a1a1aa';
        ctx.font = `700 14px ${FONT}`;
        ctx.fillText(lbl, bx + 14, 430);
        ctx.fillStyle = idx === 3 ? '#1ed760' : '#ffffff';
        ctx.font = `900 20px ${FONT}`;
        ctx.fillText(val1, bx + 14, 460);
        ctx.fillStyle = '#d4d4d8';
        ctx.font = `600 14px ${FONT}`;
        ctx.fillText(val2, bx + 14, 484);
      });

      // 6. 레퍼런스 & 보컬 매칭 요약 박스
      const topSim = result.similar_tracks?.[0];
      roundRect(56, 518, W - 112, 118, 16, 'rgba(56, 189, 248, 0.08)', 'rgba(56, 189, 248, 0.28)');
      ctx.fillStyle = '#38bdf8';
      ctx.font = `800 16px ${FONT}`;
      ctx.fillText(
        isEn ? 'SOUND REFERENCE & VOCAL MATCH' : '🎛️ 사운드 레퍼런스 & 추천 보컬 매칭',
        78,
        548
      );
      ctx.fillStyle = '#ffffff';
      ctx.font = `800 19px ${FONT}`;
      const refLine = isEn
        ? (topSim
            ? `Closest Hit: ${topSim.title} - ${topSim.artist} (${topSim.similarity}% match)`
            : 'Commercial chart reference specs matched')
        : (topSim
            ? `가장 근접한 히트곡: ${topSim.title} - ${topSim.artist} (스펙 부합 ${topSim.similarity}%)`
            : '상업 차트 레퍼런스 스펙 매칭 완료');
      ctx.fillText(refLine.slice(0, 56), 78, 580);
      ctx.fillStyle = '#d4d4d8';
      ctx.font = `600 16px ${FONT}`;
      const localizedVocal = isEn ? localizeVocalMatchEn(result.vocal_match, result) : result.vocal_match;
      const vocLine = isEn
        ? `Vocal Match: ${localizedVocal?.tone || 'Modern Pop Vocal'} (${localizedVocal?.artists || ''})`
        : `🎤 추천 보컬: ${localizedVocal?.tone || '트렌디 팝 보컬'} (${localizedVocal?.artists || ''})`;
      ctx.fillText(vocLine.slice(0, 62), 78, 612);

      // 7. AI Sound Doctor 핵심 개선 요약 박스
      roundRect(56, 654, W - 112, 472, 18, 'rgba(255, 255, 255, 0.03)', 'rgba(255, 255, 255, 0.10)');
      ctx.fillStyle = '#1ed760';
      ctx.font = `900 18px ${FONT}`;
      ctx.fillText(
        isEn ? 'AI SOUND DOCTOR · KEY IMPROVEMENT SUMMARY' : '🛠️ AI SOUND DOCTOR · 핵심 개선 포인트 요약',
        78,
        688
      );

      const doctorImps = buildDoctorSummaryLines(result, lang);
      if (doctorImps.length === 0) {
        roundRect(76, 720, W - 152, 92, 12, 'rgba(30, 215, 96, 0.08)', 'rgba(30, 215, 96, 0.35)');
        ctx.fillStyle = '#1ed760';
        ctx.font = `800 17px ${FONT}`;
        ctx.fillText(
          isEn
            ? '✅ No urgent sonic bottlenecks detected — release-ready balance.'
            : '✅ 뚜렷한 음향 결함이 감지되지 않았습니다 (상업 발매 가능 밸런스)',
          98,
          773
        );
      } else {
        let fy = 716;
        doctorImps.forEach((imp, idx) => {
          roundRect(76, fy, W - 152, 86, 12, 'rgba(0, 0, 0, 0.38)', `${imp.badgeCol}55`);
          ctx.fillStyle = imp.badgeCol;
          ctx.font = `800 15px ${FONT}`;
          ctx.fillText(`[${imp.badge}] ${idx + 1}. ${imp.line.slice(0, 44)}`, 94, fy + 34);

          if (imp.gain) {
            ctx.fillStyle = '#1ed760';
            ctx.font = `800 14px ${FONT}`;
            ctx.textAlign = 'right';
            ctx.fillText(imp.gain, W - 94, fy + 34);
            ctx.textAlign = 'left';
          }

          if (imp.delta) {
            ctx.fillStyle = '#a1a1aa';
            ctx.font = `600 13.5px ${FONT}`;
            ctx.fillText(String(imp.delta).slice(0, 62), 94, fy + 64);
          }
          fy += 98;
        });
      }

      const activeCoachEntry = result?.deep_coach_by_lang?.[lang] || result?.deep_coach;
      const activeCoachHeadline = activeCoachEntry?.coaching?.headline || '';
      const activeCoachDawTag =
        activeCoachEntry?.daw_id && activeCoachEntry.daw_id !== 'universal'
          ? ` (${String(activeCoachEntry.daw_id).toUpperCase()})`
          : '';
      ctx.fillStyle = activeCoachHeadline ? '#c4b5fd' : '#94a3b8';
      ctx.font = `700 14px ${FONT}`;
      ctx.fillText(
        activeCoachHeadline
          ? `🎧 Deep Coach${activeCoachDawTag}: ${String(activeCoachHeadline).slice(0, 58)}`
          : (isEn
              ? '🎧 Timestamps & precision mix/master fixes available via KKIRI Deep Coach'
              : '🎧 초 단위 직접 청음 & 정밀 믹싱·마스터링 처방은 KKIRI Deep Coach에서 확인하세요'),
        78,
        1096
      );

      // 8. 하단 QR 코드 배너 (앱 미설치자 즉시 접속)
      roundRect(56, 1144, W - 112, 152, 18, 'rgba(30, 215, 96, 0.08)', 'rgba(30, 215, 96, 0.35)', 1.5);
      const qrCanvas = document.createElement('canvas');
      const { default: QRCode } = await import('qrcode');
      await QRCode.toCanvas(qrCanvas, 'https://kkiri-ai.netlify.app', {
        width: 120,
        margin: 1,
        color: { dark: '#09090b', light: '#ffffff' },
      });
      roundRect(76, 1160, 120, 120, 10, '#ffffff');
      ctx.drawImage(qrCanvas, 76, 1160, 120, 120);

      ctx.fillStyle = '#ffffff';
      ctx.font = `900 22px ${FONT}`;
      ctx.fillText(
        isEn ? 'Scan QR for instant AI track analysis!' : '📱 앱 없이 QR 스캔으로 내 곡도 10초 무료 AI 분석!',
        218,
        1196
      );
      ctx.fillStyle = '#1ed760';
      ctx.font = `800 18px ${FONT}`;
      ctx.fillText('https://kkiri-ai.netlify.app', 218, 1228);
      ctx.fillStyle = '#a1a1aa';
      ctx.font = `600 14.5px ${FONT}`;
      ctx.fillText(
        isEn
          ? '* Commercial fit measured purely via 48kHz audio DNA & chart specs—zero hype bias'
          : '※ 외부 마케팅·팬덤 변수를 배제한 순수 오디오 스펙·48kHz 딥러닝 기반 상업 시장 부합도',
        218,
        1262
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
  const globalScorePercent = result?.dual_scores?.global_score ?? hitProbPercent;
  const detectedGenreStr = (result?.detected_genre || result?.genre || 'k-pop').toUpperCase();
  const genreConf = result?.genre_confidence || 92;
  const tierTheme = result ? getTierTheme(result.prediction_tier) : null;
  const activeSpecs = isEn ? GENRE_GOLDEN_SPECS_EN : GENRE_GOLDEN_SPECS;
  const currentBench = activeSpecs[genre] || activeSpecs['auto'];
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
          <div className="ai-pulse-orb">
            <div className="kkiri-holo-avatar lg">
              <img src="/icon-192.png" alt="KKIRI" />
            </div>
          </div>
          <h3 className="loading-dynamic-title">{activeSteps[loadingStep]}</h3>
          <p className="loading-sub-desc">
            {isEn
              ? 'Left Brain (73,975-track Chart ML Engine) & Right Brain (LAION-CLAP 48kHz Audio AI) are scanning your highlight.'
              : '좌뇌(73,975곡 차트 스펙 엔진)와 우뇌(LAION-CLAP 48kHz 청각 신경망)가 하이라이트 구간을 정밀 분석 중입니다'}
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
                ? 'KKIRI is waking up the 48kHz audio engine — '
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
              {isEn ? 'Drop your track into the studio' : '분석할 음원을 스튜디오에 올려주세요'}
            </h2>
            <p className="lounge-subtitle">
              {isEn
                ? 'KKIRI delivers chart hit potential scores and custom mixing prescriptions.'
                : 'KKIRI가 정밀 분석으로 차트 경쟁력과 사운드 처방전을 짚어드려요.'}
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
                    ? '48kHz Lossless Waveform Scan · 18 Audio DNA Specs'
                    : '48kHz 무손실 파형 스캔 · 18개 오디오 DNA 자동 추출'}
                </div>
              </>
            )}
          </div>

          {/* 장르(AI 자동 감지 기본) & 성인 등급 2열 */}
          <div className="form-2col-row">
            <div>
              <label className="control-label">
                {isEn ? 'Target Release Genre (AI Auto-Detect)' : '타겟 발매 장르 (AI 자동 감지 기본)'}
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

            <div>
              <label className="control-label">
                {isEn ? 'Explicit Lyrics' : '성인 등급 (Explicit)'}
              </label>
              <div
                className="explicit-toggle"
                onClick={() => setExplicit(explicit === 1 ? 0 : 1)}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <span className="e-badge">E</span>
                  <span style={{ fontSize: '12.5px' }}>
                    {isEn ? 'Explicit Content' : '성인 가사 포함'}
                  </span>
                </div>
                <input
                  type="checkbox"
                  checked={explicit === 1}
                  readOnly
                  style={{ accentColor: '#1ed760', width: '16px', height: '16px' }}
                />
              </div>
            </div>
          </div>

          {/* 슬림화된 1줄 장르 기준 스펙 가이드 캡션 */}
          <div className="genre-spec-caption">
            <span>{isEn ? 'Target Specs:' : '권장 스펙:'}</span>
            <strong style={{ color: '#e4e4e7' }}>{currentBench.bpm}</strong>
            <span>·</span>
            <span>
              {isEn ? 'Loudness' : '타겟 음압'}{' '}
              <strong style={{ color: '#1ed760' }}>{currentBench.loudness}</strong>
            </span>
            <span>·</span>
            <span>
              {isEn ? 'Groove' : '그루브'}{' '}
              <strong style={{ color: '#38bdf8' }}>{currentBench.groove}</strong>
            </span>
          </div>

          <button className="analyze-btn" onClick={handleAnalyze}>
            {isEn ? 'Run Dual-Brain A&R Analysis' : '듀얼 브레인 AI 포텐셜 분석 시작'}
          </button>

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
            : (isEn ? '↓ Save A&R Report Card (PNG)' : '↓ 리포트 카드 저장 (PNG)')}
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

        const growth = activeMatch?.entry ? buildGrowthComparison(result, activeMatch.entry, lang) : null;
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
              <span style={{ fontSize: '12px', fontWeight: 800, color: '#bae6fd' }}>
                {isEn ? '📈 Compare against a previous demo?' : '📈 이전에 분석한 곡과 점수를 비교해 볼까요?'}
              </span>
              <select
                className="growth-compare-select"
                value="none"
                onChange={(e) => setCompareTargetId(e.target.value)}
                aria-label={isEn ? 'Select previous track to compare' : '비교할 이전 분석 곡 선택'}
              >
                <option value="none">
                  {isEn ? 'Select previous track...' : '비교할 이전 곡 선택 ▾'}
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
          </div>
        );
      })()}

      {/* 1. 올인원 듀얼 브레인 판정 카드 */}
      <div className="hero-verdict-card">
        <div style={{ minWidth: 0 }}>
          <div className="verdict-top-bar">
            <span
              className="tier-pill"
              style={{
                backgroundColor: `${tierTheme.color}22`,
                color: tierTheme.color,
                border: `1px solid ${tierTheme.color}55`,
              }}
            >
              {tierTheme.badge}
            </span>

            <span className="mini-tier-prob-chips">
              {isEn
                ? `AI Genre: ${detectedGenreStr} (${genreConf}%)`
                : `AI 감지 장르: ${detectedGenreStr} (${genreConf}%)`}
            </span>
          </div>

          <div className="verdict-headline" title={result.file_name}>
            {result.file_name}
          </div>
          <p className="verdict-desc">{tierTheme.comment}</p>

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
                      {isEn ? 'Composition & Structure (55%)' : '작곡·편곡 구조 (55%)'}
                    </span>
                    <strong style={{ color: '#fff', fontSize: '14px' }}>
                      {isEn ? `${leftScore} pts` : `${leftScore}점`}
                    </strong>
                  </div>
                  <div className="bar-track" style={{ height: '5px', marginBottom: '5px' }}>
                    <div className="bar-fill" style={{ width: `${leftScore}%`, background: '#38bdf8' }} />
                  </div>
                  <div className="brain-card-sub">
                    {firstChorusSec !== undefined && firstChorusSec !== null
                      ? (isEn
                          ? `${tempoVal} BPM · 1st Hook ${formatTime(Math.round(firstChorusSec))} · Groove ${grooveVal}%`
                          : `${tempoVal} BPM · 첫 후렴 ${formatTime(Math.round(firstChorusSec))} · 그루브 ${grooveVal}%`)
                      : (isEn
                          ? `${tempoVal} BPM · Groove ${grooveVal}% · Global ${globalScorePercent}`
                          : `${tempoVal} BPM · 그루브 ${grooveVal}% · 글로벌 ${globalScorePercent}점`)}
                  </div>
                </div>

                <div className="brain-score-card purple">
                  <div className="brain-card-head">
                    <span style={{ color: '#c084fc', fontWeight: 800 }}>
                      {isEn ? 'Mixing & Sound Quality (45%)' : '믹싱·사운드 완성도 (45%)'}
                    </span>
                    <strong style={{ color: '#fff', fontSize: '14px' }}>
                      {isEn ? `${rightScore} pts` : `${rightScore}점`}
                    </strong>
                  </div>
                  <div className="bar-track" style={{ height: '5px', marginBottom: '5px' }}>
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

        {/* SVG 원형 게이지 */}
        <div className="gauge-box">
          <svg width="124" height="124" viewBox="0 0 160 160">
            <circle cx="80" cy="80" r="64" fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth="12" />
            <circle
              cx="80"
              cy="80"
              r="64"
              fill="none"
              stroke="#1ed760"
              strokeWidth="12"
              strokeLinecap="round"
              strokeDasharray={2 * Math.PI * 64}
              strokeDashoffset={2 * Math.PI * 64 * (1 - hitProbPercent / 100)}
              transform="rotate(-90 80 80)"
              style={{ transition: 'stroke-dashoffset 0.8s ease-out' }}
            />
            <text x="80" y="75" textAnchor="middle" fill="#fff" fontSize="28" fontWeight="900">
              {isEn ? hitProbPercent : `${hitProbPercent}점`}
            </text>
            <text x="80" y="97" textAnchor="middle" fill="#1ed760" fontSize="10.5" fontWeight="800">
              GENRE HIT SCORE
            </text>
          </svg>
          <div style={{ fontSize: '10.5px', color: '#a1a1aa', marginTop: '4px' }}>
            {isEn ? 'Global Percentile:' : '글로벌 기준:'}{' '}
            <strong style={{ color: '#fff' }}>
              {isEn ? `${globalScorePercent} pts` : `${globalScorePercent}점`}
            </strong>
          </div>
        </div>
      </div>

      {/* 2. 스튜디오 파형 & 15초 바이럴 클립 & 4구간 타임라인 카드 */}
      {(audioUrl || result?.viral_hook || result?.timeline) && (
        <div className="waveform-player-card">
          {audioUrl ? (
            <div style={{ marginBottom: '12px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '6px' }}>
                <span style={{ fontSize: '11.5px', fontWeight: 800, color: '#1ed760' }}>STUDIO WAVEFORM PLAYER</span>
                <span style={{ fontSize: '11.5px', color: '#a1a1aa' }}>{currentTime} / {duration}</span>
              </div>
              <div ref={waveformRef} className="waveform-container" />
              <button type="button" className="analyze-btn" style={{ marginTop: '8px', marginBottom: 0, padding: '9px', fontSize: '12px' }} onClick={togglePlay}>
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
                padding: '10px 12px', borderRadius: '10px', marginBottom: '10px',
                background: 'rgba(139, 92, 246, 0.14)', border: '1px solid rgba(139, 92, 246, 0.4)',
                display: 'flex', justifyContent: 'space-between', alignItems: 'center',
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
                <span style={{ fontSize: '11.5px', color: '#1ed760', fontWeight: 800 }}>
                  {isEn ? '▶ Jump' : '▶ 구간 점프'}
                </span>
              ) : !isBuiltInSample ? (
                <span style={{ fontSize: '11.5px', color: '#c4b5fd', fontWeight: 800, whiteSpace: 'nowrap' }}>
                  {isEn ? '📎 Link Audio' : '📎 원음 연결'}
                </span>
              ) : null}
            </div>
          )}

          {result?.timeline && (
            <div>
              <div style={{ fontSize: '11.5px', color: '#a1a1aa', fontWeight: 700, marginBottom: '6px' }}>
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
            <div className="deep-coach-wrap">
              {!coaching ? (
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
                              className={`deep-coach-cta-btn${deepCoachLoading ? ' is-loading' : ''}`}
                              onClick={handleRequestDeepCoach}
                              disabled={deepCoachLoading}
                            >
                              {deepCoachLoading ? (
                                (() => {
                                  const loadingSteps = isEn
                                    ? [
                                        'Auditing highlight balance...',
                                        'Pinpointing 0:00 timestamps...',
                                        'Calculating DAW knob settings...',
                                      ]
                                    : [
                                        '하이라이트 밸런스 정밀 청음 중...',
                                        '귀에 걸리는 초 단위 타임코드 분석 중...',
                                        'DAW EQ·컴프·리미터 노브 계산 중...',
                                      ];
                                  return (
                                    <>
                                      <span className="deep-coach-live-spinner" aria-hidden="true" />
                                      <span>{loadingSteps[deepCoachLoadStep % loadingSteps.length]}</span>
                                      <span className="deep-coach-step-dots" aria-hidden="true">
                                        {loadingSteps.map((_, idx) => (
                                          <span
                                            key={idx}
                                            className={`deep-coach-step-dot${idx === deepCoachLoadStep ? ' active' : ''}`}
                                          />
                                        ))}
                                      </span>
                                    </>
                                  );
                                })()
                              ) : !user ? (
                                isEn
                                  ? 'Sign In & Unlock (🐚 3)'
                                  : '로그인하고 처방 열기 (🐚 3개)'
                              ) : isEn ? (
                                `Open Prescriptions (🐚 ${DEEP_COACH_SHELL_COST})`
                              ) : (
                                `정밀 처방 열기 (🐚 ${DEEP_COACH_SHELL_COST}개)`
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
                                  ? { file, highlightOffset: result?.highlight_offset ?? null, fileName: result?.file_name || file.name }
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
                          : 'STUDIO DSP'}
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
                          {isEn ? 'Priority Mix & Master Prescriptions (Switch DAW Free)' : '우선순위별 실전 DAW 처방전 (DAW 즉시 전환)'}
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
                                ? { file, highlightOffset: result?.highlight_offset ?? null, fileName: result?.file_name || file.name }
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
                  cost={DEEP_COACH_SHELL_COST}
                  currentBalance={shellTokens}
                  lang={lang}
                  onOpenShop={onOpenShop}
                  title={isEn ? 'Unlock Deep Coach DAW Prescriptions?' : 'Deep Coach 초 단위 · DAW 정밀 처방을 열까요?'}
                  message={
                    isEn
                      ? 'Combines studio LUFS/Phase measurements with 36s highlight analysis to generate exact timestamped mix notes and DAW knob settings.\n(Shells are deducted only after the report succeeds.)'
                      : '실측 스튜디오 수치와 하이라이트 36초 구간 분석을 결합해 초 단위 타임코드 노트와 DAW 실전 노브 세팅표를 생성합니다.\n(리포트 생성이 정상 완료된 후에만 조개 3개가 차감됩니다.)'
                  }
                  confirmLabel={isEn ? `Unlock Prescriptions (🐚 ${DEEP_COACH_SHELL_COST})` : `정밀 처방 열기 (🐚 ${DEEP_COACH_SHELL_COST}개)`}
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
                {isEn ? 'STUDIO MASTERING METER (ITU-R BS.1770 / 4× TRUE PEAK)' : 'STUDIO MASTERING METER · 스튜디오 표준 계측'}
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
                    {isEn ? 'TRUE PEAK (4× ISP)' : '트루 피크 (4× ISP)'}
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