import React, { useState, useRef, useEffect, useCallback } from 'react';
import { getFreshAccessToken } from '../supabaseClient';
import ShellConfirmModal from './ShellConfirmModal';

const API_BASE_URL =
  import.meta.env.VITE_API_URL || 'https://kkiri722-kkiri722-hit-backend.hf.space';
const MASTER_SHELL_COST = 2;

const STYLE_OPTIONS = [
  {
    id: 'balanced',
    ko: '밸런스',
    en: 'Balanced',
    descKo: '원곡 색깔 유지 · 먹먹함과 클리핑만 깔끔 정리',
    descEn: 'Preserves original tone while fixing mud & clipping',
  },
  {
    id: 'punch',
    ko: '펀치',
    en: 'Warm & Punch',
    descKo: '킥·베이스 저역 탄력과 묵직한 타격감 보강',
    descEn: 'Tighter low-end punch & warm analog body',
  },
  {
    id: 'bright',
    ko: '선명',
    en: 'Open & Bright',
    descKo: '보컬을 앞으로 꺼내고 고역을 시원하게 개방',
    descEn: 'Forward vocal presence & crisp top-end air',
  },
];

const INTENSITY_OPTIONS = [
  { id: 'soft', ko: '부드럽게', en: 'Soft', lufs: '-11.5 LUFS' },
  { id: 'standard', ko: '표준', en: 'Standard', lufs: '-9.5 LUFS' },
  { id: 'loud', ko: '강하게', en: 'Loud', lufs: '-8.2 LUFS' },
];

const GENRE_OPTIONS = [
  { id: 'auto', ko: '자동', en: 'Auto', recStyle: 'balanced' },
  { id: 'k-pop', ko: 'K-POP·팝', en: 'K-Pop / Pop', recStyle: 'bright' },
  { id: 'hip-hop', ko: '힙합·트랩', en: 'Hip-Hop', recStyle: 'punch' },
  { id: 'r-n-b', ko: 'R&B', en: 'R&B', recStyle: 'balanced' },
  { id: 'edm', ko: 'EDM', en: 'EDM', recStyle: 'punch' },
  { id: 'rock', ko: '록·밴드', en: 'Rock', recStyle: 'punch' },
  { id: 'acoustic', ko: '발라드·어쿠스틱', en: 'Acoustic', recStyle: 'balanced' },
];

const PREVIEW_LOADING_STEPS_KO = [
  '하이라이트 구간의 음압과 저역 밸런스를 살피고 있어요...',
  '먹먹한 대역을 걷어내고 보컬·악기 선명도를 다듬고 있어요...',
  '클리핑 없는 상업 표준 마스터링 사운드로 완성하고 있어요!',
];

const PREVIEW_LOADING_STEPS_EN = [
  'Scanning highlight loudness and low-end balance...',
  'Cleaning mud and polishing vocal & instrument clarity...',
  'Locking in a clip-safe studio master preview!',
];

const FULL_MASTER_STEPS_KO = [
  'KKIRI AI 마스터링 콘솔에 원음 트랙을 불러오고 있어요...',
  '저역대를 단단하게 모으고 보컬 포켓 밸런스를 잡는 중이에요...',
  '멀티밴드 다이내믹스로 드럼과 멜로디에 탄력을 불어넣고 있어요...',
  '트루피크 리미터로 클리핑 없이 상업 음압을 맞추고 있어요...',
  '고음질 풀버전 마스터 파일을 정밀 인코딩·검증하고 있어요...',
];

const FULL_MASTER_STEPS_EN = [
  'Loading your full track onto the KKIRI Mastering Console...',
  'Tightening low-end punch & carving vocal pocket clarity...',
  'Applying multiband dynamics for commercial glue...',
  'Finishing loudness with clip-safe True-Peak limiting...',
  'Precision-encoding and verifying your full-track master file...',
];

const FULL_MASTER_LOOP_KO = [
  '전곡 정밀 마스터링 연산 중 · 멈춘 것이 아니니 잠시만 기다려 주세요',
  '트루피크 클리핑 방지 정밀 검사 중...',
  '유통사 규격 음압 및 스테레오 위상 밸런스 검증 중...',
  '고음질 마스터 파일 패키징 및 다운로드 전송 준비 중...',
];

const FULL_MASTER_LOOP_EN = [
  'Running full-track mastering DSP—working normally...',
  'Verifying True-Peak clip safety across the entire track...',
  'Checking commercial loudness target & stereo phase balance...',
  'Packaging your high-res master file for download...',
];

function fmtTime(sec) {
  const s = Math.max(0, Math.floor(sec || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

export default function MasteringStudio({
  user = null,
  shellTokens = 0,
  lang = 'ko',
  incomingTrack = null,
  prewarmedMaster = null,
  onConsumeIncomingTrack = null,
  onCancelPrewarm = null,
  onMasterReady = null,
  onOpenCoverWithTrack = null,
  onOpenAuth = null,
  onSyncShellTokens = null,
  onOpenShop = null,
  hubEconomy = null,
  onApplyEconomy = null,
  onRefreshEconomy = null,
}) {
  const isEn = lang === 'en';
  const isHubAdmin = Boolean(hubEconomy?.is_admin);
  const masterFreeRemaining = isHubAdmin ? 1 : (hubEconomy?.daily_pass?.master_free_remaining ?? 1);
  const masterFreeTotal = hubEconomy?.daily_pass?.master_free_total ?? 1;

  const [file, setFile] = useState(null);
  const [dragActive, setDragActive] = useState(false);
  const [highlightOffset, setHighlightOffset] = useState(null);
  const [style, setStyle] = useState('balanced');
  const [intensity, setIntensity] = useState('standard');
  const [genre, setGenre] = useState('auto');
  const [outputFormat, setOutputFormat] = useState('mp3');
  const activeMasterCost = (isHubAdmin || masterFreeRemaining > 0) ? 0 : MASTER_SHELL_COST;

  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState('');
  const [previewData, setPreviewData] = useState(null);

  const [abMode, setAbMode] = useState('after'); // 'after' | 'before'
  const [isPlaying, setIsPlaying] = useState(false);
  const [playTime, setPlayTime] = useState(0);
  const [playDur, setPlayDur] = useState(30);

  const [confirmOpen, setConfirmOpen] = useState(false);
  const [fullLoading, setFullLoading] = useState(false);
  const [previewLoadStep, setPreviewLoadStep] = useState(0);
  const [previewElapsedSec, setPreviewElapsedSec] = useState(0);
  const [fullLoadStep, setFullLoadStep] = useState(0);
  const [fullElapsedSec, setFullElapsedSec] = useState(0);
  const [fullError, setFullError] = useState('');
  const [lastDownload, setLastDownload] = useState(null); // { url, name, metrics }

  useEffect(() => {
    if (previewData) {
      onMasterReady?.();
    }
  }, [previewData, onMasterReady]);

  useEffect(() => {
    if (!previewLoading) {
      setPreviewLoadStep(0);
      setPreviewElapsedSec(0);
      return undefined;
    }
    setPreviewLoadStep(0);
    setPreviewElapsedSec(0);
    const stepId = setInterval(() => {
      setPreviewLoadStep((s) => Math.min(2, s + 1));
    }, 1200);
    const timerId = setInterval(() => {
      setPreviewElapsedSec((s) => s + 1);
    }, 1000);
    return () => {
      clearInterval(stepId);
      clearInterval(timerId);
    };
  }, [previewLoading]);

  useEffect(() => {
    if (!fullLoading) {
      setFullLoadStep(0);
      setFullElapsedSec(0);
      return undefined;
    }
    setFullLoadStep(0);
    setFullElapsedSec(0);
    const stepId = setInterval(() => {
      setFullLoadStep((s) => Math.min(4, s + 1));
    }, 3200);
    const timerId = setInterval(() => {
      setFullElapsedSec((s) => s + 1);
    }, 1000);
    return () => {
      clearInterval(stepId);
      clearInterval(timerId);
    };
  }, [fullLoading]);

  const fileInputRef = useRef(null);
  const abortRef = useRef(null);
  const audioRefs = useRef({ before: null, after: null });
  const abModeRef = useRef('after');
  const appliedPrewarmKeyRef = useRef('');
  const manualOverrideRef = useRef(false);
  const lastSeenPrewarmKeyRef = useRef('');
  const previewClipCacheRef = useRef({ file: null, previewId: '', beforeAudioUrl: '' });
  const previewResultMapRef = useRef(new Map());

  const seedPreviewCaches = useCallback((targetFile, data) => {
    if (!(targetFile instanceof File) || !data) return;
    if (previewClipCacheRef.current.file !== targetFile) {
      previewResultMapRef.current.clear();
    }
    const nextBefore = data.before_audio_url || previewClipCacheRef.current.beforeAudioUrl || '';
    previewClipCacheRef.current = {
      file: targetFile,
      previewId: data.preview_id || previewClipCacheRef.current.previewId || '',
      beforeAudioUrl: nextBefore,
    };
    const merged = nextBefore && !data.before_audio_url ? { ...data, before_audio_url: nextBefore } : data;
    if (merged.style && merged.intensity) {
      const gKey = merged.genre || 'auto';
      previewResultMapRef.current.set(`${merged.style}::${merged.intensity}::${gKey}`, merged);
    }
  }, []);

  useEffect(() => {
    abModeRef.current = abMode;
  }, [abMode]);

  // Clean up object URL on unmount / replacement
  useEffect(() => {
    return () => {
      if (lastDownload?.url) {
        URL.revokeObjectURL(lastDownload.url);
      }
    };
  }, [lastDownload]);

  const stopAllAudio = useCallback(() => {
    ['before', 'after'].forEach((k) => {
      const el = audioRefs.current[k];
      if (el) {
        el.pause();
        el.currentTime = 0;
      }
    });
    setIsPlaying(false);
    setPlayTime(0);
  }, []);

  const runPreview = useCallback(
    async (targetFile, targetStyle, targetIntensity, targetOffset = null, targetGenre = 'auto') => {
      if (!(targetFile instanceof File)) return;
      if (abortRef.current) {
        abortRef.current.abort();
      }
      if (onCancelPrewarm) {
        onCancelPrewarm();
      }

      if (previewClipCacheRef.current.file !== targetFile) {
        previewClipCacheRef.current = { file: targetFile, previewId: '', beforeAudioUrl: '' };
        previewResultMapRef.current.clear();
      }

      const genreKey = targetGenre || 'auto';
      const comboKey = `${targetStyle}::${targetIntensity}::${genreKey}`;
      const localCached = previewResultMapRef.current.get(comboKey);
      if (localCached) {
        stopAllAudio();
        setPreviewError('');
        setFullError('');
        setPreviewData(localCached);
        setAbMode('after');
        setPlayDur(Number(localCached.clip_duration || 30));
        setPreviewLoading(false);
        return;
      }

      const ctrl = new AbortController();
      abortRef.current = ctrl;

      stopAllAudio();
      setPreviewLoading(true);
      setPreviewError('');
      setFullError('');

      const postPreview = async (useCachedId) => {
        const fd = new FormData();
        fd.append('style', targetStyle);
        fd.append('intensity', targetIntensity);
        fd.append('genre', genreKey);
        if (useCachedId && previewClipCacheRef.current.previewId) {
          fd.append('preview_id', previewClipCacheRef.current.previewId);
          if (previewClipCacheRef.current.beforeAudioUrl) {
            fd.append('skip_before', '1');
          }
        } else {
          fd.append('file', targetFile);
          if (targetOffset !== null && targetOffset !== undefined && Number.isFinite(Number(targetOffset))) {
            fd.append('highlight_offset', String(targetOffset));
          }
        }
        return fetch(`${API_BASE_URL}/api/master-preview`, {
          method: 'POST',
          body: fd,
          signal: ctrl.signal,
        });
      };

      try {
        const canUseClipCache = Boolean(
          previewClipCacheRef.current.file === targetFile && previewClipCacheRef.current.previewId
        );
        let res = await postPreview(canUseClipCache);
        if (canUseClipCache && res.status === 404) {
          previewClipCacheRef.current.previewId = '';
          res = await postPreview(false);
        }
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          throw new Error(data.detail || (isEn ? 'Mastering preview failed.' : '마스터링 미리듣기 생성에 실패했습니다.'));
        }
        const merged =
          !data.before_audio_url && previewClipCacheRef.current.beforeAudioUrl
            ? { ...data, before_audio_url: previewClipCacheRef.current.beforeAudioUrl }
            : data;
        seedPreviewCaches(targetFile, merged);
        setPreviewData(merged);
        setAbMode('after');
        setPlayDur(Number(merged.clip_duration || 30));
      } catch (err) {
        if (err?.name === 'AbortError') return;
        setPreviewError(err?.message || (isEn ? 'Failed to generate preview.' : '미리듣기 처리 중 오류가 발생했습니다.'));
      } finally {
        if (abortRef.current === ctrl) {
          setPreviewLoading(false);
        }
      }
    },
    [isEn, onCancelPrewarm, seedPreviewCaches, stopAllAudio]
  );

  // Handoff from SingleAnalyzer ("✨ 이 곡 바로 마스터링 들어보기")
  useEffect(() => {
    if (!incomingTrack?.file) return;
    const f = incomingTrack.file;
    const hl = incomingTrack.highlightOffset ?? null;
    const incomingPid = incomingTrack.masterPreviewId || (prewarmedMaster?.file === f ? prewarmedMaster.masterPreviewId : '') || '';
    if (incomingPid) {
      if (previewClipCacheRef.current.file !== f) {
        previewResultMapRef.current.clear();
      }
      previewClipCacheRef.current = {
        file: f,
        previewId: incomingPid,
        beforeAudioUrl: previewClipCacheRef.current.file === f ? previewClipCacheRef.current.beforeAudioUrl : '',
      };
    }
    manualOverrideRef.current = false;
    setFile(f);
    setHighlightOffset(hl);
    setGenre('auto');
    setLastDownload(null);

    const matchesPrewarm = prewarmedMaster?.file === f;
    if (matchesPrewarm && prewarmedMaster.status === 'ready' && prewarmedMaster.previewData) {
      stopAllAudio();
      setStyle(prewarmedMaster.style || 'balanced');
      setIntensity(prewarmedMaster.intensity || 'standard');
      setPreviewError('');
      setFullError('');
      seedPreviewCaches(f, prewarmedMaster.previewData);
      setPreviewData(prewarmedMaster.previewData);
      setAbMode('after');
      setPlayDur(Number(prewarmedMaster.previewData.clip_duration || 30));
      setPreviewLoading(false);
      appliedPrewarmKeyRef.current = prewarmedMaster.fileKey;
    } else if (matchesPrewarm && prewarmedMaster.status === 'loading') {
      stopAllAudio();
      setStyle(prewarmedMaster.style || 'balanced');
      setIntensity(prewarmedMaster.intensity || 'standard');
      setPreviewError('');
      setFullError('');
      setPreviewData(null);
      setPreviewLoading(true);
    } else {
      if (prewarmedMaster?.fileKey) {
        appliedPrewarmKeyRef.current = prewarmedMaster.fileKey;
      }
      runPreview(f, style, intensity, hl, 'auto');
    }

    if (onConsumeIncomingTrack) onConsumeIncomingTrack();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [incomingTrack]);

  // Background prewarm hydration from SingleAnalyzer
  useEffect(() => {
    if (!prewarmedMaster?.file) return;
    if (prewarmedMaster.fileKey !== lastSeenPrewarmKeyRef.current) {
      lastSeenPrewarmKeyRef.current = prewarmedMaster.fileKey;
      manualOverrideRef.current = false;
    }
    if (manualOverrideRef.current) return;
    if (appliedPrewarmKeyRef.current === prewarmedMaster.fileKey) return;

    if (prewarmedMaster.status === 'ready' && prewarmedMaster.previewData) {
      stopAllAudio();
      setFile(prewarmedMaster.file);
      setHighlightOffset(prewarmedMaster.highlightOffset ?? null);
      setStyle(prewarmedMaster.style || 'balanced');
      setIntensity(prewarmedMaster.intensity || 'standard');
      setGenre('auto');
      setLastDownload(null);
      setPreviewError('');
      setFullError('');
      seedPreviewCaches(prewarmedMaster.file, prewarmedMaster.previewData);
      setPreviewData(prewarmedMaster.previewData);
      setAbMode('after');
      setPlayDur(Number(prewarmedMaster.previewData.clip_duration || 30));
      setPreviewLoading(false);
      appliedPrewarmKeyRef.current = prewarmedMaster.fileKey;
    } else if (prewarmedMaster.status === 'loading') {
      stopAllAudio();
      setFile(prewarmedMaster.file);
      setHighlightOffset(prewarmedMaster.highlightOffset ?? null);
      setGenre('auto');
      setLastDownload(null);
      setPreviewError('');
      setFullError('');
      setPreviewData(null);
      setPreviewLoading(true);
    } else {
      appliedPrewarmKeyRef.current = prewarmedMaster.fileKey;
      setFile(prewarmedMaster.file);
      setHighlightOffset(prewarmedMaster.highlightOffset ?? null);
      setGenre('auto');
      setLastDownload(null);
      runPreview(prewarmedMaster.file, style, intensity, prewarmedMaster.highlightOffset ?? null, 'auto');
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [prewarmedMaster]);

  const handleFileChange = (e) => {
    const picked = e.target.files?.[0];
    if (!picked) return;
    e.target.value = '';
    manualOverrideRef.current = true;
    if (onCancelPrewarm) onCancelPrewarm();
    stopAllAudio();
    setFile(picked);
    setHighlightOffset(null);
    setPreviewData(null);
    setPreviewError('');
    setFullError('');
    setLastDownload(null);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragActive(false);
    const picked = e.dataTransfer?.files?.[0];
    if (!picked) return;
    manualOverrideRef.current = true;
    if (onCancelPrewarm) onCancelPrewarm();
    stopAllAudio();
    setFile(picked);
    setHighlightOffset(null);
    setPreviewData(null);
    setPreviewError('');
    setFullError('');
    setLastDownload(null);
  };

  const handleStartPreview = () => {
    if (!(file instanceof File)) {
      alert(isEn ? 'Please select an audio track (.mp3, .wav) first!' : '마스터링할 음원(.mp3, .wav) 파일을 먼저 선택해 주세요!');
      return;
    }
    runPreview(file, style, intensity, highlightOffset, genre);
  };

  const handleSelectStyle = (nextStyle) => {
    if (nextStyle === style) return;
    manualOverrideRef.current = true;
    if (prewarmedMaster?.fileKey) {
      appliedPrewarmKeyRef.current = prewarmedMaster.fileKey;
    }
    setStyle(nextStyle);
    setLastDownload(null);
    if (file instanceof File && previewData) {
      runPreview(file, nextStyle, intensity, highlightOffset, genre);
    }
  };

  const handleSelectIntensity = (nextInten) => {
    if (nextInten === intensity) return;
    manualOverrideRef.current = true;
    if (prewarmedMaster?.fileKey) {
      appliedPrewarmKeyRef.current = prewarmedMaster.fileKey;
    }
    setIntensity(nextInten);
    setLastDownload(null);
    if (file instanceof File && previewData) {
      runPreview(file, style, nextInten, highlightOffset, genre);
    }
  };

  const handleSelectGenre = (nextGenre) => {
    if (nextGenre === genre) return;
    manualOverrideRef.current = true;
    if (prewarmedMaster?.fileKey) {
      appliedPrewarmKeyRef.current = prewarmedMaster.fileKey;
    }
    setGenre(nextGenre);
    setLastDownload(null);
    if (file instanceof File && previewData) {
      runPreview(file, style, intensity, highlightOffset, nextGenre);
    }
  };

  const switchAbMode = (nextMode) => {
    const prevEl = audioRefs.current[abModeRef.current];
    const nextEl = audioRefs.current[nextMode];
    const t = prevEl ? prevEl.currentTime : playTime;
    const wasPlaying = prevEl ? !prevEl.paused : false;

    ['before', 'after'].forEach((k) => {
      const el = audioRefs.current[k];
      if (!el) return;
      if (k !== nextMode) {
        el.pause();
        el.muted = true;
      }
    });

    setAbMode(nextMode);
    if (nextEl) {
      nextEl.currentTime = t;
      nextEl.muted = false;
      if (wasPlaying) {
        nextEl.play().catch(() => {});
      }
    }
  };

  const togglePlay = () => {
    const cur = audioRefs.current[abModeRef.current];
    if (!cur) return;
    if (cur.paused) {
      ['before', 'after'].forEach((k) => {
        const el = audioRefs.current[k];
        if (el && k !== abModeRef.current) {
          el.pause();
          el.muted = true;
        }
      });
      cur.muted = false;
      cur.play().then(() => setIsPlaying(true)).catch(() => {});
    } else {
      cur.pause();
      setIsPlaying(false);
    }
  };

  const handleSeek = (val) => {
    const cur = audioRefs.current[abModeRef.current];
    const dur = cur?.duration || playDur || 30;
    const nextTime = (Number(val) / 1000) * dur;
    ['before', 'after'].forEach((k) => {
      const el = audioRefs.current[k];
      if (el && Number.isFinite(nextTime)) {
        el.currentTime = nextTime;
      }
    });
    setPlayTime(nextTime);
  };

  useEffect(() => {
    const id = setInterval(() => {
      const cur = audioRefs.current[abModeRef.current];
      if (!cur) return;
      if (!cur.paused) {
        setPlayTime(cur.currentTime || 0);
        if (cur.duration && Number.isFinite(cur.duration)) {
          setPlayDur(cur.duration);
        }
      }
    }, 120);
    return () => clearInterval(id);
  }, []);

  const handleRequestFullMaster = () => {
    if (!(file instanceof File)) return;
    if (!user) {
      if (onOpenAuth) onOpenAuth();
      return;
    }
    if (!isHubAdmin && activeMasterCost > 0 && Number(shellTokens ?? 0) < activeMasterCost) {
      setFullError(
        isEn
          ? `You need ${activeMasterCost} 🐚 Shells to export ${outputFormat.toUpperCase()} master (Current balance: ${shellTokens}). Complete Daily Missions to earn up to 20 Shells!`
          : `${outputFormat.toUpperCase()} 풀버전 마스터에는 🐚 조개 ${activeMasterCost}개가 필요합니다. (현재 보유: ${shellTokens}개 · 오늘의 미션 완료 시 조개 적립)`
      );
      onOpenShop?.({
        requiredShells: activeMasterCost,
        featureName: isEn
          ? `Full-Track AI Mastering (${outputFormat.toUpperCase()})`
          : `AI 마스터링 ${outputFormat.toUpperCase()} 저장`,
      });
      return;
    }
    setFullError('');
    setConfirmOpen(true);
  };

  const executeFullMaster = async () => {
    if (!(file instanceof File)) return;
    setConfirmOpen(false);
    setFullLoading(true);
    setFullError('');

    try {
      const accessToken = await getFreshAccessToken();
      if (!accessToken) {
        if (onOpenAuth) onOpenAuth();
        setFullError(isEn ? 'Session expired. Please sign in again.' : '로그인 세션이 만료되었습니다. 다시 로그인해 주세요.');
        return;
      }

      const fd = new FormData();
      fd.append('file', file);
      fd.append('style', style);
      fd.append('intensity', intensity);
      fd.append('genre', genre);
      fd.append('output_format', outputFormat);

      const res = await fetch(`${API_BASE_URL}/api/master-full`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${accessToken}` },
        body: fd,
      });

      if (!res.ok) {
        const errJson = await res.json().catch(() => ({}));
        throw new Error(
          errJson.detail ||
            (isEn ? 'Full-track mastering failed. No shells were deducted.' : '풀버전 마스터링 처리에 실패했습니다. 조개는 차감되지 않았습니다.')
        );
      }

      const remHeader = res.headers.get('X-KKIRI-Tokens-Remaining');
      if (remHeader !== null && remHeader !== '' && onSyncShellTokens) {
        const parsedRem = Number(remHeader);
        if (Number.isFinite(parsedRem)) onSyncShellTokens(parsedRem);
      }
      if (onRefreshEconomy) {
        void onRefreshEconomy();
      } else if (onApplyEconomy && remHeader !== null && remHeader !== '') {
        const parsedRem = Number(remHeader);
        if (Number.isFinite(parsedRem)) onApplyEconomy({ mission_shells: parsedRem });
      }

      let fullMetrics = null;
      const metricsB64 = res.headers.get('X-KKIRI-Master-Metrics');
      if (metricsB64) {
        try {
          const bin = atob(metricsB64);
          const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
          fullMetrics = JSON.parse(new TextDecoder('utf-8').decode(bytes));
        } catch {
          fullMetrics = null;
        }
      }

      const blob = await res.blob();
      const ext = outputFormat === 'wav' ? 'wav' : 'mp3';
      const baseName = (file.name || 'kkiri_track').replace(/\.[^/.]+$/, '');
      const downloadName = `${baseName}_KKIRI_MASTER_${style}.${ext}`;
      const url = URL.createObjectURL(blob);

      setLastDownload((prev) => {
        if (prev?.url) URL.revokeObjectURL(prev.url);
        return { url, name: downloadName, metrics: fullMetrics };
      });

      // Trigger immediate download
      const a = document.createElement('a');
      a.href = url;
      a.download = downloadName;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
    } catch (err) {
      setFullError(err?.message || (isEn ? 'Full-track mastering failed.' : '풀버전 마스터링 중 오류가 발생했습니다.'));
    } finally {
      setFullLoading(false);
    }
  };

  const b = previewData?.metrics?.before;
  const a = previewData?.metrics?.after;
  const vocDelta =
    b && a && Number.isFinite(b.vocal_vs_mud_db) && Number.isFinite(a.vocal_vs_mud_db)
      ? Number((a.vocal_vs_mud_db - b.vocal_vs_mud_db).toFixed(2))
      : null;

  const activeStyleObj = STYLE_OPTIONS.find((s) => s.id === style) || STYLE_OPTIONS[0];
  const activeIntenObj = INTENSITY_OPTIONS.find((i) => i.id === intensity) || INTENSITY_OPTIONS[1];
  const activeGenreObj = GENRE_OPTIONS.find((g) => g.id === genre) || GENRE_OPTIONS[0];
  const recommendedStyleId = activeGenreObj.recStyle || 'balanced';

  return (
    <div className="app-stage-container" style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
      <div className="lounge-header" style={{ marginBottom: 0 }}>
        <h2 className="lounge-title">
          {isEn ? 'Upload a track to master' : '마스터링할 음원을 올려주세요'}
        </h2>
        <p className="lounge-subtitle">
          {isEn
            ? 'Audition 30s free, then export the full master only when ready.'
            : '30초 무료 비교 후 마음에 들 때만 풀버전을 저장하세요.'}
        </p>
      </div>

      {/* 업로드 / 파일 교체 바 */}
      <input
        ref={fileInputRef}
        type="file"
        accept="audio/*,.mp3,.wav,.m4a,.flac,.ogg,.aac"
        style={{ display: 'none' }}
        onChange={handleFileChange}
      />

      {!file ? (
        <div
          className={`lounge-dropzone master-lounge-dropzone ${dragActive ? 'drag-active' : ''}`}
          onClick={() => fileInputRef.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={handleDrop}
        >
          <div className="bounce-pulse-ring master-pulse-ring" aria-hidden="true">
            <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#34d399" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round">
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
          </div>
          <div className="dropzone-main-text">
            {isEn ? 'Tap to select a track to master or drag & drop' : '터치하여 마스터링할 음원 선택 또는 끌어다 놓기'}
          </div>
          <div className="dropzone-sub-text">
            {isEn
              ? '1 track (.mp3 / .wav / .m4a) · Free 30s A/B preview'
              : '1곡 (.mp3 / .wav / .m4a) · 30초 무료 A/B 미리듣기'}
          </div>
        </div>
      ) : (
        <div className="master-file-bar">
          <div style={{ minWidth: 0, flex: 1 }}>
            <div className="master-file-label">{isEn ? 'Selected Track' : '선택된 음원'}</div>
            <div className="master-file-name">{file.name}</div>
          </div>
          <button
            type="button"
            className="master-change-btn"
            onClick={() => fileInputRef.current?.click()}
            disabled={previewLoading || fullLoading}
          >
            {isEn ? 'Change Track' : '다른 곡 선택'}
          </button>
        </div>
      )}

      {/* 컴팩트 장르 선택 (선택 사항 · 기본 자동) */}
      <div className="master-genre-bar">
        <span className="master-genre-label">{isEn ? 'Genre' : '장르'}</span>
        <div className="master-genre-pills" role="group" aria-label={isEn ? 'Genre preset' : '장르 선택'}>
          {GENRE_OPTIONS.map((gOpt) => {
            const active = genre === gOpt.id;
            return (
              <button
                key={gOpt.id}
                type="button"
                className={`master-genre-pill ${active ? 'active' : ''}`}
                onClick={() => handleSelectGenre(gOpt.id)}
                disabled={previewLoading || fullLoading}
              >
                {isEn ? gOpt.en : gOpt.ko}
              </button>
            );
          })}
        </div>
      </div>

      {/* 3x3 사운드 톤 & 음압 컨트롤 */}
      <div className="glass-panel master-controls-card">
        <div className="master-section-head">
          <span>{isEn ? 'Sound Tone' : '사운드 톤'}</span>
        </div>
        <div className="master-style-grid">
          {STYLE_OPTIONS.map((opt) => {
            const active = style === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                className={`master-style-btn ${active ? 'active' : ''}`}
                onClick={() => handleSelectStyle(opt.id)}
                disabled={previewLoading || fullLoading}
              >
                <div className="master-style-top">
                  <span>{isEn ? opt.en : opt.ko}</span>
                  {opt.id === recommendedStyleId && (
                    <span className="master-rec-tag">{isEn ? 'REC' : '추천'}</span>
                  )}
                </div>
                <div className="master-style-desc">{isEn ? opt.descEn : opt.descKo}</div>
              </button>
            );
          })}
        </div>

        <div className="master-section-head" style={{ marginTop: '14px' }}>
          <span>{isEn ? 'Loudness' : '음압 강도'}</span>
          <span style={{ fontSize: '11.5px', color: '#a1a1aa' }}>
            {isEn ? 'All outputs strictly -1.0 dBTP clip-safe' : '모든 출력 -1.0 dBTP 클리핑 안전 보장'}
          </span>
        </div>
        <div className="master-intensity-row">
          {INTENSITY_OPTIONS.map((opt) => {
            const active = intensity === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                className={`master-intensity-btn ${active ? 'active' : ''}`}
                onClick={() => handleSelectIntensity(opt.id)}
                disabled={previewLoading || fullLoading}
              >
                <span className="master-inten-label">{isEn ? opt.en : opt.ko}</span>
                <span className="master-inten-lufs">{opt.lufs}</span>
              </button>
            );
          })}
        </div>
      </div>

      {!previewData && !previewLoading && (
        <div>
          <button
            type="button"
            className="analyze-btn"
            style={{ marginBottom: 0 }}
            onClick={handleStartPreview}
          >
            {isEn ? 'Start Free 30s Mastering' : '30초 무료 마스터링 시작'}
          </button>
          <div style={{ marginTop: '8px', fontSize: '11.5px', color: '#71717a', textAlign: 'center', lineHeight: 1.45 }}>
            {isEn
              ? 'Free unlimited 30s A/B previews · Export full track only when ready'
              : '30초 A/B 미리듣기는 무료 · 마음에 들 때만 풀버전 저장'}
          </div>
        </div>
      )}

      {/* 로딩 / 에러 */}
      {previewLoading && (() => {
        const steps = isEn ? PREVIEW_LOADING_STEPS_EN : PREVIEW_LOADING_STEPS_KO;
        const previewPct = Math.min(93, Math.round(25 + 68 * (1 - Math.exp(-previewElapsedSec / 4))));
        return (
          <div className="glass-panel master-loading-box" style={{ flexDirection: 'column', alignItems: 'stretch', gap: '10px', background: 'rgba(20, 20, 26, 0.78)' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
              <div className="kkiri-loading-stage sm" style={{ flexShrink: 0 }}>
                <img src="/kkiri-loading.webp" alt="KKIRI" />
              </div>
              <div style={{ minWidth: 0, flex: 1 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
                  <div style={{ fontWeight: 900, color: '#4ade80', fontSize: '13.5px' }}>
                    {isEn
                      ? `KKIRI is dialing your 30s preview (${activeStyleObj.en} · ${activeIntenObj.en})`
                      : `KKIRI가 하이라이트 사운드를 다듬고 있어요! (${activeStyleObj.ko} · ${activeIntenObj.ko})`}
                  </div>
                  <span style={{ fontSize: '11px', fontWeight: 800, color: '#a1a1aa', flexShrink: 0 }}>
                    {previewPct}% · {fmtTime(previewElapsedSec)}
                  </span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '7px', fontSize: '12px', color: '#e4e4e7', marginTop: '4px', fontWeight: 700 }}>
                  <span className="deep-coach-live-spinner" aria-hidden="true" />
                  <span>{steps[previewLoadStep]}</span>
                </div>
              </div>
            </div>
            <div className="loading-step-bar" style={{ margin: 0, maxWidth: 'none' }}>
              <div
                className="loading-step-fill"
                style={{ width: `${previewPct}%`, transition: 'width 0.6s ease' }}
              />
            </div>
            {previewElapsedSec >= 5 && (
              <div style={{ fontSize: '11.5px', color: '#bae6fd', lineHeight: 1.45, background: 'rgba(56, 189, 248, 0.08)', border: '1px solid rgba(56, 189, 248, 0.25)', borderRadius: '8px', padding: '7px 10px' }}>
                {isEn
                  ? 'Precision mastering analysis in progress — first run may take a few extra seconds.'
                  : '정밀 마스터링 연산 중이에요 · 첫 실행 시 몇 초 더 걸릴 수 있으니 잠시만 기다려 주세요!'}
              </div>
            )}
          </div>
        );
      })()}

      {previewError && (
        <div className="deep-coach-error-box">{previewError}</div>
      )}

      {/* 실시간 A/B 비교 플레이어 + 실측 개선 리포트 */}
      {previewData && !previewLoading && (
        <div className="glass-panel master-ab-card">
          <div className="master-ab-top">
            <div>
              <div className="master-ab-title">
                {isEn ? 'Real-Time A/B Audition (30s Highlight)' : '실시간 A/B 청음 비교 (하이라이트 30초)'}
              </div>
              <div className="master-ab-sub">
                {isEn
                  ? `Section ${fmtTime(previewData.highlight_offset)} ~ ${fmtTime(previewData.highlight_offset + previewData.clip_duration)} · Switch mid-playback with zero lag`
                  : `구간 ${fmtTime(previewData.highlight_offset)} ~ ${fmtTime(previewData.highlight_offset + previewData.clip_duration)} · 재생 중 버튼을 눌러 즉시 비교하세요`}
              </div>
            </div>
          </div>

          {/* A/B 전환 버튼 + 재생 */}
          <div className="master-ab-controls">
            <button type="button" className="master-play-btn" onClick={togglePlay}>
              {isPlaying ? (isEn ? '⏸ Pause' : '⏸ 일시정지') : (isEn ? '▶ Play' : '▶ 재생')}
            </button>
            <button
              type="button"
              className={`master-mode-btn ${abMode === 'after' ? 'active' : ''}`}
              onClick={() => switchAbMode('after')}
            >
              {isEn ? 'After (Mastered)' : 'After (마스터링)'}
            </button>
            <button
              type="button"
              className={`master-mode-btn ${abMode === 'before' ? 'active' : ''}`}
              onClick={() => switchAbMode('before')}
            >
              {isEn ? 'Before (Original)' : 'Before (원본)'}
            </button>
          </div>

          <div className="master-seek-row">
            <input
              type="range"
              className="master-seek-slider"
              min="0"
              max="1000"
              value={playDur > 0 ? Math.min(1000, Math.round((playTime / playDur) * 1000)) : 0}
              onChange={(e) => handleSeek(e.target.value)}
            />
            <span className="master-time-label">
              {fmtTime(playTime)} / {fmtTime(playDur)}
            </span>
          </div>

          <audio
            ref={(el) => { audioRefs.current.before = el; }}
            src={previewData.before_audio_url}
            preload="auto"
            onEnded={() => setIsPlaying(false)}
          />
          <audio
            ref={(el) => { audioRefs.current.after = el; }}
            src={previewData.after_audio_url}
            preload="auto"
            onEnded={() => setIsPlaying(false)}
          />

          {/* Before -> After 실측 수치 비교 */}
          {b && a && (
            <div className="master-metrics-grid">
              <div className="master-metric-item">
                <span>{isEn ? 'Integrated Loudness' : '통합 음압 (LUFS)'}</span>
                <strong>{b.lufs} → <em style={{ color: '#4ade80', fontStyle: 'normal' }}>{a.lufs} LUFS</em></strong>
              </div>
              <div className="master-metric-item">
                <span>{isEn ? 'True Peak (4x ISP)' : '트루 피크 (클리핑)'}</span>
                <strong>
                  <em style={{ color: b.true_peak_dbtp > -0.2 ? '#f87171' : '#a1a1aa', fontStyle: 'normal' }}>
                    {b.true_peak_dbtp > 0 ? `+${b.true_peak_dbtp}` : b.true_peak_dbtp}
                  </em>
                  {' → '}
                  <em style={{ color: '#4ade80', fontStyle: 'normal' }}>{a.true_peak_dbtp} dBTP</em>
                </strong>
              </div>
              <div className="master-metric-item">
                <span>{isEn ? 'Vocal / Mud Clarity' : '보컬·머드 선명도'}</span>
                <strong>
                  {b.vocal_vs_mud_db} → <em style={{ color: '#38bdf8', fontStyle: 'normal' }}>{a.vocal_vs_mud_db} dB</em>
                  {vocDelta !== null && vocDelta > 0 && ` (+${vocDelta})`}
                </strong>
              </div>
              <div className="master-metric-item">
                <span>{isEn ? 'Sub-120Hz Mono Clean' : '120Hz 저역 모노화'}</span>
                <strong>{b.sub_120hz_side_pct}% → <em style={{ color: '#c4b5fd', fontStyle: 'normal' }}>{a.sub_120hz_side_pct}%</em></strong>
              </div>
            </div>
          )}

          {/* 풀버전 마스터링 유료 다운로드 영역 (MP3 🐚 3개 · WAV 🐚 5개) */}
          <div className="master-download-box">
            <div className="master-download-head">
              <div>
                <div className="master-download-title">
                  {isEn ? 'Save Full Track with This Sound' : '이 사운드 그대로 풀버전 저장하기'}
                </div>
                <div className="master-download-sub">
                  {isEn
                    ? `Release-safe (-1.0 dBTP) finishing · ${isHubAdmin ? 'ADMIN Unlimited' : masterFreeRemaining > 0 ? `Daily Free Pass (${masterFreeRemaining}/${masterFreeTotal} left today)` : `Extra Export: 🐚 ${MASTER_SHELL_COST} (only after export succeeds)`}`
                    : `유통사 기준(-1.0 dBTP)으로 안전하게 마무리합니다 · ${isHubAdmin ? 'ADMIN 무제한 무료' : masterFreeRemaining > 0 ? `오늘 무료 패스 ${masterFreeRemaining}/${masterFreeTotal}회 남음` : `추가 저장 시 완성 후 🐚 ${MASTER_SHELL_COST}개 차감`}`}
                </div>
              </div>
              <div className="master-format-toggle">
                <button
                  type="button"
                  className={outputFormat === 'mp3' ? 'active' : ''}
                  onClick={() => setOutputFormat('mp3')}
                  disabled={fullLoading}
                >
                  {isHubAdmin ? 'MP3 320k · ∞' : masterFreeRemaining > 0 ? (isEn ? 'MP3 320k · Free' : 'MP3 320k · 무료') : `MP3 320k · 🐚 ${MASTER_SHELL_COST}`}
                </button>
                <button
                  type="button"
                  className={outputFormat === 'wav' ? 'active' : ''}
                  onClick={() => setOutputFormat('wav')}
                  disabled={fullLoading}
                >
                  {isHubAdmin ? 'WAV 24-bit · ∞' : masterFreeRemaining > 0 ? (isEn ? 'WAV 24-bit · Free' : 'WAV 24-bit · 무료') : `WAV 24-bit · 🐚 ${MASTER_SHELL_COST}`}
                </button>
              </div>
            </div>

            {fullError && <div className="deep-coach-error-box" style={{ marginTop: '8px' }}>{fullError}</div>}

            {fullLoading ? (() => {
              const fullSteps = isEn ? FULL_MASTER_STEPS_EN : FULL_MASTER_STEPS_KO;
              const loopMsgs = isEn ? FULL_MASTER_LOOP_EN : FULL_MASTER_LOOP_KO;
              const loopIdx = Math.floor(fullElapsedSec / 3) % loopMsgs.length;
              const fullPct = Math.min(94, Math.round(14 + 80 * (1 - Math.exp(-fullElapsedSec / 22))));
              const activeBannerText = fullLoadStep >= fullSteps.length - 1 ? loopMsgs[loopIdx] : fullSteps[fullLoadStep];
              return (
                <div style={{ padding: '18px 14px', borderRadius: '12px', background: 'rgba(12, 14, 18, 0.85)', border: '1px solid rgba(30,215,96,0.38)', textAlign: 'center' }}>
                  <div className="kkiri-loading-stage" style={{ width: '84px', height: '84px', marginBottom: '10px' }}>
                    <img src="/kkiri-loading.webp" alt="KKIRI" />
                  </div>
                  <div style={{ fontSize: '14.5px', fontWeight: 900, color: '#1ed760', marginBottom: '6px' }}>
                    {isEn ? 'KKIRI is precision-mastering your full track!' : 'KKIRI가 전곡을 정밀하게 마스터링하고 있어요!'}
                  </div>
                  <div style={{ display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: '8px', fontSize: '12.5px', fontWeight: 800, color: '#ffffff', minHeight: '22px', marginBottom: '10px', padding: '5px 12px', borderRadius: '999px', background: 'rgba(30, 215, 96, 0.12)', border: '1px solid rgba(30, 215, 96, 0.28)' }}>
                    <span className="deep-coach-live-spinner" aria-hidden="true" />
                    <span>{activeBannerText}</span>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', maxWidth: '380px', margin: '0 auto 5px', fontSize: '11.5px', fontWeight: 800, color: '#a1a1aa' }}>
                    <span>{isEn ? 'Full-Track Studio DSP' : '전곡 정밀 마스터링 연산'}</span>
                    <span style={{ color: '#4ade80' }}>
                      {fullPct}% · {isEn ? `Elapsed ${fmtTime(fullElapsedSec)}` : `경과 ${fmtTime(fullElapsedSec)}`}
                    </span>
                  </div>
                  <div className="loading-step-bar" style={{ margin: '0 auto 12px' }}>
                    <div
                      className="loading-step-fill"
                      style={{ width: `${fullPct}%`, transition: 'width 0.7s ease' }}
                    />
                  </div>
                  <div className="stepper-checklist" style={{ textAlign: 'left', display: 'flex', flexDirection: 'column', gap: '5px', margin: '0 auto 12px' }}>
                    {fullSteps.map((msg, idx) => {
                      const isActive = fullLoadStep === idx;
                      const isDone = fullLoadStep > idx;
                      const stepText = isActive && idx === fullSteps.length - 1 ? loopMsgs[loopIdx] : msg;
                      return (
                        <div
                          key={idx}
                          className={`stepper-item ${isActive ? 'active' : isDone ? 'done' : ''}`}
                          style={{
                            display: 'flex',
                            alignItems: 'center',
                            gap: '7px',
                            fontSize: '11.5px',
                            padding: '7px 10px',
                            borderRadius: '8px',
                            background: isActive ? 'rgba(30,215,96,0.14)' : 'rgba(255,255,255,0.03)',
                            color: isActive ? '#1ed760' : isDone ? '#d4d4d8' : '#71717a',
                            fontWeight: isActive ? 800 : 600,
                          }}
                        >
                          {isDone ? (
                            <span aria-hidden="true">✓</span>
                          ) : isActive ? (
                            <span className="deep-coach-live-spinner" style={{ width: '11px', height: '11px', borderWidth: '1.8px' }} aria-hidden="true" />
                          ) : (
                            <span aria-hidden="true">•</span>
                          )}
                          <span>{stepText}</span>
                        </div>
                      );
                    })}
                  </div>
                  <div
                    style={{
                      textAlign: 'left',
                      padding: '10px 12px',
                      borderRadius: '10px',
                      background: 'rgba(56, 189, 248, 0.09)',
                      border: '1px solid rgba(56, 189, 248, 0.28)',
                      fontSize: '11.5px',
                      color: '#bae6fd',
                      lineHeight: 1.5,
                    }}
                  >
                    <strong style={{ color: '#e0f2fe', display: 'block', marginBottom: '2px' }}>
                      {isEn
                        ? '⏳ High-precision full-track mastering takes ~20–60s'
                        : '⏳ 정밀 마스터링을 위해 약 20~60초 정도 소요돼요'}
                    </strong>
                    {isEn
                      ? `Unlike the 30s preview, KKIRI processes every sample across the full track with True-Peak safe limiting and ${outputFormat === 'wav' ? 'lossless 24-bit WAV' : '320kbps MP3'} encoding. It hasn't frozen—please keep this screen open!`
                      : `30초 미리듣기와 달리 곡 전체를 정밀 연산하고 ${outputFormat === 'wav' ? '무손실 24-bit WAV' : '320kbps MP3'}로 인코딩하느라 시간이 걸립니다. 멈춘 것이 아니니 창을 닫지 말고 잠시만 기다려 주세요!`}
                  </div>
                </div>
              );
            })() : (
              <button
                type="button"
                className="master-full-cta-btn"
                onClick={handleRequestFullMaster}
              >
                {!user ? (
                  <>
                    <span>{isEn ? 'Sign In & Save Full Track' : '로그인하고 풀버전 저장'}</span>
                    <span className="btn-shell-badge">{isEn ? '1 Free/Day' : '매일 1회 무료'}</span>
                  </>
                ) : isHubAdmin ? (
                  <>
                    <span>
                      {isEn
                        ? `Save Full ${outputFormat.toUpperCase()} Master`
                        : `풀버전 ${outputFormat.toUpperCase()} 저장`}
                    </span>
                    <span className="btn-shell-badge">ADMIN ∞</span>
                  </>
                ) : activeMasterCost === 0 ? (
                  <>
                    <span>
                      {isEn
                        ? `Save Full ${outputFormat.toUpperCase()} (Free Pass)`
                        : `풀버전 ${outputFormat.toUpperCase()} 무료 저장`}
                    </span>
                    <span className="btn-shell-badge">{isEn ? `Free ${masterFreeRemaining}/${masterFreeTotal}` : `오늘 무료 ${masterFreeRemaining}/${masterFreeTotal}`}</span>
                  </>
                ) : (
                  <>
                    <span>
                      {isEn
                        ? `Save Full ${outputFormat.toUpperCase()} Master`
                        : `풀버전 ${outputFormat.toUpperCase()} 저장`}
                    </span>
                    <span className="btn-shell-badge">🐚 {activeMasterCost}</span>
                  </>
                )}
              </button>
            )}

            {lastDownload && !fullLoading && (
              <div className="master-done-banner">
                <span>
                  {isEn ? `Master ready: ${lastDownload.name}` : `마스터링 완료 · ${lastDownload.name}`}
                </span>
                <a href={lastDownload.url} download={lastDownload.name} className="master-redownload-link">
                  {isEn ? 'Save Again' : '다시 저장'}
                </a>
              </div>
            )}

            {onOpenCoverWithTrack && !fullLoading && (
              <div className="master-cover-bridge">
                <span>
                  {isEn
                    ? 'Design a chart-ready album cover for this track?'
                    : '이 곡 사운드에 어울리는 앨범 커버까지 완성할까요?'}
                </span>
                <button
                  type="button"
                  onClick={() =>
                    onOpenCoverWithTrack({
                      fileName: file?.name || previewData?.file_name || '',
                    })
                  }
                >
                  {isEn ? 'Create Cover →' : '앨범 커버 만들기 →'}
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      <ShellConfirmModal
        isOpen={confirmOpen}
        onClose={() => setConfirmOpen(false)}
        onConfirm={executeFullMaster}
        cost={activeMasterCost}
        currentBalance={shellTokens}
        isAdmin={isHubAdmin}
        lang={lang}
        onOpenShop={onOpenShop}
        title={isEn ? 'Create Full-Track Master?' : '이 설정으로 풀버전 마스터를 만들까요?'}
        message={
          isEn
            ? `Style: ${activeStyleObj.en}${genre !== 'auto' ? ` (${activeGenreObj.en})` : ''} · Intensity: ${activeIntenObj.en} (${activeIntenObj.lufs}) · Format: ${outputFormat === 'wav' ? 'WAV 24-bit' : 'MP3 320k'}\n(${activeMasterCost === 0 ? 'Uses your free daily pass — 0 Shells spent.' : `${activeMasterCost} Shells are deducted only after the file finishes cleanly.`})`
            : `설정: ${activeStyleObj.ko}${genre !== 'auto' ? ` (${activeGenreObj.ko})` : ''} · 강도: ${activeIntenObj.ko} (${activeIntenObj.lufs}) · 포맷: ${outputFormat === 'wav' ? 'WAV 24-bit' : 'MP3 320k'}\n(${activeMasterCost === 0 ? '오늘의 무료 일일 패스가 적용되어 조개가 차감되지 않습니다.' : `완성 파일이 정상 생성된 후에만 조개 ${activeMasterCost}개가 차감됩니다.`})`
        }
        confirmLabel={
          isHubAdmin
            ? (isEn ? 'Create Master (ADMIN ∞)' : '마스터 파일 만들기 (ADMIN)')
            : activeMasterCost === 0
              ? (isEn ? 'Create with Daily Free Pass' : '오늘 무료 패스로 만들기')
              : (isEn ? `Create Master (🐚 ${activeMasterCost})` : `마스터 파일 만들기 (🐚 ${activeMasterCost}개)`)
        }
      />
    </div>
  );
}
