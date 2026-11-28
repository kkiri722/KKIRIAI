import { useState, useRef, useEffect } from 'react';
import WaveSurfer from 'wavesurfer.js';
import QRCode from 'qrcode';
import { supabase } from '../supabaseClient';
import { makePredictCacheKey, getCachedPrediction, setCachedPrediction } from '../utils/predictCache';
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
  localizeRefSpecsEn,
} from '../utils/localizeCoachingEn';

export const API_BASE_URL =
  import.meta.env.VITE_API_URL || 'https://kkiri722-kkiri722-hit-backend.hf.space';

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

const DAW_OPTIONS = [
  { id: 'logic', label: 'Logic Pro' },
  { id: 'cubase', label: 'Cubase' },
  { id: 'ableton', label: 'Ableton' },
  { id: 'fl', label: 'FL Studio' },
  { id: 'free', label: '무료 플러그인' },
];

const DAW_OPTIONS_EN = [
  { id: 'logic', label: 'Logic Pro' },
  { id: 'cubase', label: 'Cubase' },
  { id: 'ableton', label: 'Ableton' },
  { id: 'fl', label: 'FL Studio' },
  { id: 'free', label: 'Free Plugins' },
];

const DAW_PRESETS = {
  logic: {
    name: 'Logic Pro',
    eq: 'Channel EQ (Linear Phase) — 32Hz HPF(24dB/oct), 220Hz -2.2dB (Q 1.8), 3.2kHz +1.8dB',
    comp: 'Compressor (Studio VCA) — Ratio 3:1, Attack 12ms, Release 60ms, GR -2.5~-3.5dB',
    limiter: 'Adaptive Limiter — True Peak -1.0dBTP, Out Ceiling -1.0dB, Lookahead 20ms',
    space: 'ChromaVerb (Vocal Plate) — Decay 1.3s, Pre-delay 28ms, Wet 14%',
  },
  cubase: {
    name: 'Cubase',
    eq: 'Frequency 2 (Dynamic EQ) — 30Hz Cut, 180~260Hz Dynamic -2.5dB, 4kHz +1.5dB',
    comp: 'Tube Compressor / VintageCompressor — Ratio 3.5:1, Attack 15ms, Auto Release',
    limiter: 'Limiter / Maximizer — Modern Mode, Optimize +3~4dB, Output -1.0dBTP',
    space: 'REVerence / RoomWorks SE — Mix 12~16%, Pre-delay 25ms, High Cut 6.5kHz',
  },
  ableton: {
    name: 'Ableton Live',
    eq: 'EQ Eight (M/S Mode) — Side 95Hz HPF, Mid 240Hz -2.0dB, Air 10kHz +1.5dB',
    comp: 'Glue Compressor — Ratio 4:1, Attack 10ms, Release 0.1s(Auto), Soft Clip ON',
    limiter: 'Limiter — Gain 부스트로 타겟 LUFS 확보, Ceiling -1.0dB, Lookahead 3ms',
    space: 'Hybrid Reverb / Echo — Pre-delay 24ms, Decay 1.2s, Low Cut 300Hz',
  },
  fl: {
    name: 'FL Studio',
    eq: 'Fruity Parametric EQ 2 — 32Hz Steep 8 Cut, 210Hz -2.5dB, 3.5kHz +2.0dB',
    comp: 'Maximus / Fruity Limiter — Comp Ratio 3.2:1, Attack 10ms, Release 75ms',
    limiter: 'Maximus Master Band — Ceiling -1.0dB, Saturation 2~4%로 음압 보강',
    space: 'Fruity Reeverb 2 — Low Cut 350Hz, High Cut 6kHz, Wet 15%, Decay 1.4s',
  },
  free: {
    name: '무료 플러그인',
    eq: 'TDR Nova (무료) — 32Hz HPF, 200Hz Dynamic Band -2.5dB, 3.5kHz +1.5dB',
    comp: 'Klanghelm MJUC jr. / OTT (무료) — Depth 12~18%, GR -3dB 내외',
    limiter: 'LoudMax (무료) — Threshold 하향으로 음압 확보, Output -1.0dB, ISP ON',
    space: 'Valhalla Supermassive (무료) — Mix 10~14%, Delay 25ms, Feedback 20%',
  },
};

const DAW_PRESETS_EN = {
  logic: DAW_PRESETS.logic,
  cubase: DAW_PRESETS.cubase,
  ableton: {
    name: 'Ableton Live',
    eq: DAW_PRESETS.ableton.eq,
    comp: DAW_PRESETS.ableton.comp,
    limiter: 'Limiter — Push Gain to target LUFS, Ceiling -1.0dB, Lookahead 3ms',
    space: DAW_PRESETS.ableton.space,
  },
  fl: {
    name: 'FL Studio',
    eq: DAW_PRESETS.fl.eq,
    comp: DAW_PRESETS.fl.comp,
    limiter: 'Maximus Master Band — Ceiling -1.0dB, 2~4% Saturation for punch',
    space: DAW_PRESETS.fl.space,
  },
  free: {
    name: 'Free Plugins',
    eq: 'TDR Nova (Free) — 32Hz HPF, 200Hz Dynamic Band -2.5dB, 3.5kHz +1.5dB',
    comp: 'Klanghelm MJUC jr. / OTT (Free) — Depth 12~18%, ~3dB GR',
    limiter: 'LoudMax (Free) — Lower Threshold for commercial LUFS, Output -1.0dB, ISP ON',
    space: 'Valhalla Supermassive (Free) — Mix 10~14%, Delay 25ms, Feedback 20%',
  },
};

function buildKkiriCoachNode(nodeId, result, dawId, lang = 'ko') {
  const isEn = lang === 'en';
  const dawMap = isEn ? DAW_PRESETS_EN : DAW_PRESETS;
  const daw = dawMap[dawId] || dawMap.logic;
  const qa = result?.doctor_qa_context || {};
  const feat = result?.extracted_features || {};
  const sp = feat?.spectral_profile || {};
  const ref = result?.similar_tracks?.[0];
  const rawFeedbackList = Array.isArray(result?.feedback) ? result.feedback.slice(0, 3) : [];
  const feedbackList = isEn
    ? rawFeedbackList.map((item) => localizeFeedbackItemEn(item, result, dawId))
    : rawFeedbackList;
  const topFb = feedbackList[0];
  const viral = result?.viral_hook;
  const vocal = isEn ? localizeVocalMatchEn(result?.vocal_match, result) : result?.vocal_match;

  const finalScore = Number(
    result?.dual_brain?.final_hit_score ?? result?.dual_scores?.genre_score ?? 0
  ).toFixed(1);
  const engineA = Number(
    result?.engine_a_score ?? result?.dual_brain?.left_brain_ml?.score ?? 0
  ).toFixed(1);
  const engineB = Number(
    result?.engine_b_score ?? result?.dual_brain?.right_brain_dl?.score ?? 0
  ).toFixed(1);
  const loudness = Number(feat?.loudness ?? -8.5).toFixed(1);
  const tempo = Math.round(feat?.tempo ?? 120);
  const groove = Math.round((feat?.danceability ?? 0.65) * 100);
  const energy = Math.round((feat?.energy ?? 0.65) * 100);

  const refTitle = ref ? `${ref.title} (${ref.artist})` : (isEn ? 'Top Chart Reference' : '차트 상위권 레퍼런스');
  const refSpecs = isEn
    ? localizeRefSpecsEn(ref)
    : (ref?.ref_specs || '음압 -6.5dB · 그루브 74% 이상');
  const viralLabel = viral?.label || (isEn ? '15s Highlight' : '하이라이트 15초');
  const viralScore = viral?.viral_score ?? 80;

  const subPct = Number(sp.sub_pct ?? 15).toFixed(1);
  const lowMudPct = Number(sp.low_mud_pct ?? 20).toFixed(1);
  const presPct = Number(sp.presence_pct ?? 26).toFixed(1);
  const airPct = Number(sp.air_pct ?? 13).toFixed(1);

  const urgentGain = topFb?.expected_gain || '+4.5%p';
  const urgentTitle = topFb?.category || (isEn ? 'Loudness & 5-Band Balance Optimization' : '음압 & 5-Band 밸런스 최적화');
  const urgentSummary = isEn
    ? (topFb?.ar_summary || 'Clean up low-end mud and boost master loudness toward commercial chart targets.')
    : (qa.urgent_summary || topFb?.ar_summary || topFb?.text || '상업 차트 기준선에 맞춰 저역 정리와 마스터 음압 보강이 필요합니다.');

  const matchedDefects = Array.isArray(qa?.matched_defects) ? qa.matched_defects : [];

  const getStatusMeta = (item) => {
    const isCritical = item?.status === 'critical';
    const isWarning = item?.status === 'warning';
    const isTip = item?.status === 'tip';
    return {
      badgeCol: isCritical ? '#f87171' : isWarning ? '#fbbf24' : isTip ? '#38bdf8' : '#1ed760',
      statusLabel: isEn
        ? (isCritical ? 'CRITICAL' : isWarning ? 'FIX' : isTip ? 'TIP' : 'STRONG')
        : (isCritical ? '긴급' : isWarning ? '보완' : isTip ? '팁' : '강점'),
    };
  };

  const diagChoices = feedbackList.map((item, idx) => {
    const meta = getStatusMeta(item);
    return {
      id: `feedback_${idx}`,
      label: item.category || (isEn ? `Diagnostic ${idx + 1}` : `진단 ${idx + 1}`),
      badge: meta.statusLabel,
      badgeCol: meta.badgeCol,
      gain: item.expected_gain || '+4.5%p',
    };
  });

  const extraChoices = isEn
    ? [
        { id: 'daw_preset', label: `→ ${daw.name} Full Mix & Master Chain` },
        { id: 'ref_compare', label: `→ Compare vs. Closest Hit (${ref?.title || 'Chart Ref'})` },
        { id: 'viral_hook', label: `→ Maximize 15s Viral Hook (${viralLabel})` },
      ]
    : [
        { id: 'daw_preset', label: `→ ${daw.name} 전체 믹스·마스터 체인` },
        { id: 'ref_compare', label: `→ 가장 근접한 히트곡(${ref?.title || '차트곡'})과 비교` },
        { id: 'viral_hook', label: `→ 15초 숏폼(${viralLabel}) 임팩트 키우기` },
      ];

  const rootChoices = extraChoices;

  if (String(nodeId).startsWith('feedback_')) {
    const fbIdx = Number(String(nodeId).replace('feedback_', '')) || 0;
    const item = feedbackList[fbIdx] || topFb;
    if (item) {
      const meta = getStatusMeta(item);
      const matchedMod = matchedDefects.find((m) => m.module_id === item.module_id);
      const dawSpecificLine = isEn ? item.daw_line : matchedMod?.daw_presets?.[dawId];
      const prescriptionLines = isEn
        ? (item.steps || []).map((v) => `• ${v}`)
        : (item.pro_prescription ? Object.values(item.pro_prescription).map((v) => `• ${v}`) : []);
      const points = [
        ...(dawSpecificLine
          ? [`• ${daw.name} ${isEn ? 'Prescription' : '맞춤 처방'}: ${dawSpecificLine}`]
          : []),
        ...prescriptionLines,
      ];
      const otherDiags = diagChoices
        .filter((d) => d.id !== nodeId)
        .map((d) => ({ id: d.id, label: `• [${d.badge}] ${d.label}` }));

      return {
        userQuestion: isEn
          ? `[${meta.statusLabel}] ${item.category} — Give me ${daw.name} settings!`
          : `[${meta.statusLabel}] ${item.category} — ${daw.name} 맞춤 코칭 알려줘!`,
        heading: `[${meta.statusLabel}] ${item.category} (${item.expected_gain || '+4.5%p'})`,
        summary:
          item.ar_summary ||
          item.text ||
          (isEn
            ? 'Custom diagnostic tailored to your track physical audio measurements.'
            : '내 곡의 측정 스펙에 기반한 맞춤 진단 결과입니다.'),
        points:
          points.length > 0
            ? points
            : [`• ${daw.name} ${isEn ? 'Recommended EQ' : '추천 세팅'}: ${daw.eq}`],
        choices: [
          ...otherDiags,
          {
            id: 'daw_preset',
            label: isEn ? `→ View Full ${daw.name} Chain` : `→ ${daw.name} 전체 체인 보기`,
          },
        ].slice(0, 3),
      };
    }
  }

  switch (nodeId) {
    case 'mixing_urgent':
      return isEn
        ? {
            userQuestion: 'What is the #1 priority loudness & balance fix right now?',
            heading: `#1 Priority Fix: ${urgentTitle} (${urgentGain})`,
            summary: urgentSummary,
            points: [
              `• Measured Specs: ${loudness} dBFS · ${tempo} BPM · Groove ${groove}% · Energy ${energy}%`,
              `• Spectrum Check: Low-Mud (68~280Hz) ${lowMudPct}% / Presence (1.2~4.8kHz) ${presPct}%`,
              `• ${daw.name} Move: ${daw.eq}`,
            ],
            choices: [
              { id: 'eq_low', label: '→ Sub & Low-Mud Cleanup EQ' },
              { id: 'eq_presence', label: '→ Vocal Presence Clarity Boost' },
              { id: 'daw_preset', label: `→ Full ${daw.name} Chain Settings` },
            ],
          }
        : {
            userQuestion: '지금 가장 시급한 음압·밸런스 처방은 무엇인가요?',
            heading: `1순위 처방: ${urgentTitle} (${urgentGain})`,
            summary: urgentSummary,
            points: [
              `• 현재 측정 스펙: 평균 음압 ${loudness} dBFS · 템포 ${tempo} BPM · 그루브 ${groove}% · 에너지 ${energy}%`,
              `• 주파수 핵심 체크: Low-Mud(68~280Hz) ${lowMudPct}% / Presence(1.2~4.8kHz) ${presPct}%`,
              `• ${daw.name} 추천 조치: ${daw.eq}`,
            ],
            choices: [
              { id: 'eq_low', label: '→ Sub · Low-Mud 저역대 컷 세팅' },
              { id: 'eq_presence', label: '→ 보컬 · Presence 선명도 부스트' },
              { id: 'daw_preset', label: `→ ${daw.name} 전체 체인 세팅 보기` },
            ],
          };

    case 'daw_preset':
      return isEn
        ? {
            userQuestion: `Give me plug-and-play plugin settings for ${daw.name}.`,
            heading: `${daw.name} 48kHz Custom Mix & Master Chain`,
            summary: `Tailored to your track's loudness (${loudness}dB) and energy (${energy}%) using ${daw.name} stock/accessible tools.`,
            points: [
              `1. EQ Cleanup: ${daw.eq}`,
              `2. Compression: ${daw.comp}`,
              `3. Limiter: ${daw.limiter}`,
              `4. Ambience: ${daw.space}`,
            ],
            choices: [
              { id: 'master_limiter', label: '→ Master Limiter / -1.0dBTP Headroom' },
              { id: 'eq_low', label: '→ 200Hz Mud Removal EQ Curve' },
              { id: 'ref_compare', label: '→ Compare Against Closest Chart Hit' },
            ],
          }
        : {
            userQuestion: `${daw.name}에서 바로 적용할 수 있는 플러그인·노브 세팅을 알려줘!`,
            heading: `${daw.name} 48kHz 맞춤 믹스·마스터 체인`,
            summary: `현재 곡의 음압(${loudness}dB)과 에너지(${energy}%)를 기준으로 ${daw.name} 기본/추천 플러그인 체인을 구성했습니다.`,
            points: [
              `1. EQ 정리: ${daw.eq}`,
              `2. 컴프레서: ${daw.comp}`,
              `3. 리미터: ${daw.limiter}`,
              `4. 공간감: ${daw.space}`,
            ],
            choices: [
              { id: 'master_limiter', label: '→ 마스터 리미터 / -1.0dBTP 세팅' },
              { id: 'eq_low', label: '→ 200Hz 먹먹함 제거 EQ 수치' },
              { id: 'ref_compare', label: '→ 가장 근접한 히트곡과 스펙 비교' },
            ],
          };

    case 'ref_compare':
      return isEn
        ? {
            userQuestion: `How does my track compare to closest hit (${refTitle})?`,
            heading: `Closest Hit Benchmark · ${refTitle}`,
            summary: `Your track (Score ${finalScore} · Songcraft ${engineA} / Mix ${engineB}) matches ${ref?.similarity ?? 82}% sonically with [${refTitle}].`,
            points: [
              `• Reference Target: ${refSpecs}`,
              `• Your Measurements: ${tempo} BPM · ${loudness}dB · Energy ${energy}% · Groove ${groove}%`,
              `• ${topFb?.delta_badge ? `Spec Delta: ${topFb.delta_badge}` : 'Matching chorus stereo width and master LUFS to the reference will boost chart competitiveness.'}`,
            ],
            choices: [
              { id: 'mixing_urgent', label: '→ Quickest Way to Close Spec Gaps' },
              { id: 'vocal_directing', label: '→ Recommended Vocal Tone & Directing' },
              { id: 'viral_hook', label: '→ 15s Short-Form Viral Hook Strategy' },
            ],
          }
        : {
            userQuestion: `내 곡과 가장 근접한 히트곡(${refTitle})과의 차이점은?`,
            heading: `가장 근접한 히트곡 비교 · ${refTitle}`,
            summary: `여러분의 곡(종합 ${finalScore}점 · 곡 구조 ${engineA} / 사운드 ${engineB})과 유사도 ${ref?.similarity ?? 82}%로 가장 근접한 히트곡 [${refTitle}]의 경우를 비교했습니다.`,
            points: [
              `• 근접 히트곡 기준: ${refSpecs}`,
              `• 내 곡 측정 스펙: ${tempo} BPM · 음압 ${loudness}dB · 에너지 ${energy}% · 그루브 ${groove}%`,
              `• ${topFb?.delta_badge ? `스펙 차이: ${topFb.delta_badge}` : '음압과 코러스 구간 스테레오 폭을 근접 히트곡 수준으로 맞추면 차트인 포텐셜이 상승합니다.'}`,
            ],
            choices: [
              { id: 'mixing_urgent', label: '→ 부족한 스펙 빠르게 메꾸는 법' },
              { id: 'vocal_directing', label: '→ 어울리는 보컬 톤 & 디렉팅' },
              { id: 'viral_hook', label: '→ 15초 바이럴 구간 공략법' },
            ],
          };

    case 'viral_hook':
      return isEn
        ? {
            userQuestion: `How do I maximize impact for the 15s viral hook (${viralLabel})?`,
            heading: `15s Viral Hook (${viralLabel}) · ${viralScore}% Retention Plan`,
            summary: `Short-form algorithms reward immediate impact in the first 1–2 seconds. Adding a half-beat drum mute right before ${viralLabel} noticeably lifts loop retention.`,
            points: [
              `• Pre-Hook Drop Tension: Insert a 1-beat drum cut or reverse swell right before the hook lands.`,
              `• Stereo Width Contrast: Widen chorus synth doubles so the hook hits louder perceptually.`,
              `• ${daw.name} Space Tip: ${daw.space}`,
            ],
            choices: [
              { id: 'daw_preset', label: `→ Apply ${daw.name} FX Chain` },
              { id: 'vocal_directing', label: '→ Vocal Doubling & Tone Shaping' },
              { id: 'master_limiter', label: '→ Dial in Streaming & Shorts Loudness' },
            ],
          }
        : {
            userQuestion: `15초 숏폼/바이럴 훅(${viralLabel}) 임팩트를 어떻게 극대화할까요?`,
            heading: `15초 바이럴 훅(${viralLabel}) · 타율 ${viralScore}% 극대화 전략`,
            summary: `SNS 숏폼 알고리즘은 첫 1~2초의 음압 임팩트와 보컬 각인도가 핵심입니다. ${viralLabel} 진입 직전 0.5박자 브레이크를 주면 체류 시간이 크게 늘어납니다.`,
            points: [
              `• 진입부 대비: 훅 직전 1박자 드럼 뮤트 또는 리버스 심벌로 귀를 집중시키세요.`,
              `• 스테레오 확장: 코러스 신스/더블링 트랙을 좌우로 넓혀 훅의 체감 음압을 키워주세요.`,
              `• ${daw.name} 공간 팁: ${daw.space}`,
            ],
            choices: [
              { id: 'daw_preset', label: `→ ${daw.name} 이펙팅 체인 적용하기` },
              { id: 'vocal_directing', label: '→ 보컬 더블링 & 톤 메이킹' },
              { id: 'master_limiter', label: '→ 숏폼 타겟 음압 맞추기' },
            ],
          };

    case 'eq_low':
      return isEn
        ? {
            userQuestion: 'How should I clean up Sub & Low-Mud buildup?',
            heading: `Low-End Cleanup (Sub ${subPct}% · Low-Mud ${lowMudPct}%)`,
            summary: `Cleaning sub-rumble and low-mid mud unlocks 1.5–2dB of extra master headroom without distortion.`,
            points: [
              `• Sub Roll-Off: Apply a 24dB/oct HPF around 30–32Hz on non-sub buses.`,
              `• De-Mud Pocket: Attenuate 180–260Hz dynamically by -2 to -3dB to clear room for snare & vocals.`,
              `• ${daw.name} Setting: ${daw.eq}`,
            ],
            choices: [
              { id: 'eq_presence', label: '→ Boost Presence (1.2~4.8kHz) Clarity' },
              { id: 'master_limiter', label: '→ Master Limiter Headroom Guide' },
              { id: 'daw_preset', label: `→ Full ${daw.name} Chain` },
            ],
          }
        : {
            userQuestion: 'Sub와 Low-Mud 저역대 뭉침을 깔끔하게 정리하려면?',
            heading: `저역대(Sub ${subPct}% · Low-Mud ${lowMudPct}%) 클린업 처방`,
            summary: `저역이 정리되면 전체 음압을 1.5~2dB 더 키워도 찌그러지지 않는 단단한 헤드룸이 확보됩니다.`,
            points: [
              `• Sub 컷: 30~32Hz 이하 초저역은 24dB/oct 하이패스 필터로 제거하세요.`,
              `• Mud 정리: 180~260Hz 대역을 다이나믹 EQ로 -2~-3dB 눌러 보컬/스네어 공간을 확보하세요.`,
              `• ${daw.name} 세팅: ${daw.eq}`,
            ],
            choices: [
              { id: 'eq_presence', label: '→ Presence(1.2~4.8kHz) 선명도 보강' },
              { id: 'master_limiter', label: '→ 마스터 리미터 음압 확보법' },
              { id: 'daw_preset', label: `→ ${daw.name} 전체 체인 보기` },
            ],
          };

    case 'eq_presence':
      return isEn
        ? {
            userQuestion: 'How do I bring out vocal and lead Presence clarity?',
            heading: `Presence (${presPct}%) & Air (${airPct}%) Edge Boost`,
            summary: `Chart releases preserve 2.5–4.5kHz midrange articulation and smooth 10kHz+ air so vocals cut cleanly on phone speakers.`,
            points: [
              `• Presence Pocket: Gentle wide-Q boost of +1.5 to +2.0dB around 3.2kHz.`,
              `• Top-End Air: +1.2dB high shelf at 10–12kHz paired with a de-esser at 6–7kHz.`,
              `• ${daw.name} Comp: ${daw.comp}`,
            ],
            choices: [
              { id: 'vocal_directing', label: '→ Vocal Tone & Artist Reference' },
              { id: 'master_limiter', label: '→ Final Master Loudness Setup' },
              { id: 'ref_compare', label: '→ Re-check Closest Chart Hit' },
            ],
          }
        : {
            userQuestion: '보컬과 메인 악기의 Presence 선명도를 어떻게 살리나요?',
            heading: `Presence(${presPct}%) & Air(${airPct}%) 엣지 부스팅`,
            summary: `상업 차트 음원은 2.5~4.5kHz 존재감과 10kHz 이상 에어감이 살아있어 스마트폰 스피커에서도 보컬이 선명하게 뚫고 나옵니다.`,
            points: [
              `• Presence 부스트: 3.2kHz 부근을 넓은 Q값으로 +1.5~2.0dB 올려 보컬 어택을 살리세요.`,
              `• Air 광택감: 10~12kHz 하이 쉘프를 +1.2dB 추가하되, 치찰음(6~7kHz)은 디에서로 제어하세요.`,
              `• ${daw.name} 컴프: ${daw.comp}`,
            ],
            choices: [
              { id: 'vocal_directing', label: '→ 추천 보컬 톤 & 레퍼런스 아티스트' },
              { id: 'master_limiter', label: '→ 최종 마스터 음압 세팅' },
              { id: 'ref_compare', label: '→ 근접 히트곡과 다시 비교' },
            ],
          };

    case 'master_limiter':
      return isEn
        ? {
            userQuestion: 'What are the streaming master limiter & -1.0dBTP settings?',
            heading: 'Master Limiter & -1.0dBTP Streaming Compliance',
            summary: `Your track currently measures ${loudness} dBFS. Aim to hit chart loudness cleanly while keeping transient punch intact.`,
            points: [
              `• True Peak Guard: Lock Out Ceiling at -1.0dBTP to prevent lossy codec clipping on Spotify/Apple Music.`,
              `• Two-Stage Control: Shave 2dB peaks on a mix-bus compressor before the final limiter.`,
              `• ${daw.name} Limiter: ${daw.limiter}`,
            ],
            choices: [
              { id: 'eq_low', label: '→ Low-End Cleanup for Extra Headroom' },
              { id: 'daw_preset', label: `→ View Full ${daw.name} Chain` },
              { id: 'viral_hook', label: '→ 15s Viral Hook Strategy' },
            ],
          }
        : {
            userQuestion: '스트리밍 차트 기준 마스터 리미터 & LUFS 세팅은?',
            heading: `마스터 리미터 & -1.0dBTP 스트리밍 방어 세팅`,
            summary: `현재 곡 음압은 ${loudness} dBFS입니다. 과도한 리미팅으로 펀치감을 잃지 않으면서도 차트 평균 음압을 확보하는 것이 핵심입니다.`,
            points: [
              `• True Peak 방어: 출력 Ceiling을 반드시 -1.0dBTP로 고정해 MP3/AAC 변환 시 클리핑을 방지하세요.`,
              `• 2단 리미팅: 컴프레서로 피크를 2dB만 다듬은 뒤 리미터를 걸면 훨씬 자연스럽게 커집니다.`,
              `• ${daw.name} 리미터: ${daw.limiter}`,
            ],
            choices: [
              { id: 'eq_low', label: '→ 헤드룸 늘리는 저역 컷 세팅' },
              { id: 'daw_preset', label: `→ ${daw.name} 풀 체인 다시 보기` },
              { id: 'viral_hook', label: '→ 15초 숏폼 임팩트 전략' },
            ],
          };

    case 'vocal_directing':
      return isEn
        ? {
            userQuestion: 'What vocal tone and directing style fits this production best?',
            heading: `Vocal Directing · ${vocal?.tone || 'Modern Commercial Pop Vocal'}`,
            summary: vocal?.reason || `Matched to your track's ${tempo} BPM pocket and ${energy}% energy curve for maximum listener hook.`,
            points: [
              `• Recommended Vocal Tone: ${vocal?.tone || 'Crisp attack with controlled airy breath'}`,
              `• Reference Artists: ${vocal?.artists || ref?.artist || 'Current Billboard & Global Chart Leaders'}`,
              `• ${daw.name} Ambience: ${daw.space}`,
            ],
            choices: [
              { id: 'eq_presence', label: '→ Vocal Cut-Through EQ Curve' },
              { id: 'viral_hook', label: `→ Chorus Layering for 15s Hook (${viralLabel})` },
              { id: 'daw_preset', label: `→ Check ${daw.name} Full Chain` },
            ],
          }
        : {
            userQuestion: '이 트랙에 가장 잘 어울리는 보컬 톤과 디렉팅 포인트는?',
            heading: `보컬 디렉팅 · ${vocal?.tone || '트렌디한 상업 팝 보컬 톤'}`,
            summary: vocal?.reason || `현재 트랙의 템포(${tempo} BPM)와 에너지(${energy}%) 밸런스 위에서 리스너의 귀를 사로잡는 보컬 스타일을 매칭했습니다.`,
            points: [
              `• 추천 보컬 톤: ${vocal?.tone || '선명한 어택과 에어리한 호흡이 살아있는 톤'}`,
              `• 레퍼런스 아티스트: ${vocal?.artists || ref?.artist || '최신 차트 상위권 보컬 스타일'}`,
              `• ${daw.name} 공간감: ${daw.space}`,
            ],
            choices: [
              { id: 'eq_presence', label: '→ 보컬 뚫고 나오게 하는 EQ 수치' },
              { id: 'viral_hook', label: `→ 15초 훅(${viralLabel}) 코러스 레이어링` },
              { id: 'daw_preset', label: `→ ${daw.name} 맞춤 체인 확인` },
            ],
          };

    case 'root':
    default:
      return isEn
        ? {
            userQuestion: null,
            heading: `KKIRI AI Producer Ready (${daw.name} Mode)`,
            summary: `Scored ${finalScore} overall (Songcraft ${engineA} · Mix Quality ${engineB}). Pick a diagnostic pill below for custom ${daw.name} mix settings!`,
            points: [],
            diagChoices,
            choices: rootChoices,
          }
        : {
            userQuestion: null,
            heading: `안녕하세요! KKIRI AI 프로듀서입니다 (${daw.name} 모드)`,
            summary: `이 트랙은 종합 ${finalScore}점(작곡·편곡 구조 ${engineA}점 · 사운드 완성도 ${engineB}점)으로 분석되었습니다. 아래 강점·보완 포인트를 누르면 ${daw.name} 기준 실전 처방을 바로 알려드릴게요!`,
            points: [],
            diagChoices,
            choices: rootChoices,
          };
  }
}

export default function SingleAnalyzer({
  user = null,
  paywallActive = false,
  freeCredits = 3,
  setFreeCredits,
  lang = 'ko',
  history: externalHistory = null,
  onSaveHistory = null,
  onOpenMyPageTracks = null,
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
  const [showFooterEngSpec, setShowFooterEngSpec] = useState(false);
  const [expandedFeedbackIdx, setExpandedFeedbackIdx] = useState(null);
  const [selectedDaw, setSelectedDaw] = useState(() => {
    try {
      return localStorage.getItem('kkiri_selected_daw') || 'logic';
    } catch {
      return 'logic';
    }
  });
  const [coachNodeId, setCoachNodeId] = useState('root');

  const handleSelectDaw = (dawId) => {
    setSelectedDaw(dawId);
    try {
      localStorage.setItem('kkiri_selected_daw', dawId);
    } catch { /* ignore storage errors */ }
  };

  useEffect(() => {
    setCoachNodeId('root');
    setExpandedFeedbackIdx(null);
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
  const waveformRef = useRef(null);
  const wavesurferRef = useRef(null);
  const pinnedCompareIdRef = useRef(pinnedCompareEntryId);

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
      setNonMusicNotice(null);
      setIsPlaying(false);
      setCurrentTime('0:00');
      setDuration('0:00');
      setAudioUrl(null);
      setFile(null);
      setResult(entry.data);
      setCurrentEntryId(entry.id);
      setCompareTargetId('auto');
      setReportTab('doctor');
      setViewStep('result');
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } else if (type === 'pin_compare' && entry?.data) {
      setNonMusicNotice(null);
      setIsPlaying(false);
      setPinnedCompareEntryId(entry.id);
      setViewStep('input');
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
    if (onConsumePendingTrackAction) onConsumePendingTrackAction();
  }, [pendingTrackAction, onConsumePendingTrackAction, setViewStep]);

  const formatTime = (seconds) => {
    if (!seconds || isNaN(seconds)) return '0:00';
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}:${secs < 10 ? '0' : ''}${secs}`;
  };

  useEffect(() => {
    if (!audioUrl || !waveformRef.current) return;

    if (wavesurferRef.current) {
      wavesurferRef.current.destroy();
    }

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
      setCurrentTime('0:00');
      setDuration(formatTime(ws.getDuration()));
      setNonMusicNotice(null);
      setIsPlaying(false);
    });
    ws.on('audioprocess', () => setCurrentTime(formatTime(ws.getCurrentTime())));
    ws.on('seeking', () => setCurrentTime(formatTime(ws.getCurrentTime())));
    ws.on('finish', () => setIsPlaying(false));

    wavesurferRef.current = ws;
    return () => ws.destroy();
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
    setFile(selectedFile);
    if (audioUrl) URL.revokeObjectURL(audioUrl);
    setAudioUrl(URL.createObjectURL(selectedFile));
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
    setAudioUrl(null);

    const sampleData = isKpop
      ? {
          status: 'success',
          file_name: 'K-Pop_MegaHit_Sample.wav',
          genre: 'k-pop',
          detected_genre: 'k-pop',
          genre_confidence: 94,
          prediction_tier: 2,
          prediction_label: '🔥 차트인 유력 · 상위권 포텐셜',
          dual_scores: { genre_score: 91.6, global_score: 88.4, trend_bonus: 3.2, chart_updated_at: '최신 차트' },
          dual_brain: {
            final_hit_score: 91.6,
            left_brain_ml: { score: 92.5, global_score: 89.0, weight: '80%' },
            right_brain_dl: {
              score: 88.0,
              weight: '20%',
              comment: '보컬 선명도와 사운드 텍스처가 최신 글로벌 상업 차트 기준에 부합합니다.',
            },
          },
          extracted_features: {
            tempo: 128, key: 1, mode: 0, loudness: -5.4,
            danceability: 0.85, energy: 0.90, valence: 0.78,
            acousticness: 0.06, liveness: 0.14, speechiness: 0.09, duration_ms: 195000,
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
          dual_scores: { genre_score: 42.5, global_score: 36.8, trend_bonus: -2.0, chart_updated_at: '최신 차트' },
          dual_brain: {
            final_hit_score: 42.5,
            left_brain_ml: { score: 41.0, global_score: 35.0, weight: '80%' },
            right_brain_dl: {
              score: 48.5,
              weight: '20%',
              comment: '데모 수준의 믹싱 질감이 감지됩니다. 보컬 톤 정리 및 마스터링 보강이 필요합니다.',
            },
          },
          extracted_features: {
            tempo: 95, key: 4, mode: 1, loudness: -12.4,
            danceability: 0.45, energy: 0.38, valence: 0.35,
            acousticness: 0.72, liveness: 0.15, speechiness: 0.06, duration_ms: 210000,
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
        isEn ? 'Genre Hit Score (80% ML + 20% DL)' : '장르 내 히트 스코어 (좌뇌 80% + 우뇌 20%)',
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

      // 7. AI Sound Doctor 핵심 진단 정리 박스
      roundRect(56, 654, W - 112, 472, 18, 'rgba(255, 255, 255, 0.03)', 'rgba(255, 255, 255, 0.10)');
      ctx.fillStyle = '#1ed760';
      ctx.font = `900 18px ${FONT}`;
      ctx.fillText(
        isEn ? 'AI SOUND DOCTOR · DIAGNOSTICS & DAW PRESCRIPTIONS' : '🛠️ AI SOUND DOCTOR · 핵심 진단 및 DAW 처방 요약',
        78,
        688
      );

      const feedbacks = (result.feedback || []).slice(0, 3);
      let fy = 710;
      feedbacks.forEach((rawFb, idx) => {
        const fb = isEn ? localizeFeedbackItemEn(rawFb, result, selectedDaw) : rawFb;
        const isWarn = fb.status === 'warning' || fb.status === 'critical';
        const accent = fb.status === 'critical' ? '#f87171' : isWarn ? '#fbbf24' : '#1ed760';
        roundRect(76, fy, W - 152, 128, 12, 'rgba(0, 0, 0, 0.38)', `${accent}55`);
        ctx.fillStyle = accent;
        ctx.font = `800 16px ${FONT}`;
        const cat = String(fb.category || '').slice(0, 48);
        ctx.fillText(`${idx + 1}. ${cat}`, 94, fy + 28);

        ctx.fillStyle = '#1ed760';
        ctx.font = `800 14px ${FONT}`;
        ctx.textAlign = 'right';
        ctx.fillText(`${fb.expected_gain || '+4.5%p'}`, W - 94, fy + 28);
        ctx.textAlign = 'left';

        ctx.fillStyle = '#e4e4e7';
        ctx.font = `600 15px ${FONT}`;
        const summary = fb.ar_summary || fb.text || '';
        const nextY = wrapText(summary, 94, fy + 56, W - 188, 21, 2);

        const dawTip = isEn
          ? (fb.daw_line || fb.steps?.[0] || '')
          : (fb.pro_prescription ? Object.values(fb.pro_prescription)[0] : '');
        if (dawTip) {
          ctx.fillStyle = '#94a3b8';
          ctx.font = `600 13.5px ${FONT}`;
          ctx.fillText(
            `${isEn ? 'DAW Fix:' : '🔧 DAW 처방:'} ${String(dawTip).slice(0, 62)}`,
            94,
            Math.min(fy + 114, nextY + 6)
          );
        }
        fy += 138;
      });

      // 8. 하단 QR 코드 배너 (앱 미설치자 즉시 접속)
      roundRect(56, 1144, W - 112, 152, 18, 'rgba(30, 215, 96, 0.08)', 'rgba(30, 215, 96, 0.35)', 1.5);
      const qrCanvas = document.createElement('canvas');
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
  const activeDawOptions = isEn ? DAW_OPTIONS_EN : DAW_OPTIONS;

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
                      onClick={() => {
                        setResult(item.data);
                        setCurrentEntryId(item.id);
                        setCompareTargetId('auto');
                        setReportTab('doctor');
                        setViewStep('result');
                        window.scrollTo({ top: 0, behavior: 'smooth' });
                      }}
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
      {/* ① 결과 카드 상단 1줄 요약 배지 */}
      <div className="verified-summary-banner">
        <span style={{ color: '#1ed760', marginRight: '4px' }}>●</span>{' '}
        {isEn
          ? 'Highlight Extracted · 74K Chart AI · 48kHz Deep Audio Scan · Chart Verified'
          : '하이라이트 추출 · 7만 곡 학습 AI 분석 · 보컬·사운드 딥러닝 청음 · 최신 차트 검증 완료'}
      </div>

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
            const tempoVal = Math.round(feat.tempo ?? 120);
            const grooveVal = Math.round((feat.danceability ?? 0.65) * 100);
            const energyVal = Math.round((feat.energy ?? 0.65) * 100);
            const loudVal = Number(feat.loudness ?? -8.5).toFixed(1);

            return (
              <div className="dual-brain-breakdown-grid">
                <div className="brain-score-card blue">
                  <div className="brain-card-head">
                    <span style={{ color: '#38bdf8', fontWeight: 800 }}>
                      {isEn ? 'Composition & Structure' : '작곡·편곡 구조'}
                    </span>
                    <strong style={{ color: '#fff', fontSize: '14px' }}>
                      {isEn ? `${leftScore} pts` : `${leftScore}점`}
                    </strong>
                  </div>
                  <div className="bar-track" style={{ height: '5px', marginBottom: '5px' }}>
                    <div className="bar-fill" style={{ width: `${leftScore}%`, background: '#38bdf8' }} />
                  </div>
                  <div className="brain-card-sub">
                    {isEn
                      ? `${tempoVal} BPM · Groove ${grooveVal}% · Global ${globalScorePercent}`
                      : `${tempoVal} BPM · 그루브 ${grooveVal}% · 글로벌 ${globalScorePercent}점`}
                  </div>
                </div>

                <div className="brain-score-card purple">
                  <div className="brain-card-head">
                    <span style={{ color: '#c084fc', fontWeight: 800 }}>
                      {isEn ? 'Mixing & Sound Quality' : '믹싱·사운드 완성도'}
                    </span>
                    <strong style={{ color: '#fff', fontSize: '14px' }}>
                      {isEn ? `${rightScore} pts` : `${rightScore}점`}
                    </strong>
                  </div>
                  <div className="bar-track" style={{ height: '5px', marginBottom: '5px' }}>
                    <div className="bar-fill" style={{ width: `${rightScore}%`, background: '#a855f7' }} />
                  </div>
                  <div className="brain-card-sub" style={{ color: '#d8b4fe' }}>
                    {isEn
                      ? `Loudness ${loudVal}dB · Energy ${energyVal}%`
                      : `음압 ${loudVal}dB · 트랙 에너지 ${energyVal}%`}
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
          {audioUrl && (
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
          )}

          {result?.viral_hook && (
            <div
              onClick={() => audioUrl && seekToSecond(result.viral_hook.start_sec)}
              style={{
                padding: '10px 12px', borderRadius: '10px', marginBottom: '10px',
                background: 'rgba(139, 92, 246, 0.14)', border: '1px solid rgba(139, 92, 246, 0.4)',
                display: 'flex', justifyContent: 'space-between', alignItems: 'center', cursor: audioUrl ? 'pointer' : 'default'
              }}
            >
              <div>
                <div style={{ fontSize: '11px', color: '#c4b5fd', fontWeight: 800 }}>
                  {isEn
                    ? 'AI 15s Viral Hook (Reels · TikTok · Shorts) · Click to Jump'
                    : 'AI 추천 15초 숏폼(릴스·틱톡·쇼츠) 킬링파트 · 클릭 시 즉시 재생'}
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
              {audioUrl && (
                <span style={{ fontSize: '11.5px', color: '#1ed760', fontWeight: 800 }}>
                  {isEn ? '▶ Jump' : '▶ 구간 점프'}
                </span>
              )}
            </div>
          )}

          {result?.timeline && (
            <div>
              <div style={{ fontSize: '11.5px', color: '#a1a1aa', fontWeight: 700, marginBottom: '6px' }}>
                {isEn
                  ? 'Full-Track 4-Section Energy Timeline · Click to Jump'
                  : '전곡 4구간 에너지 빌드업 타임라인 · 클릭 시 즉시 재생'}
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

      {/* 3. 결과 화면 3단 탭 스위처 */}
      <div className="report-3tab-bar">
        <button
          type="button"
          className={`report-tab-btn ${reportTab === 'doctor' ? 'active' : ''}`}
          onClick={() => setReportTab('doctor')}
        >
          {isEn
            ? `AI Sound Doctor (${result.feedback?.length || 0})`
            : `AI 사운드 닥터 (${result.feedback?.length || 0})`}
        </button>
        <button
          type="button"
          className={`report-tab-btn ${reportTab === 'reference' ? 'active' : ''}`}
          onClick={() => setReportTab('reference')}
        >
          {isEn
            ? `Reference & Vocal (${result.similar_tracks?.length || 0})`
            : `레퍼런스 & 보컬 (${result.similar_tracks?.length || 0})`}
        </button>
        <button
          type="button"
          className={`report-tab-btn ${reportTab === 'dna' ? 'active' : ''}`}
          onClick={() => setReportTab('dna')}
        >
          {isEn ? 'Audio DNA & Specs' : '오디오 DNA & 6대 스펙'}
        </button>
      </div>

      {/* 탭 1: AI 사운드 닥터 (KKIRI AI PRODUCER 원클릭 통합 코칭 룸) */}
      {reportTab === 'doctor' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          {(() => {
            const coachNode = buildKkiriCoachNode(coachNodeId, result, selectedDaw, lang);
            return (
              <div className="kkiri-coach-room">
                <div className="kkiri-coach-header">
                  <div className="kkiri-coach-identity">
                    <div className="kkiri-holo-avatar">
                      <img src="/icon-192.png" alt="KKIRI AI Producer" />
                      <span className="kkiri-live-dot" />
                    </div>
                    <div>
                      <div className="kkiri-coach-title">
                        {isEn ? 'KKIRI AI PRODUCER COACHING' : 'KKIRI AI PRODUCER 맞춤 코칭'}
                      </div>
                      <div className="kkiri-coach-sub">
                        {isEn
                          ? 'Select any diagnostic item or topic for tailored specs & DAW mix chain coaching.'
                          : '진단 항목이나 궁금한 주제를 누르면 내 곡 스펙과 DAW 맞춤 세팅으로 바로 코칭해 드립니다!'}
                      </div>
                    </div>
                  </div>

                  <div className="kkiri-daw-chips">
                    {activeDawOptions.map((daw) => (
                      <button
                        key={daw.id}
                        type="button"
                        className={`kkiri-daw-chip ${selectedDaw === daw.id ? 'active' : ''}`}
                        onClick={() => handleSelectDaw(daw.id)}
                      >
                        {daw.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div key={`${coachNodeId}-${selectedDaw}`} className="kkiri-coach-stage">
                  {coachNode.userQuestion && (
                    <div className="kkiri-user-q-row">
                      <div className="kkiri-user-q-pill">Q. {coachNode.userQuestion}</div>
                    </div>
                  )}

                  <div className="kkiri-bubble-row">
                    <div className="kkiri-holo-avatar sm">
                      <img src="/icon-192.png" alt="KKIRI" />
                      <span className="kkiri-live-dot" />
                    </div>
                    <div className="kkiri-bubble">
                      <div className="kkiri-bubble-heading">{coachNode.heading}</div>
                      <div>{coachNode.summary}</div>
                      {coachNode.points?.length > 0 && (
                        <div className="kkiri-bubble-points">
                          {coachNode.points.map((pt, pIdx) => (
                            <div key={pIdx}>{pt}</div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>

                  {/* 루트 화면: 내 곡 핵심 진단(강점·팁·보완) 원클릭 버튼 */}
                  {coachNodeId === 'root' && coachNode.diagChoices?.length > 0 && (
                    <div className="kkiri-choices-wrap">
                      <div className="kkiri-choices-label">
                        {isEn
                          ? '• Key Track Diagnostics (Tap for DAW Prescription)'
                          : '• 내 곡 핵심 진단 (클릭 시 DAW 맞춤 코칭)'}
                      </div>
                      <div className="doctor-summary-list">
                        {coachNode.diagChoices.map((diag) => (
                          <button
                            key={diag.id}
                            type="button"
                            className="kkiri-diag-pill"
                            onClick={() => setCoachNodeId(diag.id)}
                          >
                            <div className="doctor-summary-left">
                              <span
                                className="doctor-status-badge"
                                style={{
                                  color: diag.badgeCol,
                                  background: `${diag.badgeCol}18`,
                                  border: `1px solid ${diag.badgeCol}44`,
                                }}
                              >
                                {diag.badge}
                              </span>
                              <span className="doctor-summary-title">{diag.label}</span>
                            </div>
                            <div className="doctor-summary-right">
                              <span className="doctor-gain-pill">{diag.gain}</span>
                              <span style={{ fontSize: '11px', color: '#a78bfa', fontWeight: 800 }}>
                                {isEn ? 'Coach →' : '코칭 →'}
                              </span>
                            </div>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  <div className="kkiri-choices-wrap">
                    <div className="kkiri-choices-label">
                      {coachNodeId === 'root'
                        ? (isEn ? '• Deep-Dive Studio Coaching' : '• 추가 심화 코칭')
                        : (isEn ? '→ Follow-Up Topics' : '→ 이어서 물어보기')}
                    </div>
                    <div className="kkiri-choices-grid">
                      {coachNode.choices.map((ch) => (
                        <button
                          key={ch.id}
                          type="button"
                          className="kkiri-choice-btn"
                          onClick={() => setCoachNodeId(ch.id)}
                        >
                          {ch.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  {coachNodeId !== 'root' && (
                    <button
                      type="button"
                      className="kkiri-reset-btn"
                      onClick={() => setCoachNodeId('root')}
                    >
                      {isEn ? '← Back to All Diagnostics' : '← 전체 진단 목록으로'}
                    </button>
                  )}
                </div>
              </div>
            );
          })()}
        </div>
      )}

      {/* 탭 2: 레퍼런스 TOP 5 & 보컬 매칭 */}
      {reportTab === 'reference' && (() => {
        const dispVocal = isEn ? localizeVocalMatchEn(result.vocal_match, result) : result.vocal_match;
        return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          {dispVocal && (
            <div className="vocal-match-card">
              <div style={{ fontSize: '12px', color: '#c4b5fd', fontWeight: 800, marginBottom: '6px' }}>
                {isEn ? 'AI VOCAL DIRECTING & ARTIST MATCH' : '🎤 AI 추천 보컬 디렉팅 & 아티스트 스타일 매칭'}
              </div>
              <div style={{ fontSize: '14px', color: '#fff', fontWeight: 800, marginBottom: '4px' }}>
                • {isEn ? 'Recommended Vocal Tone:' : '최적 보컬 톤:'}{' '}
                <span style={{ color: '#1ed760' }}>{dispVocal.tone}</span>
              </div>
              <div style={{ fontSize: '12.5px', color: '#e4e4e7', fontWeight: 700, marginBottom: '6px' }}>
                • {isEn ? 'Reference Artists:' : '레퍼런스 아티스트:'} {dispVocal.artists}
              </div>
              <p style={{ fontSize: '12px', color: '#d4d4d8', lineHeight: 1.5, margin: 0 }}>
                {dispVocal.reason}
              </p>
            </div>
          )}

          <div className="ref-disclaimer-box">
            <div style={{ fontSize: '12px', color: '#1ed760', fontWeight: 800, marginBottom: '2px' }}>
              {isEn
                ? "* Sonic Texture & Physical Spec Matching — Not a Melody Plagiarism Check."
                : "※ 멜로디 표절 검사가 아닌 '사운드 질감 & 물리적 스펙' 매칭입니다."}
            </div>
            <div style={{ fontSize: '11.5px', color: '#a1a1aa' }}>
              {isEn
                ? 'Commercial chart hits matched by Tempo (BPM), Mastering Loudness, Energy, and Groove.'
                : '템포(BPM), 마스터링 음압, 에너지, 리듬 바운스가 유사한 실제 차트 레퍼런스 히트곡입니다.'}
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
            {result.similar_tracks?.map((track, idx) => (
              <div key={idx} className="ref-track-card">
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontWeight: 800, fontSize: '13.5px', color: '#fff' }}>
                    {idx + 1}. {track.title}{' '}
                    <span style={{ color: '#a1a1aa', fontWeight: 400 }}>- {track.artist}</span>
                  </div>
                  <div style={{ fontSize: '11.5px', color: '#a1a1aa', marginTop: '3px' }}>
                    <span style={{ color: '#1ed760', fontWeight: 700 }}>[{track.genre}]</span>{' '}
                    {isEn ? localizeRefSpecsEn(track) : track.ref_specs}
                  </div>
                </div>
                <div className="ref-sim-pill">
                  {isEn ? `${track.similarity || track.match_rate}% Match` : `스펙 부합 ${track.similarity || track.match_rate}%`}
                </div>
              </div>
            ))}
          </div>
        </div>
        );
      })()}

      {/* 탭 3: 오디오 DNA 6축 바 & 6대 스펙 */}
      {reportTab === 'dna' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
          <div className="dna-profile-box">
            <div style={{ fontSize: '13px', fontWeight: 850, color: '#fff', marginBottom: '8px' }}>
              {isEn ? 'AUDIO DNA 6-AXIS PROFILE' : '🧬 AUDIO DNA 6대 핵심 프로필 (유저 가이드 포함)'}
            </div>
            <AudioDNAProfileBars features={result.extracted_features} lang={lang} />
          </div>

          <div className="spec-cards-grid">
            <div className="spec-mini-card">
              <div className="spec-label">{isEn ? 'TEMPO (BPM)' : 'TEMPO (템포)'}</div>
              <div className="spec-value">{result.extracted_features.tempo} BPM</div>
            </div>
            <div className="spec-mini-card">
              <div className="spec-label">{isEn ? 'KEY & MODE' : 'KEY & MODE (조성)'}</div>
              <div className="spec-value">
                {result.extracted_features.key_name || getKeyName(result.extracted_features.key, result.extracted_features.mode)}
              </div>
            </div>
            <div className="spec-mini-card">
              <div className="spec-label">{isEn ? 'LOUDNESS (LUFS)' : 'LOUDNESS (평균 음압)'}</div>
              <div className="spec-value" style={{ color: '#1ed760' }}>
                {result.extracted_features.loudness} dB
              </div>
            </div>
            <div className="spec-mini-card">
              <div className="spec-label">{isEn ? 'DANCEABILITY' : 'DANCEABILITY (그루브)'}</div>
              <div className="spec-value">{Math.round(result.extracted_features.danceability * 100)}%</div>
            </div>
            <div className="spec-mini-card">
              <div className="spec-label">{isEn ? 'ENERGY' : 'ENERGY (트랙 에너지)'}</div>
              <div className="spec-value">{Math.round(result.extracted_features.energy * 100)}%</div>
            </div>
            <div className="spec-mini-card">
              <div className="spec-label">{isEn ? 'VALENCE (MOOD)' : 'VALENCE (밝기·무드)'}</div>
              <div className="spec-value">{Math.round(result.extracted_features.valence * 100)}%</div>
            </div>
          </div>
        </div>
      )}

      {/* ⑤ 하단 기술적 신뢰 장치: 엔지니어링 상세 스펙 접이식 토글 */}
      <div style={{ marginTop: '4px' }}>
        <button
          type="button"
          className="eng-spec-toggle-btn"
          onClick={() => setShowFooterEngSpec((prev) => !prev)}
        >
          {showFooterEngSpec
            ? (isEn ? 'Hide Engineering Specs ▴' : '엔지니어링 상세 스펙 접기 ▴')
            : (isEn ? 'View Engineering Specs ▾' : '엔지니어링 상세 스펙 보기 ▾')}
        </button>
        {showFooterEngSpec && (
          <div className="eng-spec-content">
            {isEn ? (
              <>
                <p>• <strong>Training Dataset:</strong> Trained on <strong>73,975 curated commercial chart tracks</strong> (filtered for non-music & duplicates)</p>
                <p>• <strong>Left Brain (ML Engine):</strong> CatBoostRegressor dual-percentile · <strong>71.3% Hit Precision</strong> · <strong>78.0% Top-15% Genre Accuracy</strong></p>
                <p>• <strong>Right Brain (Deep Learning Audio):</strong> Pre-trained <strong>LAION-CLAP DL 48kHz</strong> neural waveform audition & 6-band mix defect scan</p>
                <p>• <strong>Dynamic AI Sound Doctor:</strong> <strong>1:1 Delta Comparison</strong> against your closest chart hit reference & <strong>Top 3 Critical Mix Prescriptions</strong></p>
                <p>• <strong>Live Chart Calibration:</strong> Benchmarked against Korean & Global chart standards (LUFS · BPM · Groove deltas) via YouTube Music trends</p>
                <p>• <strong>Signal Processing Pipeline:</strong> Extracts <strong>18 physical DSP specs</strong> via Librosa Chroma, HPSS & PLP</p>
                <p>• <strong>Evaluation Scope:</strong> Pure sonic & mastering market-fit independent of artist fame, marketing spend, or fandom bias</p>
              </>
            ) : (
              <>
                <p>• <strong>학습 데이터셋:</strong> 글로벌 상업 음원 <strong>73,975곡 차트 학습</strong> (중복·비음악 노이즈 제거 정예 DB)</p>
                <p>• <strong>좌뇌(ML) 검증 지표:</strong> CatBoostRegressor 듀얼 백분위 · <strong>히트곡 정밀도 71.3%</strong> · <strong>장르별 상위 15% 정확도 78.0%</strong></p>
                <p>• <strong>우뇌(DL) 청각 엔진:</strong> 사전학습 오디오 딥러닝 <strong>LAION-CLAP DL 48kHz</strong> 하이라이트 파형 직접 청음 및 6대 믹싱 결함 진단</p>
                <p>• <strong>동적 AI Sound Doctor:</strong> 여러분의 곡과 가장 근접한 히트곡(similar_tracks[0])과 <strong>1:1 델타 비교</strong> 및 <strong>15종 음향 결함 모듈 중 심각도 TOP 3 동적 선별</strong></p>
                <p>• <strong>최신 차트 트렌드 보정:</strong> <strong>YouTube Music API</strong> 기반 한국·글로벌 인기 차트 레퍼런스 연동 및 장르별 마스터링 기준점(LUFS·BPM·그루브 델타) 보정</p>
                <p>• <strong>신호 처리 파이프라인:</strong> Librosa 크로마·HPSS·PLP 기반 <strong>18개 물리 스펙 보존</strong> (13개 기본 음향 피처 + 5대 파생 변수)</p>
                <p>• <strong>평가 기준 정의:</strong> 아티스트 인지도·마케팅 자본 등 외부 요인을 제외한 순수 오디오 파형·마스터링 스펙 기반의 상업적 시장 부합도 산출</p>
              </>
            )}
          </div>
        )}
      </div>

    </div>
  );
}