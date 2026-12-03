import { useState, useRef, useEffect } from 'react';
import { supabase } from '../supabaseClient';
import { API_BASE_URL, GENRE_LIST, GENRE_LIST_EN, getKeyName } from './SingleAnalyzer';
import { makePredictCacheKey, getCachedPrediction, setCachedPrediction } from '../utils/predictCache';
import ShellConfirmModal from './ShellConfirmModal';
import { localizeVocalMatchEn, localizeFeedbackItemEn } from '../utils/localizeCoachingEn';

const ALBUM_SHELL_COST = 5;

const FUN_LOADING_MESSAGES = [
  'KKIRI가 앨범 타이틀을 신중하게 선정하고 있습니다...',
  '이번 앨범의 대박곡을 고르고 있습니다...',
  'KKIRI가 헤드폰을 고쳐 쓰고 후렴구 킬링파트를 찾는 중...',
  '7만 곡 이상의 차트 데이터와 흥행 공식을 대조하고 있습니다...',
  '릴스·틱톡에서 터질 15초 숏폼 구간을 탐색하고 있습니다...',
  '보컬 존재감과 베이스 타격감이 가장 좋은 곡을 가려내는 중...',
  '과연 이번 앨범의 1위 메인 타이틀은 어느 곡이 차지할까요?',
];

const FUN_LOADING_MESSAGES_EN = [
  'KKIRI AI Sound Producer is screening candidates for your lead single...',
  'Weighing commercial hit potential across every demo...',
  'Checking chorus lift and 15-second viral hooks...',
  'Benchmarking audio specs against 73,975 chart tracks...',
  'Scanning groove & short-form replay magnetism...',
  'Auditioning vocal presence and low-end punch...',
  'Crowning the #1 focus track for your release...',
];

const STRATEGY_MODES = [
  {
    id: 'balanced',
    label: '종합 밸런스적 관점 추천',
    badge: '대중성 · 바이럴 · 음질 균형 정석 픽',
    desc: '장르 히트 점수(42%) + 글로벌 경쟁력(23%) + 15초 바이럴 훅(20%) + 딥러닝 음질(15%)을 균형 있게 합산해 실패 확률이 가장 낮은 정석 타이틀곡을 선정합니다.',
  },
  {
    id: 'viral',
    label: '숏폼 바이럴 관점 추천',
    badge: '릴스 · 틱톡 · 쇼츠 챌린지 타율 우선',
    desc: '15초 바이럴 훅 점수(40%) + 리듬 그루브(30%) + 후렴구 에너지 폭발력(15%)에 가중치를 집중해 숏폼 챌린지와 알고리즘 유입에 가장 유리한 곡을 뽑습니다.',
  },
  {
    id: 'global',
    label: '글로벌 차트 관점 추천',
    badge: '스포티파이 · 해외 스트리밍 시장 타겟',
    desc: '글로벌 팝 기준 경쟁력(50%) + 48kHz 딥러닝 사운드 질감(25%) + 최신 트렌드 부합도(15%)를 중심으로 해외 스트리밍 시장에서 통할 타이틀을 선정합니다.',
  },
  {
    id: 'ready',
    label: '사운드 완성도 관점 추천',
    badge: '마스터링 음질 · 즉시 발매 안정성 우선',
    desc: '청각 딥러닝 음질(38%) + 사운드 닥터 무결점 비중(32%) + 상업 음압 안정성(15%)을 최우선으로 평가해 추가 수정 비용 없이 바로 발매 가능한 곡을 고릅니다.',
  },
];

const STRATEGY_MODES_EN = [
  {
    id: 'balanced',
    label: 'Balanced Commercial Pick',
    badge: 'Mainstream · Viral · Mix Balance',
    desc: 'Combines Genre Hit (42%), Global Appeal (23%), 15s Viral Hook (20%), and 48kHz Audio Quality (15%) for the strongest overall lead single.',
  },
  {
    id: 'viral',
    label: 'Short-Form Viral Pick',
    badge: 'Reels · TikTok · Shorts Priority',
    desc: 'Focuses on 15s Viral Hook (40%), Groove Pocket (30%), and Chorus Lift (15%) to crown the best short-form challenge track.',
  },
  {
    id: 'global',
    label: 'Global Chart Pick',
    badge: 'Spotify & Worldwide Streaming Fit',
    desc: 'Weights Global Pop Competitiveness (50%), 48kHz Sonic Texture (25%), and Chart Trend Calibration (15%) for cross-border growth.',
  },
  {
    id: 'ready',
    label: 'Release-Ready Mix Pick',
    badge: 'Mastering Polish & Distribution Ready',
    desc: 'Prioritizes 48kHz Audio Fidelity (38%), Clean Mix Diagnostics (32%), and Commercial LUFS Stability (15%) for immediate rollout.',
  },
];

const SAMPLE_ALBUM_TRACKS = [
  {
    file_name: '01_Neon_Rush_(Demo_Master).wav',
    detected_genre: 'k-pop',
    genre_confidence: 94,
    prediction_tier: 2,
    dual_scores: { genre_score: 88.6, global_score: 85.2, trend_bonus: 1.8 },
    dual_brain: {
      final_hit_score: 88.6,
      left_brain_ml: { score: 89.5, global_score: 86.0 },
      right_brain_dl: { score: 84.5, comment: '상업 차트급 해상도와 단단한 로우엔드 펀치감이 확보된 트랙입니다.' },
    },
    extracted_features: {
      tempo: 126, key: 1, mode: 0, key_name: 'C# Minor', loudness: -5.8,
      danceability: 0.84, energy: 0.89, valence: 0.74, acousticness: 0.08, speechiness: 0.11, liveness: 0.14,
    },
    timeline: [
      { name: 'Intro', energy: 52, loudness: -8.9 },
      { name: 'Verse', energy: 66, loudness: -7.6 },
      { name: 'Chorus', energy: 94, loudness: -5.2 },
      { name: 'Outro', energy: 74, loudness: -6.8 },
    ],
    viral_hook: { label: '0:48 ~ 1:03', start_sec: 48, viral_score: 95 },
    similar_tracks: [
      { title: 'Supernova', artist: 'aespa', genre: 'K-POP', similarity: 89.4 },
    ],
    vocal_match: {
      tone: '트렌디한 에어리(Airy) 팔세토 & 리드미컬 팝 보컬',
      artists: 'aespa, NewJeans, Sabrina Carpenter 스타일',
    },
    feedback: [
      { status: 'good', category: '48kHz 스펙트럼 밸런스 합격' },
      { status: 'good', category: '상업 스트리밍 최적 음압(-5.8dB) 확보' },
      { status: 'good', category: 'Verse→Chorus 다이내믹 폭발력 우수' },
    ],
  },
  {
    file_name: '02_Midnight_Call_(Groove_Ver).mp3',
    detected_genre: 'pop',
    genre_confidence: 91,
    prediction_tier: 2,
    dual_scores: { genre_score: 84.2, global_score: 89.4, trend_bonus: 1.5 },
    dual_brain: {
      final_hit_score: 84.2,
      left_brain_ml: { score: 85.0, global_score: 90.2 },
      right_brain_dl: { score: 81.0, comment: '세련된 스테레오 공간감과 매끄러운 보컬 밸런스가 돋보입니다.' },
    },
    extracted_features: {
      tempo: 114, key: 5, mode: 0, key_name: 'F Minor', loudness: -6.6,
      danceability: 0.81, energy: 0.78, valence: 0.62, acousticness: 0.14, speechiness: 0.08, liveness: 0.12,
    },
    timeline: [
      { name: 'Intro', energy: 48, loudness: -9.2 },
      { name: 'Verse', energy: 64, loudness: -7.8 },
      { name: 'Chorus', energy: 84, loudness: -6.1 },
      { name: 'Outro', energy: 68, loudness: -7.5 },
    ],
    viral_hook: { label: '0:52 ~ 1:07', start_sec: 52, viral_score: 89 },
    similar_tracks: [
      { title: 'Blinding Lights', artist: 'The Weeknd', genre: 'POP', similarity: 88.1 },
    ],
    vocal_match: {
      tone: '그루비한 싱잉랩 & 로우·미드 펀치 보컬',
      artists: 'The Weeknd, 정국(Jung Kook), Dua Lipa 스타일',
    },
    feedback: [
      { status: 'good', category: '글로벌 팝 스트리밍 표준 스펙 부합' },
      { status: 'good', category: '상업 마스터링 음압(-6.6dB) 안정권' },
      { status: 'warning', category: '후렴 스테레오 폭 소폭 확장 여지' },
    ],
  },
  {
    file_name: '03_TikTok_Bounce_Challenge.mp3',
    detected_genre: 'hip-hop',
    genre_confidence: 89,
    prediction_tier: 2,
    dual_scores: { genre_score: 81.5, global_score: 79.8, trend_bonus: 1.2 },
    dual_brain: {
      final_hit_score: 81.5,
      left_brain_ml: { score: 82.8, global_score: 80.5 },
      right_brain_dl: { score: 76.5, comment: '중독성 강한 808 바운스를 갖췄으나 초저역 부밍 정리가 권장됩니다.' },
    },
    extracted_features: {
      tempo: 102, key: 7, mode: 1, key_name: 'G Major', loudness: -6.9,
      danceability: 0.92, energy: 0.83, valence: 0.81, acousticness: 0.05, speechiness: 0.19, liveness: 0.16,
    },
    timeline: [
      { name: 'Intro', energy: 60, loudness: -8.4 },
      { name: 'Verse', energy: 65, loudness: -7.9 },
      { name: 'Chorus', energy: 93, loudness: -5.9 },
      { name: 'Outro', energy: 70, loudness: -7.4 },
    ],
    viral_hook: { label: '0:18 ~ 0:33', start_sec: 18, viral_score: 98 },
    similar_tracks: [
      { title: 'Seven (feat. Latto)', artist: 'Jung Kook', genre: 'K-POP', similarity: 87.3 },
    ],
    vocal_match: {
      tone: '그루비한 싱잉랩(Singing-Rap) & 펀치 보컬',
      artists: '박재범(Jay Park), Drake, ZICO 스타일',
    },
    feedback: [
      { status: 'warning', category: '220Hz 중저역 부밍 다이나믹 EQ 컷 권장' },
      { status: 'good', category: '음압 및 리듬 트랜지언트 타격감 최상' },
      { status: 'good', category: '초반 30초 내 강력한 바이럴 훅 배치' },
    ],
  },
  {
    file_name: '04_Velvet_Masterpiece_(Final_Mix).wav',
    detected_genre: 'r-n-b',
    genre_confidence: 92,
    prediction_tier: 2,
    dual_scores: { genre_score: 83.4, global_score: 82.0, trend_bonus: 1.4 },
    dual_brain: {
      final_hit_score: 83.4,
      left_brain_ml: { score: 82.5, global_score: 81.0 },
      right_brain_dl: { score: 86.2, comment: '클린 마스터 완성도가 후보곡 중 가장 뛰어나 즉시 발매 가능한 음질입니다.' },
    },
    extracted_features: {
      tempo: 94, key: 9, mode: 0, key_name: 'A Minor', loudness: -6.4,
      danceability: 0.75, energy: 0.73, valence: 0.54, acousticness: 0.22, speechiness: 0.09, liveness: 0.11,
    },
    timeline: [
      { name: 'Intro', energy: 45, loudness: -9.1 },
      { name: 'Verse', energy: 62, loudness: -7.6 },
      { name: 'Chorus', energy: 82, loudness: -6.0 },
      { name: 'Outro', energy: 58, loudness: -8.0 },
    ],
    viral_hook: { label: '1:02 ~ 1:17', start_sec: 62, viral_score: 84 },
    similar_tracks: [
      { title: 'LOVE DIVE', artist: 'IVE', genre: 'K-POP', similarity: 85.8 },
    ],
    vocal_match: {
      tone: '매혹적인 중저음 브레스 & 소울풀 R&B 보컬',
      artists: 'DEAN, 백예린, SZA 스타일',
    },
    feedback: [
      { status: 'good', category: '48kHz 5-Band 스펙트럼 & 스테레오 밸런스 최상' },
      { status: 'good', category: '상업 스트리밍 최적 음압(-6.4dB) & 다이내믹 확보' },
      { status: 'good', category: '기승전결 다이내믹 구성 완벽' },
    ],
  },
  {
    file_name: '05_Starlight_Acoustic_(Rough_Demo).mp3',
    detected_genre: 'indie',
    genre_confidence: 88,
    prediction_tier: 1,
    dual_scores: { genre_score: 64.8, global_score: 59.2, trend_bonus: -0.8 },
    dual_brain: {
      final_hit_score: 64.8,
      left_brain_ml: { score: 66.0, global_score: 60.0 },
      right_brain_dl: { score: 59.5, comment: '감성적인 코드 진행이 좋으나 데모 단계의 낮은 음압 보강이 필요합니다.' },
    },
    extracted_features: {
      tempo: 88, key: 0, mode: 1, key_name: 'C Major', loudness: -10.8,
      danceability: 0.54, energy: 0.48, valence: 0.42, acousticness: 0.68, speechiness: 0.05, liveness: 0.18,
    },
    timeline: [
      { name: 'Intro', energy: 34, loudness: -13.2 },
      { name: 'Verse', energy: 46, loudness: -11.5 },
      { name: 'Chorus', energy: 62, loudness: -9.8 },
      { name: 'Outro', energy: 40, loudness: -12.4 },
    ],
    viral_hook: { label: '1:12 ~ 1:27', start_sec: 72, viral_score: 71 },
    similar_tracks: [
      { title: '밤양갱', artist: '비비(BIBI)', genre: 'INDIE', similarity: 83.2 },
    ],
    vocal_match: {
      tone: '담백한 중저음 브레스 & 감성 인디 보컬',
      artists: '아이유(IU), 10CM, 폴킴 스타일',
    },
    feedback: [
      { status: 'warning', category: '마스터링 음압 부족(-10.8dB) 보강 권장' },
      { status: 'warning', category: '보컬 전면 존재감(Presence) 부스트 필요' },
      { status: 'good', category: '어쿠스틱 배음 및 감성 무드 우수' },
    ],
  },
];

// 곡 하나에 대해 4가지 전략별 점수 및 세부 지표를 계산하는 함수
function evaluateTrackForStrategies(track) {
  const genreScore = Number(track.dual_scores?.title_genre_score ?? track.dual_scores?.genre_score ?? track.dual_brain?.final_hit_score ?? 70);
  const globalScore = Number(track.dual_scores?.title_global_score ?? track.dual_scores?.global_score ?? genreScore);
  const dlScore = Number(track.dual_brain?.right_brain_dl?.score ?? 72);
  const trendBonus = Number(track.dual_scores?.trend_bonus ?? 0);
  const viralScore = Number(track.viral_hook?.viral_score ?? 75);

  const feats = track.extracted_features || {};
  const groovePct = Math.round((feats.danceability ?? 0.65) * 100);
  const energyPct = Math.round((feats.energy ?? 0.7) * 100);
  const valencePct = Math.round((feats.valence ?? 0.55) * 100);
  const acousticPct = Math.round((feats.acousticness ?? 0.2) * 100);
  const loudness = Number(feats.loudness ?? -8.0);
  const tempo = Math.round(feats.tempo ?? 118);
  const keyName = feats.key_name || getKeyName(feats.key ?? 0, feats.mode ?? 1);

  const tl = track.timeline || [];
  const verseE = tl[1]?.energy ?? 60;
  const chorusE = tl[2]?.energy ?? 78;
  const chorusJump = Math.max(0, chorusE - verseE);
  const chorusJumpScore = Math.min(98, 55 + chorusJump * 1.6);

  const feedbacks = track.feedback || [];
  const goodCount = feedbacks.filter((f) => f.status === 'good').length;
  const totalFb = Math.max(1, feedbacks.length);
  const soundDoctorReadyScore = Math.round((goodCount / totalFb) * 100);

  // 상업 음압(-5.5 ~ -8.5dB) 근접도 점수
  const loudDist = Math.abs(loudness - (-6.8));
  const loudnessReadyScore = Math.max(40, Math.min(98, Math.round(98 - loudDist * 7.5)));
  const trendScore = Math.max(50, Math.min(98, Math.round(78 + trendBonus * 8)));

  const strategyScores = {
    balanced: Number((genreScore * 0.42 + globalScore * 0.23 + viralScore * 0.20 + dlScore * 0.15).toFixed(1)),
    viral: Number((viralScore * 0.42 + groovePct * 0.28 + chorusJumpScore * 0.15 + genreScore * 0.15).toFixed(1)),
    global: Number((globalScore * 0.52 + dlScore * 0.23 + trendScore * 0.15 + genreScore * 0.10).toFixed(1)),
    ready: Number((dlScore * 0.38 + soundDoctorReadyScore * 0.32 + loudnessReadyScore * 0.15 + genreScore * 0.15).toFixed(1)),
  };

  return {
    raw: track,
    fileName: track.file_name || 'Untitled Track',
    cleanName: (track.file_name || 'Untitled Track').replace(/\.[^/.]+$/, ''),
    genre: (track.detected_genre || track.genre || 'pop').toUpperCase(),
    genreScore,
    globalScore,
    dlScore,
    viralScore,
     viralLabel: track.viral_hook?.label || '0:45 ~ 1:00',
     viralStartSec: track.viral_hook?.start_sec ?? 45,
    groovePct,
    energyPct,
    valencePct,
    acousticPct,
    loudness,
    tempo,
    keyName,
    verseE,
    chorusE,
    chorusJump,
    goodCount,
    totalFb,
    soundDoctorReadyScore,
    strategyScores,
  };
}

// 1위 타이틀곡에 대해 6가지 다각도 입체 선정 이유 생성
function buildRichReasons(winner, allEvaluated, mode, isEn = false) {
  const others = allEvaluated.filter((t) => t.fileName !== winner.fileName);
  const avg = (fn) =>
    others.length > 0
      ? others.reduce((acc, cur) => acc + fn(cur), 0) / others.length
      : fn(winner);

  const avgGenre = avg((t) => t.genreScore);
  const avgGlobal = avg((t) => t.globalScore);
  const avgViral = avg((t) => t.viralScore);
  const avgGroove = avg((t) => t.groovePct);
  const avgDl = avg((t) => t.dlScore);

  const genreDiff = (winner.genreScore - avgGenre).toFixed(1);
  const globalDiff = (winner.globalScore - avgGlobal).toFixed(1);
  const viralDiff = Math.round(winner.viralScore - avgViral);
  const grooveDiff = Math.round(winner.groovePct - avgGroove);
  const dlDiff = (winner.dlScore - avgDl).toFixed(1);

  const simTop = winner.raw.similar_tracks?.[0];
  const vocalMatch = isEn ? localizeVocalMatchEn(winner.raw.vocal_match, winner.raw) : winner.raw.vocal_match;

  const reasons = [];

  if (isEn) {
    if (mode === 'viral') {
      reasons.push({
        tag: '#1 Short-Form Hook',
        title: `15s Viral Score ${winner.viralScore} (${viralDiff >= 0 ? `+${viralDiff}` : viralDiff} vs. album avg)`,
        desc: `Highlight rhythm groove (${winner.groovePct}% in ${winner.viralLabel}) leads the tracklist by ${grooveDiff >= 0 ? `+${grooveDiff}%p` : `${grooveDiff}%p`}, maximizing 3-second Reels & TikTok scroll-stopping power.`,
      });
    } else if (mode === 'global') {
      reasons.push({
        tag: '#1 Global Chart Fit',
        title: `Global Pop Index ${winner.globalScore} (${Number(globalDiff) >= 0 ? `+${globalDiff}` : globalDiff} vs. avg)`,
        desc: `Beyond domestic genre appeal (${winner.genreScore}), this demo scores highest when benchmarked against worldwide streaming POP chart percentiles.`,
      });
    } else if (mode === 'ready') {
      reasons.push({
        tag: '#1 Mastering Readiness',
        title: `48kHz Audio Score ${winner.dlScore} · Sound Doctor ${winner.goodCount}/${winner.totalFb} Checks Passed`,
        desc: `Sits ${Number(dlDiff) >= 0 ? `+${dlDiff}` : dlDiff} pts ahead of the album average with commercial loudness (${winner.loudness}dB), carrying minimal mix revision risk.`,
      });
    } else {
      reasons.push({
        tag: '#1 Overall Commercial Lead',
        title: `Genre Hit ${winner.genreScore} · Global ${winner.globalScore} (${Number(genreDiff) >= 0 ? `+${genreDiff}` : genreDiff} vs. avg)`,
        desc: `Across all ${allEvaluated.length} candidates, this track achieves the highest combined score from 73,975 chart models and 48kHz deep audio evaluation.`,
      });
    }

    if (winner.chorusJump >= 15) {
      reasons.push({
        tag: 'Chorus Drop Impact',
        title: `Verse (${winner.verseE}%) → Chorus (${winner.chorusE}%) +${winner.chorusJump}%p Lift`,
        desc: `Tension builds cleanly through the verse and explodes at the hook, leaving the strongest first-listen melodic impression on the project.`,
      });
    } else {
      reasons.push({
        tag: 'High-Density Drive',
        title: `Chorus Energy ${winner.chorusE}% · Rhythm Groove ${winner.groovePct}% Full Drive`,
        desc: `Maintains cohesive streaming energy (${winner.energyPct}%) from top to bottom without dynamic sag.`,
      });
    }

    reasons.push({
      tag: 'Killing-Part Timing',
      title: `${winner.viralLabel} Viral Index ${winner.viralScore} (${winner.viralStartSec <= 60 ? 'Hooks within 60s' : 'Mid-track climax surge'})`,
      desc: winner.viralStartSec <= 60
        ? 'Lands the main hook inside the critical first minute where listener skip risk is highest, anchoring completion rate.'
        : 'Delivering a peak 15-second climax after the buildup makes it ideal for highlight medleys and short-form teasers.',
    });

    reasons.push({
      tag: 'Mix & Loudness Balance',
      title: `Loudness ${winner.loudness}dB · 48kHz Neural Fidelity ${winner.dlScore}`,
      desc: 'Vocal presence and spectral balance hold up cleanly against commercial playlist rotations without losing punch.',
    });

    if (simTop) {
      reasons.push({
        tag: 'Chart Reference Lineage',
        title: `Matches "${simTop.title} - ${simTop.artist}" (${simTop.similarity}% Sonic DNA)`,
        desc: `Tempo (${winner.tempo} BPM), loudness (${winner.loudness}dB), and energy (${winner.energyPct}%) align closely with a proven commercial hit.`,
      });
    }

    reasons.push({
      tag: 'Album Identity & Vocal',
      title: `${winner.tempo} BPM · ${winner.keyName} · ${vocalMatch?.tone || 'Lead Commercial Vocal Match'}`,
      desc: `Carries a distinct sonic palette (${winner.genre}, ${winner.valencePct}% mood brightness) suited for ${vocalMatch?.artists || 'modern chart vocal'} delivery.`,
    });

    return reasons;
  }

  // 1. 전략 핵심 지표 우위
  if (mode === 'viral') {
    reasons.push({
      tag: '숏폼 킬링파트 1위',
      title: `15초 바이럴 타율 ${winner.viralScore}점 (수록곡 평균 대비 ${viralDiff >= 0 ? `+${viralDiff}` : viralDiff}점)`,
      desc: `하이라이트 구간(${winner.viralLabel})의 리듬 바운스(${winner.groovePct}%)가 다른 후보곡 평균보다 ${grooveDiff >= 0 ? `+${grooveDiff}%p` : `${grooveDiff}%p`} 앞서며, 릴스·틱톡·쇼츠 초반 3초 후킹에 가장 유리한 구조를 갖췄습니다.`,
    });
  } else if (mode === 'global') {
    reasons.push({
      tag: '글로벌 차트 확장성 1위',
      title: `글로벌 팝 기준 ${winner.globalScore}점 (수록곡 평균 대비 ${globalDiff >= 0 ? `+${globalDiff}` : globalDiff}점)`,
      desc: `단순 국내 장르 내 경쟁력(${winner.genreScore}점)을 넘어, 글로벌 스트리밍 표준('POP' 차트 백분위) 대조 시 가장 높은 해외 리스너 소구력을 보여줍니다.`,
    });
  } else if (mode === 'ready') {
    reasons.push({
      tag: '상업 마스터링 완성도 1위',
      title: `48kHz 딥러닝 음질 ${winner.dlScore}점 · 사운드 닥터 ${winner.goodCount}/${winner.totalFb} 항목 합격`,
      desc: `후보곡 평균 음질보다 ${dlDiff >= 0 ? `+${dlDiff}` : dlDiff}점 높고 평균 음압(${winner.loudness}dB)이 상업 발매 기준에 가장 근접해, 추가 믹싱·마스터링 리스크가 가장 적습니다.`,
    });
  } else {
    reasons.push({
      tag: '차트 흥행 지수 압도적 우위',
      title: `장르 히트 ${winner.genreScore}점 · 글로벌 ${winner.globalScore}점 (평균 대비 ${genreDiff >= 0 ? `+${genreDiff}` : genreDiff}점)`,
      desc: `이번 앨범 후보 ${allEvaluated.length}곡 중 좌뇌(7만 곡 차트 데이터)와 우뇌(48kHz 오디오 딥러닝) 통합 점수가 가장 높아, 타이틀곡으로 내세웠을 때 대중성 타율이 가장 확실합니다.`,
    });
  }

  // 2. 기승전결 & 후렴 폭발력
  if (winner.chorusJump >= 15) {
    reasons.push({
      tag: '기승전결 카타르시스',
      title: `Verse(${winner.verseE}%) → Chorus(${winner.chorusE}%) 에너지 상승폭 +${winner.chorusJump}%p`,
      desc: `벌스에서 에너지를 응축했다가 메인 후렴구에서 폭발시키는 다이내믹 낙차가 뚜렷해, 첫 청취 시 후렴 멜로디가 각인되는 힘이 후보곡 중 가장 강합니다.`,
    });
  } else {
    reasons.push({
      tag: '고밀도 에너지 유지력',
      title: `후렴구 에너지 ${winner.chorusE}% · 리듬 그루브 ${winner.groovePct}% 풀스케일 드라이브`,
      desc: `곡 초반부터 후렴까지 에너지 밀도(${winner.energyPct}%)가 처지지 않고 일관되게 밀어붙이는 현대적 스트리밍 차트 문법을 충실히 따르고 있습니다.`,
    });
  }

  // 3. 숏폼 & 킬링파트 타이밍 분석
  reasons.push({
    tag: '킬링파트 타이밍 & 바이럴',
    title: `${winner.viralLabel} 구간 바이럴 지수 ${winner.viralScore}점 (${winner.viralStartSec <= 60 ? '초반 1분 내 핵심 훅 진입' : '중반부 하이라이트 폭발'})`,
    desc: `${winner.viralStartSec <= 60 ? '스트리밍 이탈이 가장 많은 초반 1분 이내에 핵심 킬링파트가 등장해 완청률(Retention)을 강하게 붙잡아 줍니다.' : '빌드업 이후 터지는 15초 하이라이트 구간의 중독성이 뚜렷해 하이라이트 메들리 및 숏폼 티저에 최적입니다.'}`,
  });

  // 4. 엔지니어링 & 음압 경쟁력
  reasons.push({
    tag: '사운드 밸런스 & 음압',
    title: `평균 음압 ${winner.loudness}dB · 48kHz 청각 신경망 ${winner.dlScore}점`,
    desc: `${winner.raw.dual_brain?.right_brain_dl?.comment || '보컬 존재감과 주파수 밸런스가 안정적이어서 플레이리스트 연속 재생 시 다른 상업 곡들에 밀리지 않는 존재감을 발휘합니다.'}`,
  });

  // 5. 레퍼런스 계보 & 시장 검증
  if (simTop) {
    reasons.push({
      tag: '흥행 레퍼런스 계보',
      title: `실제 히트곡 「${simTop.title} - ${simTop.artist}」과 사운드 DNA ${simTop.similarity}% 일치`,
      desc: `템포(${winner.tempo} BPM), 음압(${winner.loudness}dB), 에너지(${winner.energyPct}%)의 물리적 배합이 이미 차트에서 검증된 메가 히트곡의 성공 공식을 따르고 있습니다.`,
    });
  }

  // 6. 앨범 대표성 & 보컬 시너지
  reasons.push({
    tag: '앨범 아이덴티티 & 보컬',
    title: `${winner.tempo} BPM · ${winner.keyName} · ${vocalMatch?.tone || '트렌디 리드 보컬 매칭'}`,
    desc: `수록곡 전체의 무드를 리드할 수 있는 선명한 색채(${winner.genre}, 밝기 ${winner.valencePct}%)를 지녔으며, ${vocalMatch?.artists || '메인 보컬'} 톤의 매력을 가장 입체적으로 보여줄 수 있는 트랙입니다.`,
  });

  return reasons;
}

// 순위별 앨범 내 포지션(역할) 자동 배정
function assignAlbumRole(track, rank, winner, isEn = false) {
  if (isEn) {
    if (rank === 0) {
      return {
        roleBadge: 'Main Title',
        roleColor: '#1ed760',
        roleReason: 'Undisputed #1 focus single to drive chart performance and album buzz.',
      };
    }
    if (rank === 1) {
      const moodDiff = Math.abs(track.valencePct - winner.valencePct);
      return {
        roleBadge: 'Pre-Release · Sub Title',
        roleColor: '#38bdf8',
        roleReason:
          moodDiff >= 15
            ? `Offers contrasting mood (${track.valencePct}% vs. ${winner.valencePct}% brightness)—ideal as a pre-release or double title.`
            : `Near-title hit potential (${track.genreScore} score), perfect for a follow-up single or pre-release drop.`,
      };
    }
    if (track.viralScore >= 88 || track.groovePct >= 80) {
      return {
        roleBadge: 'Viral B-Side',
        roleColor: '#a855f7',
        roleReason: `High 15s viral score (${track.viralScore}) & groove (${track.groovePct}%) built for short-form dance challenges and sleeper hits.`,
      };
    }
    if (track.acousticPct >= 40 || track.valencePct <= 48) {
      return {
        roleBadge: 'Mood Maker',
        roleColor: '#fbbf24',
        roleReason: `Deep emotional texture (brightness ${track.valencePct}%, acoustic ${track.acousticPct}%) anchoring the album's mid-to-late narrative.`,
      };
    }
    if (track.soundDoctorReadyScore < 50 || track.loudness < -10.0) {
      return {
        roleBadge: 'Needs Polish',
        roleColor: '#f87171',
        roleReason: `Strong melodic raw material that will shine once loudness (${track.loudness}dB) and mix balance are tightened.`,
      };
    }
    return {
      roleBadge: 'Album Core',
      roleColor: '#60a5fa',
      roleReason: `Solid energy (${track.energyPct}%) and ${track.tempo} BPM drive supporting the core pacing of the release.`,
    };
  }

  if (rank === 0) {
    return {
      roleBadge: '메인 타이틀 (Main Title)',
      roleColor: '#1ed760',
      roleReason: '앨범의 대중적 화제성과 차트 성적을 견인할 부동의 1순위 타이틀 트랙',
    };
  }
  if (rank === 1) {
    const moodDiff = Math.abs(track.valencePct - winner.valencePct);
    return {
      roleBadge: '선공개 · 더블 타이틀 (Sub Title)',
      roleColor: '#38bdf8',
      roleReason:
        moodDiff >= 15
          ? `메인 타이틀과 상반된 무드(밝기 ${track.valencePct}% vs ${winner.valencePct}%)로 앨범의 스펙트럼을 넓혀줄 최적의 더블 타이틀/선공개곡`
          : `메인 타이틀 못지않은 히트 포텐셜(${track.genreScore}점)로 컴백 후속 활동이나 선공개 싱글에 적합한 트랙`,
    };
  }
  if (track.viralScore >= 88 || track.groovePct >= 80) {
    return {
      roleBadge: '숏폼·릴스 공략 트랙 (Viral B-Side)',
      roleColor: '#a855f7',
      roleReason: `15초 바이럴 점수(${track.viralScore}점)와 그루브(${track.groovePct}%)가 뛰어나 댄스 챌린지·수록곡 역주행을 노릴 수 있는 히든 카드`,
    };
  }
  if (track.acousticPct >= 40 || track.valencePct <= 48) {
    return {
      roleBadge: '앨범 무드·감성 트랙 (Mood Maker)',
      roleColor: '#fbbf24',
      roleReason: `깊이 있는 감성(밝기 ${track.valencePct}%, 어쿠스틱 ${track.acousticPct}%)으로 앨범 중후반부의 몰입도와 서사를 완성하는 수록곡`,
    };
  }
  if (track.soundDoctorReadyScore < 50 || track.loudness < -10.0) {
    return {
      roleBadge: '리빌딩 후 수록 권장 (Needs Polish)',
      roleColor: '#f87171',
      roleReason: `멜로디·아이디어 원석은 좋으나 음압(${track.loudness}dB) 및 믹싱 밸런스 보강 후 수록할 때 가치가 살아나는 트랙`,
    };
  }
  return {
    roleBadge: '퍼포먼스·에너지 수록곡 (Album Core)',
    roleColor: '#60a5fa',
    roleReason: `탄탄한 에너지(${track.energyPct}%)와 ${track.tempo} BPM 템포감으로 앨범의 허리를 받쳐주는 핵심 수록곡`,
  };
}

export default function TitleSelector({
  lang = 'ko',
  user = null,
  shellTokens = 0,
  onConsumeShells,
  onSyncShellTokens = null,
  onOpenAuth,
  onOpenShop = null,
}) {
  const isEn = lang === 'en';
  const funMessages = isEn ? FUN_LOADING_MESSAGES_EN : FUN_LOADING_MESSAGES;
  const strategyModes = isEn ? STRATEGY_MODES_EN : STRATEGY_MODES;
  const activeGenres = isEn ? GENRE_LIST_EN : GENRE_LIST;

  const [files, setFiles] = useState([]);
  const [genre, setGenre] = useState('auto');
  const [explicit, setExplicit] = useState(0);
  const [dragActive, setDragActive] = useState(false);

  const [analyzing, setAnalyzing] = useState(false);
  const [progressIdx, setProgressIdx] = useState(0);
  const [currentTrackName, setCurrentTrackName] = useState('');
  const [rawResults, setRawResults] = useState([]);
  const [funMsgIdx, setFunMsgIdx] = useState(0);
  const [showSlowNotice, setShowSlowNotice] = useState(false);
  const [shellError, setShellError] = useState('');
  const [showShellConfirm, setShowShellConfirm] = useState(false);

  const [strategyMode, setStrategyMode] = useState('balanced');
  const [expandedTrack, setExpandedTrack] = useState(null);

  const fileInputRef = useRef(null);

  useEffect(() => {
    if (!analyzing) {
      setShowSlowNotice(false);
      return;
    }
    const slowTimer = setTimeout(() => setShowSlowNotice(true), 4000);
    const timer = setInterval(() => {
      setFunMsgIdx((prev) => (prev + 1) % FUN_LOADING_MESSAGES.length);
    }, 2400);
    return () => {
      clearTimeout(slowTimer);
      clearInterval(timer);
    };
  }, [analyzing]);

  const handleAddFiles = (fileList) => {
    if (!fileList || fileList.length === 0) return;
    const incoming = Array.from(fileList).filter((f) =>
      /\.(mp3|wav|m4a|flac|ogg)$/i.test(f.name) || f.type.startsWith('audio/')
    );
    if (incoming.length === 0) {
      alert(
        isEn
          ? 'Only audio files (.mp3, .wav, .m4a, .flac) can be added.'
          : '오디오 파일(.mp3, .wav, .m4a, .flac)만 추가할 수 있습니다.'
      );
      return;
    }
    setFiles((prev) => {
      const existingNames = new Set(prev.map((p) => p.name));
      const deduped = incoming.filter((f) => !existingNames.has(f.name));
      const merged = [...prev, ...deduped];
      if (merged.length > 10) {
        alert(
          isEn
            ? 'You can compare up to 10 tracks per session.'
            : '한 번에 최대 10곡까지 비교·선정할 수 있습니다.'
        );
        return merged.slice(0, 10);
      }
      return merged;
    });
  };

  const removeFile = (name) => {
    setFiles((prev) => prev.filter((f) => f.name !== name));
  };

  const handleRequestBatchAnalysis = () => {
    if (files.length < 2) {
      alert(
        isEn
          ? 'Please drop at least 2 tracks to run a multi-track title comparison!'
          : '타이틀곡 선정을 위해 최소 2곡 이상의 음원 파일을 올려주세요!'
      );
      return;
    }
    if (!user) {
      setShellError(
        isEn
          ? `Sign in to run Album Multi-Track Screening (${ALBUM_SHELL_COST} 🐚 Shells per run · Welcome 3 Shells + 1 daily per track analysis!).`
          : `앨범 다중 분석은 로그인 후 이용할 수 있어요. (가입 시 웰컴 조개 3개 + 매일 1곡 분석 시 +1개 선물!)`
      );
      onOpenAuth?.();
      return;
    }
    if (Number(shellTokens) < ALBUM_SHELL_COST) {
      setShellError(
        isEn
          ? `Not enough 🐚 Shells (${shellTokens}/${ALBUM_SHELL_COST} · Analyze 1 track daily for +1 Shell)`
          : `🐚 조개가 부족해요! (현재 ${shellTokens}개 / 필요 ${ALBUM_SHELL_COST}개 · 매일 1곡 분석 시 +1개 선물)`
      );
      onOpenShop?.({
        requiredShells: ALBUM_SHELL_COST,
        featureName: isEn ? 'Multi-Track Title Picker' : '타이틀곡 선정',
      });
      return;
    }
    setShellError('');
    setShowShellConfirm(true);
  };

  const handleStartBatchAnalysis = async () => {
    if (analyzing) return;
    setShowShellConfirm(false);
    setAnalyzing(true);
    setRawResults([]);
    setShellError('');
    const collected = [];

    try {
      const { data: sessionData } = supabase ? await supabase.auth.getSession() : { data: null };
      const accessToken = sessionData?.session?.access_token || '';
      if (!accessToken) {
        onOpenAuth?.();
        throw new Error(isEn ? 'Session expired. Please sign in again.' : '로그인 세션이 만료되었습니다. 다시 로그인해 주세요.');
      }

      const verifyRes = await fetch(`${API_BASE_URL}/api/verify-title-shells`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${accessToken}` },
      });
      if (verifyRes.status === 401 || verifyRes.status === 402) {
        const vData = await verifyRes.json().catch(() => ({}));
        throw new Error(vData?.detail || (isEn ? 'Shell verification failed.' : '조개 잔액 검증에 실패했습니다.'));
      }

      for (let i = 0; i < files.length; i++) {
        const f = files[i];
        setProgressIdx(i + 1);
        setCurrentTrackName(f.name);

        const cacheKey = makePredictCacheKey(f, genre, explicit);
        let data = getCachedPrediction(cacheKey);
        if (!data) {
          const formData = new FormData();
          formData.append('file', f);
          formData.append('genre', genre);
          formData.append('explicit', explicit);

          const res = await fetch(`${API_BASE_URL}/api/predict`, {
            method: 'POST',
            body: formData,
          });
          data = await res.json();
          if (data && data.status === 'success') {
            setCachedPrediction(cacheKey, data);
          }
        }
        if (data && data.status === 'success') {
          collected.push(data);
        } else {
          throw new Error(data?.detail || `${f.name} analysis failed`);
        }
      }

      const consumeRes = await fetch(`${API_BASE_URL}/api/consume-title-shells`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${accessToken}` },
      });
      if (consumeRes.ok) {
        const cData = await consumeRes.json().catch(() => ({}));
        if (cData.tokens_remaining !== undefined && cData.tokens_remaining !== null) {
          onSyncShellTokens?.(cData.tokens_remaining);
        }
      } else if (consumeRes.status === 404) {
        const spent = await onConsumeShells?.(ALBUM_SHELL_COST);
        if (spent === false) {
          throw new Error(isEn ? 'Failed to deduct shells. Please check your balance.' : '조개 차감에 실패했어요. 보유 조개를 확인해 주세요.');
        }
      } else {
        const cData = await consumeRes.json().catch(() => ({}));
        throw new Error(cData?.detail || (isEn ? 'Failed to deduct shells. Please check your balance.' : '조개 차감에 실패했어요. 보유 조개를 확인해 주세요.'));
      }
      setRawResults(collected);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (err) {
      alert(
        isEn
          ? `Analysis failed: ${err.message || 'Server connection error'}`
          : `분석 중 오류가 발생했습니다: ${err.message || '서버 연결 오류'}`
      );
    } finally {
      setAnalyzing(false);
    }
  };

  const handleLoadSampleAlbum = () => {
    setRawResults(SAMPLE_ALBUM_TRACKS);
    setStrategyMode('balanced');
    setExpandedTrack(null);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  // 현재 전략 모드에 맞춰 평가 및 순위 정렬
  const evaluatedList = rawResults.map(evaluateTrackForStrategies);
  const rankedList = [...evaluatedList].sort(
    (a, b) => b.strategyScores[strategyMode] - a.strategyScores[strategyMode]
  );

  const winner = rankedList[0] || null;
  const runnerUp = rankedList[1] || null;
  const activeStrategyInfo = strategyModes.find((m) => m.id === strategyMode) || strategyModes[0];
  const winnerReasons = winner ? buildRichReasons(winner, rankedList, strategyMode, isEn) : [];

  // 추천 트랙리스트 배치
  const buildRecommendedTracklist = (tracks) => {
    if (tracks.length <= 2) return tracks;
    const mainTitle = tracks[0];
    const subTitle = tracks[1];
    const rest = tracks.slice(2);
    const sortedRest = [...rest].sort((a, b) => (a.acousticPct - b.acousticPct) || (b.energyPct - a.energyPct));
    const finale = sortedRest.pop();
    return [subTitle, mainTitle, ...sortedRest, finale].filter(Boolean);
  };

  // =====================================================================
  // 1. 분석 진행 중 화면 (실시간 순차 큐 표시)
  // =====================================================================
  if (analyzing) {
    const pct = Math.round((progressIdx / Math.max(1, files.length)) * 100);
    const currentLeader =
      rawResults.length > 0
        ? [...rawResults].sort(
            (a, b) =>
              (b.dual_scores?.title_genre_score ?? b.dual_scores?.genre_score ?? 0) -
              (a.dual_scores?.title_genre_score ?? a.dual_scores?.genre_score ?? 0)
          )[0]
        : null;

    return (
      <div className="app-stage-container">
        <div className="glass-panel loading-studio-card" style={{ padding: '28px 20px' }}>
          <div className="ai-pulse-orb">
            <div className="kkiri-holo-avatar lg">
              <img src="/icon-192.png" alt="KKIRI" />
            </div>
          </div>
          <div style={{ fontSize: '12px', color: '#1ed760', fontWeight: 800, marginBottom: '6px' }}>
            {isEn
              ? `TITLE TRACK SCREENING (Track ${progressIdx} / ${files.length})`
              : `TITLE TRACK SCREENING (${progressIdx} / ${files.length}곡 진행 중)`}
          </div>

          {/* 롤링되는 재밌는 메인 문구 */}
          <h3
            style={{
              fontSize: '19px',
              fontWeight: 900,
              color: '#ffffff',
              marginBottom: '8px',
              lineHeight: 1.35,
              minHeight: '28px',
            }}
          >
            {funMessages[funMsgIdx]}
          </h3>

          {/* 현재 듣고 있는 곡 표시 */}
          <div
            style={{
              display: 'inline-block',
              fontSize: '12.5px',
              color: '#e9d5ff',
              background: 'rgba(139, 92, 246, 0.16)',
              border: '1px solid rgba(139, 92, 246, 0.4)',
              padding: '5px 13px',
              borderRadius: '999px',
              fontWeight: 700,
              marginBottom: '16px',
            }}
          >
            {isEn ? `Auditioning: '${currentTrackName}'` : `현재 청취 중: ‘${currentTrackName}’`}
          </div>

          <div className="bar-track" style={{ height: '10px', marginBottom: '16px' }}>
            <div
              className="bar-fill"
              style={{
                width: `${pct}%`,
                background: 'linear-gradient(90deg, #1ed760, #38bdf8, #8b5cf6)',
                transition: 'width 0.35s ease',
              }}
            />
          </div>

          {showSlowNotice && (
            <div
              style={{
                marginBottom: '14px',
                padding: '10px 14px',
                borderRadius: '10px',
                background: 'rgba(56, 189, 248, 0.1)',
                border: '1px solid rgba(56, 189, 248, 0.28)',
                fontSize: '12.5px',
                color: '#bae6fd',
                lineHeight: 1.5,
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
                {isEn ? '(Next tracks process much faster!)' : '(다음 곡부터는 훨씬 빨라집니다!)'}
              </span>
            </div>
          )}

          {/* 실시간 잠정 1위 중계 배너 */}
          {currentLeader && (
            <div
              style={{
                background: 'rgba(30, 215, 96, 0.1)',
                border: '1px solid rgba(30, 215, 96, 0.35)',
                borderRadius: '10px',
                padding: '9px 12px',
                marginBottom: '12px',
                fontSize: '12px',
                color: '#d4d4d8',
              }}
            >
              <strong>{isEn ? 'Current Front-Runner:' : '현재 잠정 1위 선두:'}</strong>{' '}
              <span style={{ color: '#1ed760', fontWeight: 800 }}>{currentLeader.file_name}</span>{' '}
              ({currentLeader.dual_scores?.title_genre_score ?? currentLeader.dual_scores?.genre_score}{isEn ? ' pts' : '점'})
            </div>
          )}

          {rawResults.length > 0 && (
            <div style={{ textAlign: 'left', marginTop: '10px' }}>
              <div style={{ fontSize: '11.5px', color: '#a1a1aa', fontWeight: 700, marginBottom: '8px' }}>
                {isEn ? `✓ Completed Demos (${rawResults.length})` : `✓ 분석 완료된 후보곡 (${rawResults.length}곡)`}
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                {rawResults.map((r, i) => (
                  <div
                    key={i}
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      gap: '12px',
                      padding: '8px 12px',
                      borderRadius: '8px',
                      background: 'rgba(255,255,255,0.04)',
                      fontSize: '12px',
                    }}
                  >
                    <span
                      style={{
                        color: '#e4e4e7',
                        fontWeight: 600,
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      {r.file_name}
                    </span>
                    <strong style={{ color: '#1ed760', flexShrink: 0 }}>
                      {isEn
                        ? `Genre ${r.dual_scores?.title_genre_score ?? r.dual_scores?.genre_score} · Global ${r.dual_scores?.title_global_score ?? r.dual_scores?.global_score}`
                        : `장르 ${r.dual_scores?.title_genre_score ?? r.dual_scores?.genre_score}점 · 글로벌 ${r.dual_scores?.title_global_score ?? r.dual_scores?.global_score}점`}
                    </strong>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    );
  }

  // =====================================================================
  // 2. 분석 완료 후 타이틀 선정 리포트 화면
  // =====================================================================
  if (rankedList.length >= 2 && winner) {
    const recommendedOrder = buildRecommendedTracklist(rankedList);

    return (
      <div className="app-stage-container">
        {/* 상단 컨트롤 바 */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px', flexWrap: 'wrap', gap: '8px' }}>
          <span className="lounge-step-tag" style={{ margin: 0 }}>
            {isEn
              ? `TITLE DECISION REPORT · ${rankedList.length} TRACKS SCREENED (75:25 Commercial-First)`
              : `TITLE DECISION REPORT · 총 ${rankedList.length}곡 심사 완료 (75:25 상업성 우선)`}
          </span>
          <button
            type="button"
            onClick={() => {
              setRawResults([]);
              setExpandedTrack(null);
            }}
            style={{
              background: 'rgba(255,255,255,0.07)',
              border: '1px solid rgba(255,255,255,0.15)',
              color: '#e4e4e7',
              padding: '6px 12px',
              borderRadius: '8px',
              fontSize: '12px',
              fontWeight: 700,
              cursor: 'pointer',
            }}
          >
            {isEn ? '← Screen Another Batch' : '← 다른 후보곡 묶음 심사하기'}
          </button>
        </div>

        {/* 4가지 A&R 전략 모드 스위처 */}
        <div
          style={{
            background: 'rgba(24, 24, 30, 0.92)',
            border: '1px solid rgba(139, 92, 246, 0.35)',
            borderRadius: '16px',
            padding: '14px',
            marginBottom: '16px',
          }}
        >
          <div style={{ fontSize: '12.5px', fontWeight: 850, color: '#e9d5ff', marginBottom: '10px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '6px' }}>
            <span>{isEn ? 'Choose Your Lead-Single Selection Strategy' : '어떤 관점으로 타이틀곡을 선정할까요?'}</span>
            <span style={{ fontSize: '11px', fontWeight: 700, color: '#a1a1aa' }}>
              {isEn ? 'Click to re-rank instantly without re-uploading' : '버튼 클릭 시 해당 기준으로 1위 곡과 분석 근거가 즉시 바뀝니다'}
            </span>
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '8px', marginBottom: '10px' }}>
            {strategyModes.map((m) => {
              const active = strategyMode === m.id;
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setStrategyMode(m.id)}
                  style={{
                    textAlign: 'left',
                    padding: '10px 12px',
                    borderRadius: '11px',
                    border: active ? '1.5px solid #1ed760' : '1px solid rgba(255,255,255,0.09)',
                    background: active
                      ? 'linear-gradient(135deg, rgba(30, 215, 96, 0.16), rgba(139, 92, 246, 0.16))'
                      : 'rgba(255,255,255,0.03)',
                    color: '#fff',
                    cursor: 'pointer',
                    transition: 'all 0.15s ease',
                  }}
                >
                  <div style={{ fontSize: '13px', fontWeight: 800, color: active ? '#1ed760' : '#f4f4f5' }}>
                    {m.label}
                  </div>
                  <div style={{ fontSize: '10.5px', color: '#a1a1aa', marginTop: '2px' }}>{m.badge}</div>
                </button>
              );
            })}
          </div>
          <div style={{ fontSize: '11.5px', color: '#d4d4d8', lineHeight: 1.45, background: 'rgba(0,0,0,0.28)', padding: '8px 10px', borderRadius: '8px' }}>
            • <strong>{isEn ? `Active Mode (${activeStrategyInfo.label}):` : `현재 기준 (${activeStrategyInfo.label}):`}</strong> {activeStrategyInfo.desc}
          </div>
        </div>

        {/* 1위 추천 타이틀곡 히어로 카드 */}
        <div
          style={{
            background: 'linear-gradient(145deg, rgba(16, 36, 28, 0.95) 0%, rgba(22, 19, 42, 0.95) 100%)',
            border: '2px solid rgba(30, 215, 96, 0.6)',
            borderRadius: '18px',
            padding: '20px 18px',
            marginBottom: '16px',
            boxShadow: '0 14px 40px rgba(30, 215, 96, 0.12)',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px', marginBottom: '10px' }}>
            <span
              style={{
                background: '#1ed760',
                color: '#09090b',
                fontSize: '11.5px',
                fontWeight: 900,
                padding: '4px 11px',
                borderRadius: '999px',
              }}
            >
              {isEn
                ? `🏆 #1 AI Title Pick · ${activeStrategyInfo.label}`
                : `🏆 AI 선정 1위 타이틀곡 · ${activeStrategyInfo.label}`}
            </span>
            <span style={{ fontSize: '11.5px', color: '#a1a1aa', fontWeight: 700 }}>
              {isEn ? 'Genre:' : '감지 장르:'} <strong style={{ color: '#fff' }}>{winner.genre}</strong> · {winner.tempo} BPM · {winner.keyName}
            </span>
          </div>

          <h2 style={{ fontSize: '22px', fontWeight: 900, color: '#ffffff', marginBottom: '12px', wordBreak: 'break-all' }}>
            {winner.cleanName}
          </h2>

          {/* 핵심 점수 4칸 요약 */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: '8px', marginBottom: '16px' }}>
            <div style={{ background: 'rgba(0,0,0,0.35)', padding: '10px 8px', borderRadius: '10px', textAlign: 'center', border: '1px solid rgba(30,215,96,0.35)' }}>
              <div style={{ fontSize: '10.5px', color: '#a1a1aa' }}>{isEn ? 'Pick Score' : '선정 종합점수'}</div>
              <div style={{ fontSize: '20px', fontWeight: 900, color: '#1ed760' }}>{winner.strategyScores[strategyMode]}</div>
            </div>
            <div style={{ background: 'rgba(0,0,0,0.35)', padding: '10px 8px', borderRadius: '10px', textAlign: 'center' }}>
              <div style={{ fontSize: '10.5px', color: '#a1a1aa' }}>{isEn ? 'Genre Hit' : '장르 히트'}</div>
              <div style={{ fontSize: '18px', fontWeight: 800, color: '#fff' }}>{isEn ? winner.genreScore : `${winner.genreScore}점`}</div>
            </div>
            <div style={{ background: 'rgba(0,0,0,0.35)', padding: '10px 8px', borderRadius: '10px', textAlign: 'center' }}>
              <div style={{ fontSize: '10.5px', color: '#a1a1aa' }}>{isEn ? 'Global Fit' : '글로벌 경쟁력'}</div>
              <div style={{ fontSize: '18px', fontWeight: 800, color: '#38bdf8' }}>{isEn ? winner.globalScore : `${winner.globalScore}점`}</div>
            </div>
            <div style={{ background: 'rgba(0,0,0,0.35)', padding: '10px 8px', borderRadius: '10px', textAlign: 'center' }}>
              <div style={{ fontSize: '10.5px', color: '#a1a1aa' }}>{isEn ? '15s Viral' : '15초 바이럴'}</div>
              <div style={{ fontSize: '18px', fontWeight: 800, color: '#c084fc' }}>{isEn ? winner.viralScore : `${winner.viralScore}점`}</div>
            </div>
          </div>

          {/* 왜 이 곡이 타이틀이어야 하는가? */}
          <div style={{ fontSize: '13.5px', fontWeight: 850, color: '#1ed760', marginBottom: '10px' }}>
            {isEn ? 'Why This Track Leads (6 Producer Selection Criteria)' : '왜 이 곡을 타이틀로 해야 할까요? (AI 프로듀서 6대 선정 근거)'}
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {winnerReasons.map((r, idx) => (
              <div
                key={idx}
                style={{
                  background: 'rgba(9, 9, 11, 0.62)',
                  border: '1px solid rgba(255,255,255,0.08)',
                  borderRadius: '11px',
                  padding: '11px 13px',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '7px', marginBottom: '4px', flexWrap: 'wrap' }}>
                  <span
                    style={{
                      fontSize: '10.5px',
                      fontWeight: 800,
                      padding: '2px 8px',
                      borderRadius: '999px',
                      background: 'rgba(30, 215, 96, 0.14)',
                      color: '#4ade80',
                    }}
                  >
                    {r.tag}
                  </span>
                  <strong style={{ fontSize: '12.5px', color: '#ffffff' }}>{r.title}</strong>
                </div>
                <div style={{ fontSize: '12px', color: '#d4d4d8', lineHeight: 1.5 }}>{r.desc}</div>
              </div>
            ))}
          </div>
        </div>

        {/* 2위 서브 타이틀 / 선공개 추천 카드 */}
        {runnerUp && (
          <div
            style={{
              background: 'rgba(24, 24, 32, 0.9)',
              border: '1px solid rgba(56, 189, 248, 0.35)',
              borderRadius: '14px',
              padding: '14px 16px',
              marginBottom: '16px',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
              <span style={{ fontSize: '11.5px', fontWeight: 800, color: '#38bdf8' }}>
                {isEn
                  ? '#2 Runner-Up · Pre-Release Single / Double-Title Contender'
                  : '2순위 경합곡 · 선공개 싱글 / 더블 타이틀 추천'}
              </span>
              <span style={{ fontSize: '12px', fontWeight: 800, color: '#38bdf8' }}>
                {isEn
                  ? `Score ${runnerUp.strategyScores[strategyMode]} (-${(winner.strategyScores[strategyMode] - runnerUp.strategyScores[strategyMode]).toFixed(1)} vs #1)`
                  : `종합 ${runnerUp.strategyScores[strategyMode]}점 (1위와 ${(winner.strategyScores[strategyMode] - runnerUp.strategyScores[strategyMode]).toFixed(1)}점 차)`}
              </span>
            </div>
            <div style={{ fontSize: '15px', fontWeight: 850, color: '#fff', marginBottom: '4px' }}>
              {runnerUp.cleanName}
            </div>
            <div style={{ fontSize: '12px', color: '#a1a1aa', lineHeight: 1.45 }}>
              {assignAlbumRole(runnerUp, 1, winner, isEn).roleReason} ·{' '}
              {isEn
                ? `(Genre ${runnerUp.genreScore} / Global ${runnerUp.globalScore} / Viral ${runnerUp.viralScore})`
                : `(장르 ${runnerUp.genreScore}점 / 글로벌 ${runnerUp.globalScore}점 / 바이럴 ${runnerUp.viralScore}점)`}
            </div>
          </div>
        )}

        {/* 전체 후보곡 순위 & 앨범 내 역할 배정표 */}
        <div
          style={{
            background: 'rgba(24, 24, 30, 0.9)',
            border: '1px solid rgba(255,255,255,0.09)',
            borderRadius: '16px',
            padding: '16px',
            marginBottom: '16px',
          }}
        >
          <div style={{ fontSize: '14px', fontWeight: 850, color: '#fff', marginBottom: '4px' }}>
            {isEn
              ? `Full Candidate Ranking & AI Track Roles (${rankedList.length} Tracks)`
              : `전체 후보곡 비교 순위 & AI 포지션 배정 (${rankedList.length}곡)`}
          </div>
          <div style={{ fontSize: '11.5px', color: '#a1a1aa', marginBottom: '12px' }}>
            {isEn
              ? 'Click any track to inspect its Sound Doctor takeaways & reference match.'
              : '각 곡을 클릭하면 해당 곡의 사운드 닥터 요약과 레퍼런스 상세를 볼 수 있습니다.'}
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '9px' }}>
            {rankedList.map((t, idx) => {
              const roleInfo = assignAlbumRole(t, idx, winner, isEn);
              const isOpen = expandedTrack === t.fileName;
              return (
                <div
                  key={t.fileName}
                  onClick={() => setExpandedTrack(isOpen ? null : t.fileName)}
                  style={{
                    background: idx === 0 ? 'rgba(30, 215, 96, 0.07)' : 'rgba(255,255,255,0.03)',
                    border: idx === 0 ? '1px solid rgba(30, 215, 96, 0.4)' : '1px solid rgba(255,255,255,0.07)',
                    borderRadius: '12px',
                    padding: '12px 14px',
                    cursor: 'pointer',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                      <span
                        style={{
                          fontSize: '12px',
                          fontWeight: 900,
                          color: idx === 0 ? '#09090b' : '#fff',
                          background: idx === 0 ? '#1ed760' : 'rgba(255,255,255,0.12)',
                          padding: '2px 8px',
                          borderRadius: '6px',
                        }}
                      >
                        {isEn ? `#${idx + 1}` : `${idx + 1}위`}
                      </span>
                      <strong style={{ fontSize: '14px', color: '#fff' }}>{t.cleanName}</strong>
                      <span
                        style={{
                          fontSize: '10.5px',
                          fontWeight: 800,
                          color: roleInfo.roleColor,
                          background: 'rgba(0,0,0,0.4)',
                          border: `1px solid ${roleInfo.roleColor}`,
                          padding: '2px 8px',
                          borderRadius: '999px',
                        }}
                      >
                        {roleInfo.roleBadge}
                      </span>
                    </div>
                    <div style={{ fontSize: '14px', fontWeight: 900, color: idx === 0 ? '#1ed760' : '#e4e4e7' }}>
                      {isEn ? `${t.strategyScores[strategyMode]} pts` : `${t.strategyScores[strategyMode]}점`}{' '}
                      <span style={{ fontSize: '11px', color: '#a1a1aa' }}>{isOpen ? '▲' : '▼'}</span>
                    </div>
                  </div>

                  <div style={{ fontSize: '11.5px', color: '#a1a1aa', marginTop: '6px' }}>
                    • {roleInfo.roleReason}
                  </div>

                  {/* 스펙 미니 배지 */}
                  <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap', marginTop: '8px', fontSize: '11px', color: '#d4d4d8' }}>
                    <span>{isEn ? 'Genre:' : '장르:'} <strong>{t.genre}</strong> ({isEn ? t.genreScore : `${t.genreScore}점`})</span>
                    <span>·</span>
                    <span>{isEn ? 'Global:' : '글로벌:'} <strong>{isEn ? t.globalScore : `${t.globalScore}점`}</strong></span>
                    <span>·</span>
                    <span>{isEn ? `Viral (${t.viralLabel}):` : `바이럴(${t.viralLabel}):`} <strong>{isEn ? t.viralScore : `${t.viralScore}점`}</strong></span>
                    <span>·</span>
                    <span>{isEn ? 'Mix Quality:' : '음질:'} <strong>{isEn ? t.dlScore : `${t.dlScore}점`}</strong></span>
                    <span>·</span>
                    <span>{t.tempo}BPM / {t.loudness}dB / {isEn ? `Groove ${t.groovePct}%` : `그루브 ${t.groovePct}%`}</span>
                  </div>

                  {isOpen && (
                    <div
                      style={{
                        marginTop: '10px',
                        paddingTop: '10px',
                        borderTop: '1px solid rgba(255,255,255,0.08)',
                        fontSize: '11.5px',
                        color: '#d4d4d8',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '5px',
                      }}
                    >
                      <div>
                        • <strong>{isEn ? 'Right-Brain Deep Scan:' : '우뇌 딥러닝 총평:'}</strong>{' '}
                        {isEn
                          ? `48kHz audio fidelity ${t.dlScore} · ${t.goodCount}/${t.totalFb} commercial mix targets aligned.`
                          : t.raw.dual_brain?.right_brain_dl?.comment}
                      </div>
                      {t.raw.similar_tracks?.[0] && (
                        <div>
                          • <strong>{isEn ? 'Closest Reference Hit:' : '유사 히트곡:'}</strong> {t.raw.similar_tracks[0].title} - {t.raw.similar_tracks[0].artist} ({t.raw.similar_tracks[0].similarity}%)
                        </div>
                      )}
                      <div>
                        • <strong>{isEn ? 'Sound Doctor Diagnostics:' : '사운드 닥터 요약:'}</strong>{' '}
                        {(t.raw.feedback || [])
                          .map((fb) => (isEn ? localizeFeedbackItemEn(fb, t.raw)?.category : fb.category))
                          .join(' / ')}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* AI 추천 앨범 트랙리스트 배치 순서 */}
        <div
          style={{
            background: 'rgba(24, 24, 30, 0.9)',
            border: '1px solid rgba(255,255,255,0.09)',
            borderRadius: '16px',
            padding: '16px',
          }}
        >
          <div style={{ fontSize: '14px', fontWeight: 850, color: '#fff', marginBottom: '4px' }}>
            {isEn ? 'AI Recommended Album Sequence (Tracklist Flow)' : 'AI 추천 앨범 트랙리스트 배치 (Tracklist Flow)'}
          </div>
          <div style={{ fontSize: '11.5px', color: '#a1a1aa', marginBottom: '12px' }}>
            {isEn
              ? 'Sequenced for optimal listener arc: Opening Hook → Lead Title Climax → Groove Bridge → Emotional Finale.'
              : '음반 전체 감상 흐름(오프닝 환기 → 메인 타이틀 폭발 → 그루브 전환 → 감성 여운 마무리)을 고려한 추천 트랙 순서입니다.'}
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
            {recommendedOrder.map((t, i) => {
              const isMain = t.fileName === winner.fileName;
              let flowLabel = isEn ? 'Album Track (B-Side)' : '수록곡 (B-Side)';
              if (i === 0 && !isMain) flowLabel = isEn ? 'Track 1 · Opener & Pre-Release' : 'Track 1 · 오프닝 & 리스너 유입 (Intro/Pre-Release)';
              if (isMain) flowLabel = isEn ? `Track ${i + 1} · Lead Title (Album Climax)` : `Track ${i + 1} · 메인 타이틀 (Album Climax)`;
              else if (i === recommendedOrder.length - 1) flowLabel = isEn ? `Track ${i + 1} · Closing Finale` : `Track ${i + 1} · 여운을 남기는 피날레 (Finale)`;
              else if (i > 0) flowLabel = isEn ? `Track ${i + 1} · Groove & Mood Bridge` : `Track ${i + 1} · 무드 & 그루브 브릿지`;

              return (
                <div
                  key={t.fileName}
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    padding: '9px 12px',
                    borderRadius: '9px',
                    background: isMain ? 'rgba(30, 215, 96, 0.12)' : 'rgba(255,255,255,0.03)',
                    border: isMain ? '1px solid rgba(30,215,96,0.4)' : '1px solid rgba(255,255,255,0.05)',
                    fontSize: '12px',
                  }}
                >
                  <div>
                    <span style={{ color: isMain ? '#1ed760' : '#a1a1aa', fontWeight: 800, marginRight: '8px' }}>
                      {flowLabel}
                    </span>
                    <strong style={{ color: '#fff' }}>{t.cleanName}</strong>
                  </div>
                  <span style={{ fontSize: '11px', color: '#a1a1aa' }}>
                    {t.tempo} BPM · {isEn ? `Energy ${t.energyPct}%` : `에너지 ${t.energyPct}%`}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    );
  }

  // =====================================================================
  // 3. 기본 입력 화면 (다중 드래그 앤 드롭)
  // =====================================================================
  return (
    <div className="app-stage-container">
      <div className="lounge-header">
        <h2 className="lounge-title">
          {isEn
            ? 'Drop candidate tracks to pick your title'
            : '타이틀 후보곡을 스튜디오에 올려주세요'}
        </h2>
        <p className="lounge-subtitle">
          {isEn
            ? 'Compare 2 to 10 demos at once to find your strongest lead single.'
            : '2~10곡을 한 번에 비교해 가장 경쟁력 있는 타이틀곡을 선정해 드려요.'}
        </p>
      </div>

      {/* 멀티 드롭존 */}
      <div
        className={`lounge-dropzone ${dragActive ? 'drag-active' : ''}`}
        onClick={() => fileInputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragActive(false);
          handleAddFiles(e.dataTransfer.files);
        }}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept=".mp3,.wav,.m4a,.flac,.ogg,audio/mpeg,audio/wav,audio/x-wav,audio/mp4,audio/flac,audio/ogg,application/octet-stream"
          multiple
          style={{ display: 'none' }}
          onChange={(e) => {
            handleAddFiles(e.target.files);
            e.target.value = '';
          }}
        />
        <div className="bounce-pulse-ring">
          <div className="eq-bar" />
          <div className="eq-bar" />
          <div className="eq-bar" />
          <div className="eq-bar" />
          <div className="eq-bar" />
        </div>
        <div className="dropzone-main-text">
          {isEn
            ? 'Tap to select multiple demo tracks or drag & drop together'
            : '터치하여 후보 음원 여러 개 선택 또는 한꺼번에 끌어다 놓기'}
        </div>
        <div className="dropzone-sub-text">
          {isEn
            ? '2 to 10 tracks (.mp3 / .wav / .m4a) · On mobile, long-press to multi-select or add one by one'
            : '최소 2곡 ~ 최대 10곡 (.mp3 / .wav / .m4a) · 모바일은 길게 눌러 여러 곡 선택 또는 1곡씩 추가 가능'}
        </div>
      </div>

      {/* 추가된 파일 목록 */}
      {files.length > 0 && (
        <div
          style={{
            background: 'rgba(24, 24, 30, 0.85)',
            border: '1px solid rgba(30, 215, 96, 0.3)',
            borderRadius: '14px',
            padding: '12px 14px',
            marginBottom: '14px',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px', gap: '8px', flexWrap: 'wrap' }}>
            <span style={{ fontSize: '12px', fontWeight: 800, color: '#1ed760' }}>
              {isEn ? `Queued Album Candidates (${files.length})` : `대기 중인 앨범 후보곡 (${files.length}곡)`}
            </span>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              {files.length < 10 && (
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  style={{
                    background: 'rgba(30, 215, 96, 0.14)',
                    border: '1px solid rgba(30, 215, 96, 0.45)',
                    color: '#1ed760',
                    borderRadius: '7px',
                    padding: '3px 9px',
                    fontSize: '11px',
                    fontWeight: 800,
                    cursor: 'pointer',
                  }}
                >
                  {isEn ? '+ Add Track' : '+ 곡 추가'}
                </button>
              )}
              <button
                type="button"
                onClick={() => setFiles([])}
                style={{
                  background: 'transparent',
                  border: 'none',
                  color: '#a1a1aa',
                  fontSize: '11px',
                  cursor: 'pointer',
                  textDecoration: 'underline',
                }}
              >
                {isEn ? 'Clear All' : '전체 비우기'}
              </button>
            </div>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
            {files.map((f, idx) => (
              <div
                key={f.name}
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  background: 'rgba(255,255,255,0.04)',
                  padding: '7px 10px',
                  borderRadius: '8px',
                  fontSize: '12px',
                }}
              >
                <span style={{ color: '#e4e4e7', fontWeight: 600 }}>
                  {idx + 1}. {f.name}
                </span>
                <button
                  type="button"
                  onClick={() => removeFile(f.name)}
                  style={{
                    background: 'rgba(239, 68, 68, 0.15)',
                    border: '1px solid rgba(239, 68, 68, 0.35)',
                    color: '#f87171',
                    borderRadius: '6px',
                    padding: '2px 8px',
                    fontSize: '11px',
                    cursor: 'pointer',
                  }}
                >
                  {isEn ? 'Remove' : '제외'}
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* 타겟 장르 & 성인 등급 */}
      <div className="form-2col-row">
        <div>
          <label className="control-label">
            {isEn ? 'Target Release Genre' : '타겟 발매 장르'}
          </label>
          <select className="custom-select" value={genre} onChange={(e) => setGenre(e.target.value)}>
            {activeGenres.map((g) => (
              <option key={g.value} value={g.value}>
                {g.label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="control-label">{isEn ? 'Explicit Lyrics' : '성인 등급 (Explicit)'}</label>
          <div className="explicit-toggle" onClick={() => setExplicit(explicit ? 0 : 1)}>
            <span style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '12.5px', fontWeight: 700 }}>
              <span className="e-badge">E</span> {isEn ? 'Explicit Content' : '성인 가사 포함'}
            </span>
            <input type="checkbox" checked={explicit === 1} readOnly />
          </div>
        </div>
      </div>

      {/* 조개 보유 안내 바 */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: '8px',
          flexWrap: 'wrap',
          fontSize: '11.5px',
          padding: '8px 12px',
          borderRadius: '10px',
          background: 'rgba(255,255,255,0.04)',
          border: '1px solid rgba(255,255,255,0.08)',
          marginBottom: '10px',
        }}
      >
        {user ? (
          <>
            <span style={{ color: '#e4e4e7' }}>
              {isEn ? (
                <>
                  🐚 Balance: <strong style={{ color: Number(shellTokens) >= ALBUM_SHELL_COST ? '#1ed760' : '#fbbf24' }}>{shellTokens}</strong> / Cost: <strong style={{ color: '#e9d5ff' }}>{ALBUM_SHELL_COST}</strong>
                </>
              ) : (
                <>
                  🐚 보유 조개 <strong style={{ color: Number(shellTokens) >= ALBUM_SHELL_COST ? '#1ed760' : '#fbbf24' }}>{shellTokens}개</strong> / 1회 <strong style={{ color: '#e9d5ff' }}>{ALBUM_SHELL_COST}개</strong> 사용
                </>
              )}
            </span>
            <span style={{ color: '#a1a1aa', fontSize: '11px' }}>
              {isEn ? '+1 per daily track analysis' : '매일 1곡 분석 시 +1개 선물'}
            </span>
          </>
        ) : (
          <span style={{ color: '#fbbf24' }}>
            {isEn
              ? `Sign in required · 3 Welcome Shells + 1 daily per track analysis (Cost: 🐚 ${ALBUM_SHELL_COST})`
              : `로그인 후 이용 가능 · 웰컴 조개 3개 + 매일 1곡 분석 시 +1개 선물 (1회 🐚 ${ALBUM_SHELL_COST}개)`}
          </span>
        )}
      </div>

      {/* 실행 버튼 */}
      <button
        type="button"
        onClick={handleRequestBatchAnalysis}
        style={{
          width: '100%',
          padding: '15px',
          borderRadius: '14px',
          border: 'none',
          background: (!user || Number(shellTokens) < ALBUM_SHELL_COST) ? 'linear-gradient(90deg, #3f3f46, #27272a)' : '#1ed760',
          color: (!user || Number(shellTokens) < ALBUM_SHELL_COST) ? '#e4e4e7' : '#09090b',
          fontSize: '15px',
          fontWeight: 900,
          cursor: 'pointer',
          marginBottom: shellError ? '8px' : '14px',
          boxShadow: (!user || Number(shellTokens) < ALBUM_SHELL_COST) ? 'none' : '0 8px 25px rgba(30, 215, 96, 0.25)',
        }}
      >
        {!user
          ? (isEn ? `Sign In to Screen Album Tracks (🐚 ${ALBUM_SHELL_COST})` : `로그인 후 타이틀곡 AI 비교 심사 시작 (🐚 조개 ${ALBUM_SHELL_COST}개)`)
          : Number(shellTokens) < ALBUM_SHELL_COST
            ? (isEn ? `Low 🐚 Shells (${shellTokens}/${ALBUM_SHELL_COST}) · Top up or analyze 1 track` : `🐚 조개 부족 (${shellTokens}/${ALBUM_SHELL_COST}개) · 충전 또는 1곡 분석`)
            : (isEn
                ? `Run AI Title Screening${files.length > 0 ? ` (${files.length} Tracks)` : ''} · 🐚 ${ALBUM_SHELL_COST}`
                : `후보 ${files.length > 0 ? `${files.length}곡` : ''} 타이틀곡 AI 비교 심사 시작 (🐚 조개 ${ALBUM_SHELL_COST}개)`)}
      </button>
      {shellError && (
        <div style={{ fontSize: '12px', color: '#f87171', marginBottom: '12px' }}>
          {shellError}
        </div>
      )}

      {/* 1초 샘플 체험 버튼 */}
      <div style={{ textAlign: 'center', marginTop: '6px' }}>
        <div style={{ fontSize: '11.5px', color: '#a1a1aa', marginBottom: '8px' }}>
          {isEn
            ? "Don't have demos handy right now? Test all 4 producer selection strategies with our 5-track mini-album sample."
            : '지금 당장 여러 곡을 넣기 어렵다면? 5곡 미니앨범 샘플로 4가지 선정 기준을 즉시 테스트해 보세요!'}
        </div>
        <button
          type="button"
          onClick={handleLoadSampleAlbum}
          style={{
            width: '100%',
            padding: '11px 14px',
            borderRadius: '11px',
            border: '1px solid rgba(139, 92, 246, 0.45)',
            background: 'rgba(139, 92, 246, 0.12)',
            color: '#e9d5ff',
            fontSize: '13px',
            fontWeight: 800,
            cursor: 'pointer',
          }}
        >
          {isEn
            ? 'Preview Title Picker Report with 5-Track Mini-Album Sample'
            : '5곡 미니앨범 샘플로 타이틀곡 선정 리포트 바로 체험하기'}
        </button>
      </div>

      <ShellConfirmModal
        isOpen={showShellConfirm}
        onClose={() => setShowShellConfirm(false)}
        onConfirm={handleStartBatchAnalysis}
        cost={ALBUM_SHELL_COST}
        currentBalance={Number(shellTokens ?? 0)}
        lang={lang}
        onOpenShop={onOpenShop}
        title={isEn ? `🐚 ${ALBUM_SHELL_COST} Shells required` : `🐚 조개 ${ALBUM_SHELL_COST}개가 필요해요!`}
        message={
          isEn
            ? `KKIRI will screen ${files.length} tracks and pick your lead single.\nReady to start?`
            : `KKIRI가 헤드폰 쓰고 후보 ${files.length}곡 중 타이틀곡을 골라드릴게요.\n지금 바로 시작할까요?`
        }
        confirmLabel={isEn ? `🐚 Spend ${ALBUM_SHELL_COST} & Start` : `🐚 ${ALBUM_SHELL_COST}개 쓰고 시작`}
        cancelLabel={isEn ? 'Cancel' : '취소'}
      />
    </div>
  );
}
