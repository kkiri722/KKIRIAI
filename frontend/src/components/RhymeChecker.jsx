import React, { useState, useMemo, useRef } from 'react';
import { API_BASE_URL } from './SingleAnalyzer';

const SAMPLE_PRO_KO = [
  '내 이름 앞엔 자격이 됐어',
  '세상이 매긴 가격이 세서',
  '밤새며 음악을 틀어',
  '메마른 사막을 걸어',
  '피치 위로 번져가는 바이브',
  'Every single night I feel alive',
].join('\n');

const SAMPLE_WILDCARD_KO = [
  '내 이름 앞엔 자격이 됐어',
  '세상이 매긴 가격을 ?',
  '밤새며 거친 음악을 틀어',
  '메마른 사막을 걸어',
].join('\n');

const SAMPLE_PRO_EN = [
  'Midnight pressure climbing higher on the wire',
  'Every bar is burning brighter in the fire',
  'Studio bassline locking tight across the vibe',
  'Every single night I feel alive',
].join('\n');

const SAMPLE_WILDCARD_EN = [
  'Midnight pressure built the vision and the fire',
  'Every bar is climbing ?',
  'Studio bassline locking tight across the vibe',
  'Every single night I feel alive',
].join('\n');

const BPM_PRESETS = [
  { bpm: 88, label: '88 BoomBap' },
  { bpm: 96, label: '96 Standard' },
  { bpm: 110, label: '110 R&B/Pop' },
  { bpm: 140, label: '140 Trap' },
  { bpm: 150, label: '150 Drill' },
];

const clampBpm = (val) => {
  const n = Number(val);
  if (Number.isNaN(n) || n <= 0) return 96;
  return Math.min(180, Math.max(60, Math.round(n)));
};

function localizeAnchorLabel(rawLabel, isEn) {
  const label = String(rawLabel || '').trim();
  if (!label) {
    return isEn ? 'Phonetic stem rhyme' : '앞뒤 어간 음운';
  }
  if (label === '기본 추천 어휘' || label === 'Core rhyme vocabulary') {
    return isEn ? 'Core rhyme vocabulary' : '기본 추천 어휘';
  }
  if (isEn) {
    return label.replace(/\s+운율$/, ' cadence');
  }
  return label.replace(/\s+(?:cadence|rhyme)$/, ' 운율');
}

function computeLiveFlow(result, rawBpm, syllableCv, isEn) {
  const baseFlow = result?.flow_diagnostics;
  if (!baseFlow) return null;

  const refBpm = clampBpm(rawBpm);
  const halftimeApplied = refBpm >= 136;
  const effectiveBpm = halftimeApplied ? Math.round((refBpm / 2) * 10) / 10 : refBpm;
  const barSeconds = 240 / Math.max(40, effectiveBpm);
  const meanSyllables = Number(baseFlow.mean_syllables_per_bar || 0);
  const sps = Math.round((meanSyllables / barSeconds) * 100) / 100;

  let pocketBadge;
  let pocketColor;
  let advice;

  if (sps < 2.7) {
    pocketBadge = isEn ? 'Laid-Back / Singing-Rap Pocket' : '여유로운 여백 · 싱잉랩 포켓';
    pocketColor = '#38bdf8';
    advice = isEn
      ? `Averaging ${meanSyllables.toFixed(1)} syllables/bar (${sps} syl/sec). Wide pocket suited for melodic phrasing or strategic breath rests.`
      : `마디당 평균 ${meanSyllables.toFixed(1)}음절로 공간감이 넓은 레이백/싱잉랩 호흡입니다. 여백을 살리거나 1~2음절 애드리브 라임을 채우면 더 쫀득해집니다.`;
  } else if (sps <= 4.9) {
    pocketBadge = isEn ? 'Optimal Tight Groove Pocket' : '타이트한 차트 황금 포켓';
    pocketColor = '#1ed760';
    advice = isEn
      ? `Locked in at ${sps} syllables/sec against ${refBpm} BPM (${effectiveBpm} feel) — crisp articulation and balanced drum pocket.`
      : `${refBpm} BPM(체감 ${effectiveBpm} BPM) 기준 초당 ${sps}음절로 킥·스네어 박자에 가장 선명하게 꽂히는 안정적 밀도입니다.`;
  } else {
    pocketBadge = isEn ? 'High-Density Double-Time Flow' : '고밀도 더블타임 · 속사포 플로우';
    pocketColor = '#f472b6';
    advice = isEn
      ? `Fast ${sps} syllables/sec density. Keep hard plosive consonants crisp so rapid phrases don’t blur behind the snare.`
      : `초당 ${sps}음절의 고밀도 타이트 플로우입니다! 발음 뭉개짐을 막으려면 16비트 강세 음절의 받침(P/T/K)을 또렷하게 끊어주세요.`;
  }

  const cvNote = isEn
    ? (syllableCv >= 0.28 ? 'Line lengths vary noticeably across bars.' : 'Consistent syllable cadence across bars.')
    : (syllableCv >= 0.28 ? '마디 길이 편차가 커서 호흡이 들쭉날쭉할 수 있습니다.' : '마디별 음절 균형이 안정적입니다.');

  return {
    ...baseFlow,
    bpm: refBpm,
    effective_bpm: effectiveBpm,
    halftime_applied: halftimeApplied,
    bar_seconds: Math.round(barSeconds * 100) / 100,
    syllables_per_sec: sps,
    pocket_badge: pocketBadge,
    pocket_color: pocketColor,
    advice: `${advice} (${cvNote})`,
  };
}

const textareaBaseStyle = {
  width: '100%',
  boxSizing: 'border-box',
  padding: '12px 14px',
  borderRadius: '10px',
  border: '1px solid rgba(255,255,255,0.1)',
  background: '#14141a',
  color: '#ffffff',
  fontSize: '13.5px',
  lineHeight: 1.65,
  resize: 'vertical',
  outline: 'none',
};

const RHYME_PALETTE = ['#1ed760', '#f472b6', '#38bdf8', '#c084fc', '#fbbf24'];

function renderHighlightedBar(text, spans, showBadges = true) {
  const safeText = String(text || '');
  if (!Array.isArray(spans) || spans.length === 0) {
    return <span>{safeText}</span>;
  }
  const sorted = [...spans]
    .map((sp) => {
      const gid = Number(sp.group_id ?? 0);
      return {
        start: Math.max(0, Math.min(safeText.length, Number(sp.start) || 0)),
        end: Math.max(0, Math.min(safeText.length, Number(sp.end) || 0)),
        groupLabel: sp.group_label || '',
        color: sp.color || RHYME_PALETTE[Math.abs(gid) % RHYME_PALETTE.length],
      };
    })
    .filter((sp) => sp.end > sp.start)
    .sort((a, b) => (a.start !== b.start ? a.start - b.start : b.end - a.end));

  if (sorted.length === 0) return <span>{safeText}</span>;

  const nodes = [];
  let cursor = 0;
  sorted.forEach((sp, idx) => {
    if (sp.start > cursor) {
      nodes.push(<span key={`plain_${idx}`}>{safeText.slice(cursor, sp.start)}</span>);
    }
    const segStart = Math.max(cursor, sp.start);
    const seg = safeText.slice(segStart, sp.end);
    if (seg) {
      nodes.push(
        <span
          key={`hi_${idx}`}
          style={{
            background: `${sp.color}2b`,
            color: '#ffffff',
            borderBottom: `2px solid ${sp.color}`,
            borderRadius: '3px',
            margin: 0,
            padding: '0 1px',
            fontWeight: 800,
          }}
        >
          {showBadges && sp.groupLabel ? (
            <sup
              style={{
                fontSize: '9px',
                fontWeight: 950,
                color: sp.color,
                marginRight: '2px',
                lineHeight: 0,
              }}
            >
              {sp.groupLabel}
            </sup>
          ) : null}
          {seg}
        </span>
      );
    }
    cursor = Math.max(cursor, sp.end);
  });
  if (cursor < safeText.length) {
    nodes.push(<span key="tail_plain">{safeText.slice(cursor)}</span>);
  }
  return <>{nodes}</>;
}

async function postRhymeEndpoint(path, bodyObj) {
  const reqOpts = {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(bodyObj),
  };
  let res;
  if (import.meta.env.DEV) {
    const localRhymeBase = import.meta.env.VITE_RHYME_API_URL || 'http://127.0.0.1:7862';
    try {
      res = await fetch(`${localRhymeBase}${path}`, reqOpts);
      if (res.status === 404) {
        res = await fetch(`${API_BASE_URL}${path}`, reqOpts);
      }
    } catch {
      res = await fetch(`${API_BASE_URL}${path}`, reqOpts);
    }
  } else {
    res = await fetch(`${API_BASE_URL}${path}`, reqOpts);
  }
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.detail || 'Request failed');
  }
  return data;
}

export default function RhymeChecker({ lang = 'ko' }) {
  const isEn = lang === 'en';
  const textareaRef = useRef(null);
  const suggestionCardRef = useRef(null);

  const [viewStep, setViewStep] = useState('input');
  const [showFooterEngSpec, setShowFooterEngSpec] = useState(false);
  const [lyrics, setLyrics] = useState('');
  const [undoLyrics, setUndoLyrics] = useState('');
  const [bpm, setBpm] = useState(96);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const [selectedBarIdx, setSelectedBarIdx] = useState(0);
  const [showGroupBadges, setShowGroupBadges] = useState(true);

  const parsedLines = useMemo(
    () => lyrics.split(/\r?\n/).map((ln) => ln.trim()).filter(Boolean),
    [lyrics]
  );
  const lineCount = parsedLines.length;
  const isOverEight = lineCount > 8;
  const hasWildcard = useMemo(() => parsedLines.slice(0, 8).some((ln) => /\?\s*$/.test(ln)), [parsedLines]);

  const handleTrimToEight = () => {
    setLyrics(parsedLines.slice(0, 8).join('\n'));
  };

  const handleInsertWildcard = () => {
    if (!lyrics.trim()) {
      setLyrics(isEn ? SAMPLE_WILDCARD_EN : SAMPLE_WILDCARD_KO);
      setUndoLyrics('');
    } else {
      const lines = lyrics.split(/\r?\n/);
      let targetIdx = -1;
      for (let i = Math.min(lines.length - 1, 7); i >= 0; i--) {
        if (lines[i].trim()) {
          targetIdx = i;
          break;
        }
      }
      if (targetIdx >= 0) {
        const cur = lines[targetIdx].trimEnd();
        if (!/\?$/.test(cur)) {
          lines[targetIdx] = `${cur} ?`;
          setLyrics(lines.join('\n'));
        }
      }
    }
    setTimeout(() => {
      if (textareaRef.current) {
        textareaRef.current.focus();
      }
    }, 30);
  };

  const runAnalyze = async (overrideText = null, keepView = false) => {
    const targetText = typeof overrideText === 'string' ? overrideText : lyrics;
    const activeCount = targetText.split(/\r?\n/).map((s) => s.trim()).filter(Boolean).length;
    if (activeCount < 2) {
      setError(
        isEn
          ? 'Please enter at least 2 bars (lines) of lyrics to run diagnosis & word assist.'
          : '최소 2마디(줄) 이상의 가사를 입력해 주세요.'
      );
      return;
    }

    setLoading(true);
    setError('');
    try {
      const data = await postRhymeEndpoint('/api/analyze-rhyme', {
        lyrics: targetText,
        bpm: clampBpm(bpm),
        genre: 'hip-hop',
        lang,
      });
      setResult(data);
      setViewStep('result');
      if (!keepView) {
        window.scrollTo({ top: 0, behavior: 'smooth' });
      }

      // ? 마디 또는 가장 먼저 참고할 포인트 마디를 자동 포커스해 단어 추천 칩 즉시 노출
      const bars = data.bars || [];
      const wcIdx = bars.findIndex((b) => b.has_wildcard);
      if (wcIdx >= 0) {
        setSelectedBarIdx(wcIdx);
      } else {
        const spotIdx = data.upgrade_spots?.[0]?.bar_index;
        if (typeof spotIdx === 'number' && spotIdx >= 0 && spotIdx < bars.length) {
          setSelectedBarIdx(spotIdx);
        } else {
          const weakIdx = bars.findIndex((b) => b.bar_warning === 'cliche' || b.end_rhyme_score < 0.45);
          setSelectedBarIdx(weakIdx >= 0 ? weakIdx : 0);
        }
      }
    } catch (e) {
      const msg = e?.message || String(e);
      if (msg.includes('Failed to fetch') || e?.name === 'TypeError') {
        setError(
          isEn
            ? 'AI studio server is waking up or unreachable. Please retry in a few seconds.'
            : 'AI 서버가 예열 중이거나 연결이 지연되고 있습니다. 잠시 후 다시 시도해 주세요.'
        );
      } else {
        setError(msg === 'Request failed' ? (isEn ? 'Failed to analyze lyrics' : '라임 분석에 실패했습니다.') : msg);
      }
    } finally {
      setLoading(false);
    }
  };

  const handleApplySuggestion = (barIdx, chipWord) => {
    const nonEmpty = lyrics.split(/\r?\n/).map((ln) => ln.trim()).filter(Boolean);
    if (barIdx < 0 || barIdx >= Math.min(8, nonEmpty.length)) return;
    setUndoLyrics(lyrics);

    const targetLine = nonEmpty[barIdx];
    let updatedLine;
    if (/(?:^|\s)\?+\s*$/.test(targetLine)) {
      updatedLine = targetLine.replace(/\?+\s*$/, chipWord);
    } else if (/\?+\s*$/.test(targetLine)) {
      updatedLine = targetLine.replace(/[^\s]+\?+\s*$/, chipWord);
    } else if (targetLine.includes(' ')) {
      updatedLine = targetLine.replace(/\s+\S+$/, ` ${chipWord}`);
    } else {
      updatedLine = chipWord;
    }

    const nextAll = [...nonEmpty];
    nextAll[barIdx] = updatedLine.trim();
    const nextLyrics = nextAll.join('\n');
    setLyrics(nextLyrics);
    runAnalyze(nextLyrics, true);
  };

  const handleJumpToSuggestions = (barIdx) => {
    setSelectedBarIdx(barIdx);
    if (suggestionCardRef.current) {
      suggestionCardRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  };

  const handleUndo = () => {
    if (!undoLyrics) return;
    const prev = undoLyrics;
    setUndoLyrics('');
    setLyrics(prev);
    runAnalyze(prev, true);
  };

  const selectedBar = result?.bars?.[selectedBarIdx] || result?.bars?.[0] || null;
  const feats = result?.features;
  const flow = useMemo(
    () => computeLiveFlow(result, bpm, feats?.syllable_count_cv ?? 0, isEn),
    [result, bpm, feats?.syllable_count_cv, isEn]
  );

  // =====================================================================
  // [입력 화면] 1곡 분석 라운지와 동일한 깔끔한 입력 뷰
  // =====================================================================
  if (viewStep === 'input' || !result) {
    return (
      <div className="app-stage-container">
        <section className="glass-panel lounge-card">
          <div className="lounge-header" style={{ textAlign: 'left', marginBottom: '12px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <h2 className="lounge-title" style={{ margin: 0 }}>
                {isEn ? 'Enter 4–8 bars of lyrics into the studio' : '4~8마디 가사를 스튜디오에 입력해 주세요'}
              </h2>
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                {result && (
                  <button
                    type="button"
                    onClick={() => {
                      setViewStep('result');
                      window.scrollTo({ top: 0, behavior: 'smooth' });
                    }}
                    style={{
                      fontSize: '11px',
                      fontWeight: 850,
                      padding: '4px 10px',
                      borderRadius: '999px',
                      border: '1px solid rgba(56,189,248,0.45)',
                      background: 'rgba(56,189,248,0.12)',
                      color: '#7dd3fc',
                      cursor: 'pointer',
                    }}
                  >
                    {isEn ? 'View Report →' : '방금 결과 보기 →'}
                  </button>
                )}
                <span
                  style={{
                    fontSize: '11.5px',
                    fontWeight: 900,
                    padding: '4px 10px',
                    borderRadius: '999px',
                    color: isOverEight ? '#f472b6' : lineCount >= 4 ? '#1ed760' : '#d4d4d8',
                    background: isOverEight ? 'rgba(244,114,182,0.16)' : lineCount >= 4 ? 'rgba(30,215,96,0.14)' : 'rgba(255,255,255,0.06)',
                    border: isOverEight ? '1px solid rgba(244,114,182,0.5)' : '1px solid rgba(255,255,255,0.12)',
                  }}
                >
                  {Math.min(lineCount, 8)} / {isEn ? '8 Bars' : '8마디'}
                  {isOverEight ? ` (+${lineCount - 8})` : ''}
                </span>
              </div>
            </div>
            <p className="lounge-subtitle" style={{ marginTop: '6px', marginBottom: 0 }}>
              {isEn
                ? 'Trained on 82,000 hip-hop verses — AI maps your rhyme flow and helps polish your bars.'
                : '82,000개 힙합 벌스를 학습한 AI가 라임 결을 정리하고 가사를 손봐드립니다.'}
            </p>
          </div>

          {/* 처음 쓰는 사용자도 1초 만에 이해하는 ? 단어 추천 가이드 카드 */}
          <div
            style={{
              padding: '10px 12px',
              borderRadius: '11px',
              background: 'rgba(30, 215, 96, 0.05)',
              border: '1px solid rgba(30, 215, 96, 0.24)',
              marginBottom: '12px',
              display: 'flex',
              flexDirection: 'column',
              gap: '7px',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: '7px', flexWrap: 'wrap', minWidth: 0 }}>
                <span
                  style={{
                    fontSize: '10.5px',
                    fontWeight: 900,
                    padding: '2px 8px',
                    borderRadius: '999px',
                    background: 'rgba(244, 114, 182, 0.16)',
                    color: '#f9a8d4',
                    border: '1px solid rgba(244, 114, 182, 0.42)',
                    flexShrink: 0,
                  }}
                >
                  {isEn ? '? WORD ASSIST' : '? 단어 추천'}
                </span>
                <span style={{ fontSize: '12px', fontWeight: 700, color: '#e4e4e7' }}>
                  {isEn
                    ? 'Put "?" at the end of a line to get rhyme words matching surrounding stems'
                    : '줄 끝에 물음표(?)를 적으면 앞뒤 어간 운율에 맞는 추천 단어를 찾아드립니다'}
                </span>
              </div>
              <button
                type="button"
                onClick={handleInsertWildcard}
                style={{
                  fontSize: '11px',
                  fontWeight: 850,
                  padding: '4px 10px',
                  borderRadius: '999px',
                  border: '1px solid rgba(244, 114, 182, 0.45)',
                  background: 'rgba(244, 114, 182, 0.12)',
                  color: '#f9a8d4',
                  cursor: 'pointer',
                  flexShrink: 0,
                }}
              >
                {isEn ? '+ Add ? to Line' : '+ 줄 끝에 ? 넣기'}
              </button>
            </div>

            <div
              style={{
                fontSize: '11.5px',
                color: '#a1a1aa',
                background: 'rgba(0, 0, 0, 0.34)',
                padding: '6px 10px',
                borderRadius: '8px',
                display: 'flex',
                alignItems: 'center',
                gap: '6px',
                flexWrap: 'wrap',
              }}
            >
              <span style={{ color: '#71717a', fontWeight: 800 }}>
                {isEn ? 'Example:' : '입력 예시:'}
              </span>
              <span style={{ color: '#e4e4e7' }}>
                {isEn ? 'Every bar is climbing ' : '세상이 매긴 가격을 '}
                <strong style={{ color: '#f9a8d4', fontSize: '12.5px' }}>?</strong>
              </span>
              <span style={{ color: '#71717a' }}>→</span>
              <span style={{ color: '#1ed760', fontWeight: 800 }}>
                {isEn ? 'higher · wire · fire (1-click swap)' : '달려 · 상처 · 가져 (클릭 시 즉시 치환)'}
              </span>
            </div>
          </div>

          {/* 입력 라벨 & 빠른 샘플 버튼 */}
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '6px', marginBottom: '6px' }}>
            <label className="control-label" style={{ marginBottom: 0 }}>
              {isEn ? 'Lyrics Input (1 bar per line · max 8 bars)' : '가사 입력 (한 줄당 1마디 · 최대 8마디)'}
            </label>
            <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
              <button
                type="button"
                onClick={() => {
                  setLyrics(isEn ? SAMPLE_PRO_EN : SAMPLE_PRO_KO);
                  setUndoLyrics('');
                }}
                style={{
                  fontSize: '11px',
                  fontWeight: 800,
                  padding: '4px 9px',
                  borderRadius: '999px',
                  border: '1px solid rgba(30,215,96,0.35)',
                  background: 'rgba(30,215,96,0.1)',
                  color: '#1ed760',
                  cursor: 'pointer',
                }}
              >
                {isEn ? 'Sample · Multi' : '샘플 · 한/영 다음절'}
              </button>
              <button
                type="button"
                onClick={() => {
                  setLyrics(isEn ? SAMPLE_WILDCARD_EN : SAMPLE_WILDCARD_KO);
                  setUndoLyrics('');
                }}
                style={{
                  fontSize: '11px',
                  fontWeight: 800,
                  padding: '4px 9px',
                  borderRadius: '999px',
                  border: '1px solid rgba(244,114,182,0.38)',
                  background: 'rgba(244,114,182,0.1)',
                  color: '#f9a8d4',
                  cursor: 'pointer',
                }}
              >
                {isEn ? 'Sample · ? Recommend' : '샘플 · ? 단어추천'}
              </button>
            </div>
          </div>

          <textarea
            ref={textareaRef}
            value={lyrics}
            onChange={(e) => setLyrics(e.target.value)}
            rows={8}
            placeholder={
              isEn
                ? 'Write 1 bar per line (up to 8 bars).\nEnd any incomplete line with ? to get matching rhyme word suggestions!'
                : '한 줄에 1마디씩 최대 8마디를 입력하거나 붙여넣으세요.\n단어가 떠오르지 않는 줄 끝에는 ? 를 적으면 알맞은 라임 단어를 추천해 드립니다.'
            }
            style={{
              ...textareaBaseStyle,
              minHeight: '196px',
              border: isOverEight
                ? '1px solid rgba(244,114,182,0.55)'
                : hasWildcard
                  ? '1px solid rgba(30,215,96,0.45)'
                  : '1px solid rgba(255,255,255,0.1)',
            }}
          />

          {hasWildcard && (
            <div style={{ marginTop: '7px', fontSize: '11.5px', fontWeight: 750, color: '#1ed760' }}>
              {isEn
                ? '● "?" bar detected — matching rhyme word chips will appear at the top of your report.'
                : '● 물음표(?) 마디 감지됨 — 분석 완료 후 상단에 추천 라임 단어 5개가 바로 표시됩니다.'}
            </div>
          )}

          {/* 8줄 초과 붙여넣기 자동 활성화 안내 배너 */}
          {isOverEight && (
            <div
              style={{
                marginTop: '9px',
                padding: '9px 12px',
                borderRadius: '10px',
                background: 'rgba(244,114,182,0.12)',
                border: '1px solid rgba(244,114,182,0.42)',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                gap: '8px',
                flexWrap: 'wrap',
                fontSize: '12px',
                color: '#fbcfe8',
              }}
            >
              <span>
                {isEn
                  ? `Detected ${lineCount} bars — top 8 bars are auto-activated for tight flow analysis.`
                  : `총 ${lineCount}줄이 입력되어 상위 8마디만 자동 활성화됩니다. (나머지 ${lineCount - 8}줄 제외)`}
              </span>
              <button
                type="button"
                onClick={handleTrimToEight}
                style={{
                  padding: '4px 10px',
                  borderRadius: '999px',
                  border: '1px solid rgba(244,114,182,0.55)',
                  background: 'rgba(0,0,0,0.35)',
                  color: '#f9a8d4',
                  fontSize: '11px',
                  fontWeight: 800,
                  cursor: 'pointer',
                }}
              >
                {isEn ? 'Keep Top 8 Only' : '상위 8마디로 정리'}
              </button>
            </div>
          )}

          {/* 하단 내 비트 BPM 슬라이더 바 */}
          <div
            style={{
              marginTop: '14px',
              padding: '12px 14px',
              borderRadius: '12px',
              background: '#14141a',
              border: '1px solid rgba(255,255,255,0.09)',
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
              <label htmlFor="rhyme-bpm-slider" className="control-label" style={{ marginBottom: 0 }}>
                {isEn ? 'Target Beat BPM (Syllable Flow Reference)' : '내 비트 BPM 설정 (음절 호흡 진단 기준)'}
              </label>

              <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                <input
                  type="number"
                  min={60}
                  max={180}
                  value={bpm}
                  onChange={(e) => {
                    const raw = e.target.value;
                    if (raw === '') {
                      setBpm('');
                    } else {
                      const n = Number(raw);
                      if (!Number.isNaN(n)) setBpm(n);
                    }
                  }}
                  onBlur={() => setBpm(clampBpm(bpm))}
                  aria-label={isEn ? 'Target BPM' : '목표 BPM'}
                  style={{
                    width: '62px',
                    padding: '4px 8px',
                    borderRadius: '8px',
                    border: '1px solid rgba(30,215,96,0.4)',
                    background: 'rgba(0,0,0,0.45)',
                    color: '#1ed760',
                    fontSize: '14px',
                    fontWeight: 900,
                    textAlign: 'center',
                    outline: 'none',
                  }}
                />
                <span style={{ fontSize: '12px', fontWeight: 850, color: '#e4e4e7' }}>BPM</span>
                {clampBpm(bpm) >= 136 && (
                  <span
                    style={{
                      fontSize: '10.5px',
                      fontWeight: 800,
                      color: '#38bdf8',
                      padding: '2px 7px',
                      borderRadius: '999px',
                      background: 'rgba(56,189,248,0.12)',
                      border: '1px solid rgba(56,189,248,0.32)',
                    }}
                  >
                    {isEn ? `Feel ${Math.round((clampBpm(bpm) / 2) * 10) / 10} HT` : `체감 ${Math.round((clampBpm(bpm) / 2) * 10) / 10} HT`}
                  </span>
                )}
              </div>
            </div>

            <input
              id="rhyme-bpm-slider"
              type="range"
              min={60}
              max={180}
              step={1}
              value={clampBpm(bpm)}
              onChange={(e) => setBpm(Number(e.target.value))}
              style={{ width: '100%', accentColor: '#1ed760', marginTop: '10px', cursor: 'pointer' }}
            />

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '6px', marginTop: '8px' }}>
              <div style={{ display: 'flex', gap: '5px', flexWrap: 'wrap' }}>
                {BPM_PRESETS.map((p) => {
                  const active = clampBpm(bpm) === p.bpm;
                  return (
                    <button
                      key={p.bpm}
                      type="button"
                      onClick={() => setBpm(p.bpm)}
                      style={{
                        fontSize: '10.5px',
                        fontWeight: 800,
                        padding: '3px 8px',
                        borderRadius: '999px',
                        cursor: 'pointer',
                        background: active ? 'rgba(30,215,96,0.16)' : 'rgba(255,255,255,0.04)',
                        color: active ? '#1ed760' : '#a1a1aa',
                        border: active ? '1px solid rgba(30,215,96,0.45)' : '1px solid rgba(255,255,255,0.1)',
                      }}
                    >
                      {p.label}
                    </button>
                  );
                })}
              </div>
              <span style={{ fontSize: '11px', color: '#71717a' }}>
                {isEn ? '60 – 180 BPM · Live pocket update' : '바 조절 시 플로우 밀도 실시간 반영'}
              </span>
            </div>
          </div>

          <button
            type="button"
            onClick={() => runAnalyze()}
            disabled={loading}
            className="analyze-btn"
            style={{ marginTop: '14px', marginBottom: 0 }}
          >
            {loading
              ? (isEn ? 'Diagnosing Syllables & Rhyme Fits...' : '마디별 음절 & 라임 단어 분석 중...')
              : (isEn ? 'Diagnose Syllables & Get Rhyme Words' : 'AI 음절 진단 & 라임 단어 추천받기')}
          </button>

          {error && (
            <div style={{ marginTop: '10px', fontSize: '12px', color: '#f9a8d4', fontWeight: 700 }}>
              {error}
            </div>
          )}
        </section>
      </div>
    );
  }

  // =====================================================================
  // [결과 화면] 1곡 분석과 동일한 결과 대시보드 + 하단 엔지니어링 상세 스펙 접기
  // =====================================================================
  return (
    <div className="app-stage-container result-dashboard">
      {/* ① 결과 상단 1줄 요약 배너 */}
      <div className="verified-summary-banner">
        <span style={{ color: '#1ed760', marginRight: '4px' }}>●</span>{' '}
        {isEn
          ? '82,000-Verse Trained AI · Rhyme Flow, Syllable Cadence & Word Assist Ready'
          : '82,000개 벌스 학습 AI가 라임 결·음절 호흡·추천 단어를 정리해 드렸습니다'}
      </div>

      {/* 상단 네비게이션 바 */}
      <div className="report-nav-header">
        <button
          type="button"
          className="back-to-lounge-btn"
          onClick={() => setViewStep('input')}
        >
          {isEn ? '← Edit Lyrics / Re-enter' : '← 가사 수정 · 다시 입력하기'}
        </button>

        <span
          style={{
            fontSize: '11.5px',
            fontWeight: 850,
            color: '#1ed760',
            background: 'rgba(30, 215, 96, 0.1)',
            border: '1px solid rgba(30, 215, 96, 0.32)',
            padding: '6px 12px',
            borderRadius: '999px',
          }}
        >
          {flow?.bpm} BPM · {result.active_bar_count}{isEn ? ' Bars' : '마디'}
        </span>
      </div>

      {/* 2-1. 최상단: 라임 설계도 · 형광펜 맵 & 살릴 포인트("아!") */}
      <div className="glass-panel" style={{ padding: '16px 18px', borderRadius: '14px', border: '1px solid rgba(255,255,255,0.12)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '6px', marginBottom: '10px' }}>
          <div style={{ fontSize: '13.5px', fontWeight: 900, color: '#ffffff' }}>
            {isEn ? 'Rhyme Blueprint & Color Map' : '라임 설계도 & 형광펜 맵'}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
            <button
              type="button"
              onClick={() => setShowGroupBadges((prev) => !prev)}
              style={{
                fontSize: '10.5px',
                fontWeight: 800,
                padding: '3px 9px',
                borderRadius: '999px',
                border: showGroupBadges ? '1px solid rgba(30,215,96,0.45)' : '1px solid rgba(255,255,255,0.14)',
                background: showGroupBadges ? 'rgba(30,215,96,0.12)' : 'rgba(255,255,255,0.04)',
                color: showGroupBadges ? '#1ed760' : '#a1a1aa',
                cursor: 'pointer',
              }}
            >
              {isEn
                ? `A·B Badges ${showGroupBadges ? 'ON' : 'OFF'}`
                : `A·B 라임 배지 ${showGroupBadges ? 'ON' : 'OFF'}`}
            </button>
            <span style={{ fontSize: '11px', color: '#a1a1aa' }}>
              {isEn
                ? 'Tap a bar to edit below'
                : '마디 클릭 시 아래에서 바로 수정'}
            </span>
          </div>
        </div>

        {/* 점수 없는 스타일 & 가사 인용 플로우 코멘트 배너 */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: '10px',
            flexWrap: 'wrap',
            padding: '10px 12px',
            borderRadius: '10px',
            background: 'rgba(30,215,96,0.08)',
            border: '1px solid rgba(30,215,96,0.26)',
            marginBottom: '10px',
          }}
        >
          <span
            style={{
              fontSize: '11.5px',
              fontWeight: 900,
              padding: '3px 10px',
              borderRadius: '999px',
              background: 'rgba(30,215,96,0.16)',
              border: '1px solid rgba(30,215,96,0.42)',
              color: '#1ed760',
              flexShrink: 0,
            }}
          >
            {result?.rhyme_style || (isEn ? 'Narrative Groove Flow' : '서사 · 리듬 중심 플로우')}
          </span>
          <span style={{ fontSize: '12px', fontWeight: 650, color: '#e4e4e7', lineHeight: 1.48, flex: 1, minWidth: '200px' }}>
            {result?.rhyme_comment ||
              (isEn
                ? 'Your rhyme layout and bar cadence are mapped below — tap any bar to explore matching words.'
                : '입력하신 가사의 라임 결을 정리했어요. 더 살려보고 싶은 마디를 눌러 추천 단어를 바로 확인해 보세요.')}
          </span>
        </div>

        {/* 라임 그룹 모음 설계도 칩 ([A · ㅏ-ㅕ-ㅣ] 자격이 됐어 ↔ 가격이 세서) */}
        {Array.isArray(result.rhyme_groups) && result.rhyme_groups.length > 0 && (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginBottom: '10px' }}>
            {result.rhyme_groups.map((grp) => (
              <div
                key={grp.group_id}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: '6px',
                  fontSize: '11px',
                  padding: '4px 9px',
                  borderRadius: '999px',
                  background: `${grp.color}16`,
                  border: `1px solid ${grp.color}4d`,
                  color: '#f4f4f5',
                }}
              >
                <strong style={{ color: grp.color, fontWeight: 950 }}>
                  {grp.label}{grp.vowel_pattern ? ` · [${grp.vowel_pattern}]` : ''}
                </strong>
                <span style={{ color: '#d4d4d8' }}>
                  {(grp.examples || []).slice(0, 2).join(' ↔ ')}
                </span>
              </div>
            ))}
          </div>
        )}

        <div style={{ display: 'flex', flexDirection: 'column', gap: '7px' }}>
          {(result.bars || []).map((bar) => {
            const isSelected = selectedBarIdx === bar.line_index;
            const isCliche = bar.bar_warning === 'cliche' || bar.bar_warning === 'self_rhyme';
            const hasSpot = (result.upgrade_spots || []).some((sp) => sp.bar_index === bar.line_index);

            return (
              <button
                key={bar.line_index}
                type="button"
                onClick={() => setSelectedBarIdx(bar.line_index)}
                style={{
                  width: '100%',
                  textAlign: 'left',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: '10px',
                  padding: '10px 12px',
                  borderRadius: '11px',
                  cursor: 'pointer',
                  background: isSelected
                    ? 'rgba(30,215,96,0.10)'
                    : 'rgba(255,255,255,0.03)',
                  border: isSelected
                    ? '1.5px solid rgba(30,215,96,0.6)'
                    : bar.has_wildcard
                      ? '1px dashed rgba(244,114,182,0.55)'
                      : '1px solid rgba(255,255,255,0.08)',
                  color: '#f4f4f5',
                  transition: 'all 0.14s ease',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', minWidth: 0, flex: 1 }}>
                  <span
                    style={{
                      fontSize: '10.5px',
                      fontWeight: 900,
                      color: bar.group_color || '#71717a',
                      minWidth: '20px',
                      flexShrink: 0,
                    }}
                  >
                    {String(bar.line_index + 1).padStart(2, '0')}
                  </span>
                  <span style={{ fontSize: '13.5px', lineHeight: 1.55, wordBreak: 'keep-all', whiteSpace: 'pre-wrap' }}>
                    {renderHighlightedBar(bar.text, bar.spans, showGroupBadges)}
                  </span>
                </div>

                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexShrink: 0 }}>
                  {bar.has_wildcard && (
                    <span style={{ fontSize: '10px', fontWeight: 900, padding: '2px 7px', borderRadius: '999px', background: 'rgba(244,114,182,0.18)', color: '#f9a8d4', border: '1px solid rgba(244,114,182,0.45)' }}>
                      {isEn ? '? Pick' : '? 단어추천'}
                    </span>
                  )}
                  {isCliche && !bar.has_wildcard && (
                    <span style={{ fontSize: '10px', fontWeight: 900, padding: '2px 7px', borderRadius: '999px', background: 'rgba(244,114,182,0.16)', color: '#f9a8d4', border: '1px solid rgba(244,114,182,0.4)' }}>
                      {bar.bar_warning === 'self_rhyme' ? (isEn ? 'Repeat' : '동일어반복') : (isEn ? 'Tail Only' : '어미반복')}
                    </span>
                  )}
                  {!bar.has_wildcard && !isCliche && hasSpot && (
                    <span style={{ fontSize: '10px', fontWeight: 800, padding: '2px 7px', borderRadius: '999px', background: 'rgba(56,189,248,0.14)', color: '#7dd3fc', border: '1px solid rgba(56,189,248,0.35)' }}>
                      {isEn ? 'Idea' : '포인트'}
                    </span>
                  )}
                  <span
                    style={{
                      fontSize: '10.5px',
                      fontWeight: 850,
                      padding: '3px 8px',
                      borderRadius: '999px',
                      background: 'rgba(0,0,0,0.4)',
                      border: '1px solid rgba(255,255,255,0.12)',
                      color: '#d4d4d8',
                    }}
                  >
                    {bar.syllable_count}{isEn ? ' syl' : '음절'}
                  </span>
                </div>
              </button>
            );
          })}
        </div>

        {/* 💡 여기서 라임을 더 살려볼 수도 있어요 (선택적 영감 포인트) */}
        {Array.isArray(result.upgrade_spots) && result.upgrade_spots.length > 0 && (
          <div
            style={{
              marginTop: '11px',
              padding: '11px 13px',
              borderRadius: '11px',
              background: 'rgba(56,189,248,0.07)',
              border: '1px solid rgba(56,189,248,0.28)',
              display: 'flex',
              flexDirection: 'column',
              gap: '8px',
            }}
          >
            <div style={{ fontSize: '12px', fontWeight: 900, color: '#7dd3fc' }}>
              {isEn ? 'Optional Spots Where You Can Sharpen the Rhyme' : '여기서 라임을 더 살려볼 수도 있어요'}
            </div>
            {result.upgrade_spots.map((spot) => (
              <div
                key={`${spot.bar_index}_${spot.tag}`}
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: '10px',
                  flexWrap: 'wrap',
                  padding: '8px 10px',
                  borderRadius: '9px',
                  background: 'rgba(0,0,0,0.3)',
                  border: '1px solid rgba(255,255,255,0.07)',
                }}
              >
                <div style={{ flex: 1, minWidth: '210px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap', marginBottom: '3px' }}>
                    <span
                      style={{
                        fontSize: '10px',
                        fontWeight: 900,
                        padding: '2px 7px',
                        borderRadius: '999px',
                        background: 'rgba(244,114,182,0.16)',
                        color: '#f9a8d4',
                        border: '1px solid rgba(244,114,182,0.38)',
                      }}
                    >
                      {String(spot.bar_index + 1).padStart(2, '0')} · {spot.tag}
                    </span>
                    {spot.target_vowel && (
                      <span style={{ fontSize: '10.5px', fontWeight: 800, color: '#38bdf8' }}>
                        [{spot.target_vowel}]
                      </span>
                    )}
                  </div>
                  <div style={{ fontSize: '12px', color: '#e4e4e7', lineHeight: 1.45 }}>
                    {spot.aha_message}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => handleJumpToSuggestions(spot.bar_index)}
                  style={{
                    fontSize: '11px',
                    fontWeight: 900,
                    padding: '6px 11px',
                    borderRadius: '999px',
                    border: '1px solid rgba(56,189,248,0.48)',
                    background: 'rgba(56,189,248,0.15)',
                    color: '#7dd3fc',
                    cursor: 'pointer',
                    flexShrink: 0,
                  }}
                >
                  {isEn ? `See Words for Bar ${spot.bar_index + 1} ↓` : `${spot.bar_index + 1}번 마디 추천 단어 보기 ↓`}
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 2-2. 중단: 선택된 마디 원클릭 라임 단어 추천 칩 패널 */}
      {selectedBar && Array.isArray(selectedBar.suggestions) && selectedBar.suggestions.length > 0 && (
        <div
          ref={suggestionCardRef}
          className="glass-panel"
          style={{
            padding: '15px 17px',
            borderRadius: '14px',
            background: 'linear-gradient(135deg, rgba(244,114,182,0.10) 0%, rgba(30,215,96,0.08) 100%)',
            border: '1px solid rgba(244,114,182,0.4)',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px', marginBottom: '10px' }}>
            <div>
              <div style={{ fontSize: '13.5px', fontWeight: 900, color: '#ffffff' }}>
                {isEn
                  ? `Bar ${selectedBar.line_index + 1} · One-Click Rhyme Word Suggestions`
                  : `${selectedBar.line_index + 1}번 마디 · 원클릭 라임 단어 추천`}
              </div>
              <div style={{ fontSize: '11.5px', color: '#f9a8d4', marginTop: '3px' }}>
                {isEn
                  ? `Target Phonetics: ${localizeAnchorLabel(selectedBar.anchor_label, true)} · Click a chip to swap immediately`
                  : `추천 기준: ${localizeAnchorLabel(selectedBar.anchor_label, false)} · 단어를 누르면 해당 마디 끝에 즉시 치환됩니다`}
              </div>
            </div>

            {undoLyrics && (
              <button
                type="button"
                onClick={handleUndo}
                style={{
                  padding: '5px 11px',
                  borderRadius: '999px',
                  border: '1px solid rgba(255,255,255,0.2)',
                  background: 'rgba(0,0,0,0.45)',
                  color: '#e4e4e7',
                  fontSize: '11px',
                  fontWeight: 800,
                  cursor: 'pointer',
                }}
              >
                {isEn ? 'Undo Last Swap' : '직전 치환 되돌리기'}
              </button>
            )}
          </div>

          {/* 대상 마디 전환 칩 */}
          <div style={{ display: 'flex', gap: '5px', flexWrap: 'wrap', marginBottom: '10px' }}>
            {(result.bars || []).map((bar) => {
              const active = selectedBar.line_index === bar.line_index;
              const needsAttention = bar.has_wildcard || bar.bar_warning === 'cliche' || bar.bar_warning === 'self_rhyme';
              return (
                <button
                  key={bar.line_index}
                  type="button"
                  onClick={() => setSelectedBarIdx(bar.line_index)}
                  style={{
                    padding: '3px 9px',
                    borderRadius: '999px',
                    fontSize: '11px',
                    fontWeight: 850,
                    cursor: 'pointer',
                    background: active
                      ? '#1ed760'
                      : needsAttention
                        ? 'rgba(244,114,182,0.14)'
                        : 'rgba(255,255,255,0.05)',
                    color: active ? '#04130a' : needsAttention ? '#f9a8d4' : '#a1a1aa',
                    border: active
                      ? '1px solid #1ed760'
                      : needsAttention
                        ? '1px solid rgba(244,114,182,0.42)'
                        : '1px solid rgba(255,255,255,0.1)',
                  }}
                >
                  {String(bar.line_index + 1).padStart(2, '0')}
                  {bar.has_wildcard ? ' ?' : ''}
                </button>
              );
            })}
          </div>

          {/* 현재 선택된 마디 미리보기 */}
          <div
            style={{
              fontSize: '12.5px',
              color: '#e4e4e7',
              background: 'rgba(0,0,0,0.34)',
              border: '1px solid rgba(255,255,255,0.08)',
              borderRadius: '9px',
              padding: '8px 11px',
              marginBottom: '10px',
              lineHeight: 1.45,
            }}
          >
            “{selectedBar.text}”
          </div>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
            {selectedBar.suggestions.map((word) => (
              <button
                key={word}
                type="button"
                disabled={loading}
                onClick={() => handleApplySuggestion(selectedBar.line_index, word)}
                style={{
                  padding: '8px 14px',
                  borderRadius: '999px',
                  border: '1px solid rgba(30,215,96,0.5)',
                  background: 'rgba(30,215,96,0.14)',
                  color: '#1ed760',
                  fontSize: '12.5px',
                  fontWeight: 900,
                  cursor: loading ? 'wait' : 'pointer',
                  opacity: loading ? 0.65 : 1,
                }}
              >
                + {word}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* 2-3. 하단: 음절 균형 & BPM 플로우 밀도 진단 */}
      <div
        className="glass-panel"
        style={{
          padding: '16px 18px',
          borderRadius: '14px',
          border: '1px solid rgba(255,255,255,0.12)',
          display: 'flex',
          flexDirection: 'column',
          gap: '11px',
        }}
      >
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
          <span style={{ fontSize: '13.5px', fontWeight: 900, color: '#ffffff' }}>
            {isEn ? 'Syllable Cadence & BPM Flow Diagnosis' : '음절 균형 & BPM 플로우 밀도 진단'}
          </span>
          <span
            style={{
              fontSize: '10.5px',
              fontWeight: 900,
              padding: '3px 9px',
              borderRadius: '999px',
              color: flow?.pocket_color || '#1ed760',
              background: `${flow?.pocket_color || '#1ed760'}1d`,
              border: `1px solid ${flow?.pocket_color || '#1ed760'}50`,
            }}
          >
            {flow?.pocket_badge}
          </span>
        </div>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(115px, 1fr))', gap: '7px' }}>
          <div style={{ padding: '9px 8px', borderRadius: '9px', background: 'rgba(255,255,255,0.03)', textAlign: 'center' }}>
            <div style={{ fontSize: '10px', color: '#a1a1aa' }}>{isEn ? 'Ref BPM' : '적용 BPM'}</div>
            <strong style={{ fontSize: '14px', color: '#ffffff' }}>
              {flow?.bpm}
              {flow?.halftime_applied ? (
                <span style={{ fontSize: '10px', color: '#38bdf8', display: 'block' }}>({flow.effective_bpm} HT)</span>
              ) : null}
            </strong>
          </div>
          <div style={{ padding: '9px 8px', borderRadius: '9px', background: 'rgba(255,255,255,0.03)', textAlign: 'center' }}>
            <div style={{ fontSize: '10px', color: '#a1a1aa' }}>{isEn ? 'Syl / Sec' : '초당 음절'}</div>
            <strong style={{ fontSize: '14px', color: flow?.pocket_color || '#1ed760' }}>{flow?.syllables_per_sec}</strong>
          </div>
          <div style={{ padding: '9px 8px', borderRadius: '9px', background: 'rgba(255,255,255,0.03)', textAlign: 'center' }}>
            <div style={{ fontSize: '10px', color: '#a1a1aa' }}>{isEn ? 'Avg / Bar' : '마디 평균 음절'}</div>
            <strong style={{ fontSize: '14px', color: '#e4e4e7' }}>
              {flow?.mean_syllables_per_bar}{isEn ? ' syl' : '음절'}
            </strong>
          </div>
          <div style={{ padding: '9px 8px', borderRadius: '9px', background: 'rgba(255,255,255,0.03)', textAlign: 'center' }}>
            <div style={{ fontSize: '10px', color: '#a1a1aa' }}>{isEn ? 'Cadence Balance' : '마디 음절 균형'}</div>
            <strong style={{ fontSize: '13.5px', color: (feats?.syllable_count_cv ?? 0) >= 0.28 ? '#fbbf24' : '#1ed760' }}>
              {(feats?.syllable_count_cv ?? 0) >= 0.28
                ? (isEn ? 'High Variance' : '편차 큼')
                : (isEn ? 'Balanced' : '균형 안정')}
            </strong>
          </div>
        </div>

        {/* 결과 화면에서도 바로 BPM을 조절해 실시간 포켓 변화를 확인하는 컴팩트 슬라이더 */}
        <div
          style={{
            padding: '8px 10px',
            borderRadius: '9px',
            background: 'rgba(0,0,0,0.28)',
            border: '1px solid rgba(255,255,255,0.06)',
            display: 'flex',
            alignItems: 'center',
            gap: '10px',
            flexWrap: 'wrap',
          }}
        >
          <span style={{ fontSize: '11px', fontWeight: 800, color: '#a1a1aa', flexShrink: 0 }}>
            {isEn ? 'Adjust Beat BPM' : 'BPM 실시간 조절'}
          </span>
          <input
            type="range"
            min={60}
            max={180}
            step={1}
            value={clampBpm(bpm)}
            onChange={(e) => setBpm(Number(e.target.value))}
            aria-label={isEn ? 'Adjust BPM live' : '결과 화면 BPM 실시간 조절'}
            style={{ flex: 1, minWidth: '140px', accentColor: '#1ed760', cursor: 'pointer' }}
          />
          <strong style={{ fontSize: '12px', color: '#1ed760', minWidth: '58px', textAlign: 'right' }}>
            {clampBpm(bpm)} BPM
          </strong>
        </div>
      </div>

      {/* ⑤ 하단 기술적 신뢰 장치: 1곡 분석과 동일한 엔지니어링 상세 스펙 접이식 토글 */}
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
                <p>• <strong>Training Corpus:</strong> Built from <strong>7,127 curated hip-hop tracks</strong> (85% KR · 15% US) and <strong>82,000 verse patterns</strong> with an anonymized phonetic rhyme lexicon.</p>
                <p>• <strong>KR/EN Pronunciation Engine:</strong> Evaluates real spoken pronunciation (<strong>Korean liaison · nasalization · palatalization + English CMU dictionary</strong>) with <strong>32D phoneme embeddings</strong> to catch multisyllabic and cross-lingual rhymes.</p>
                <p>• <strong>Songwriting Assist:</strong> Distinguishes grammatical-ending echoes from core stem rhymes, checks bar-by-bar syllable balance, and recommends rhyme words matching surrounding phonetics.</p>
              </>
            ) : (
              <>
                <p>• <strong>학습 데이터:</strong> 실제 힙합 <strong>7,127곡(국힙 85% · 미힙 15%)</strong>에서 정제한 <strong>82,000개 벌스 패턴</strong>과 익명 운율 사전을 기반으로 합니다.</p>
                <p>• <strong>한·영 실제 발음 엔진:</strong> 표기 글자가 아닌 <strong>실제 발음(연음·비음화·구개음화 + 영어 CMU 발음사전)</strong>과 <strong>32차원 음운 임베딩</strong>으로 띄어쓰기를 넘나드는 다음절·한영 교차 라임까지 찾아냅니다.</p>
                <p>• <strong>작사 어시스트:</strong> <code>~했어 / ~됐어</code> 같은 단순 어미 반복을 구분하고, 마디별 음절 호흡과 앞뒤 운율에 맞는 추천 단어를 제안합니다.</p>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
