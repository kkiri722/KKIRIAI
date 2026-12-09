export const HISTORY_STORAGE_KEY = 'anr_studio_history';
export const MAX_HISTORY_ITEMS = 20;

const GENERIC_STEMS = new Set([
  'track',
  'audio',
  'demo',
  'song',
  'untitled',
  'music',
  'sample',
  '음원',
  '녹음',
  '샘플',
  '데모',
  '트랙',
]);

const round1 = (val) => {
  const num = Number(val);
  return Number.isFinite(num) ? Math.round(num * 10) / 10 : 0;
};

/**
 * Formats a Date, timestamp, or ISO string as "MM.DD HH:mm".
 */
export function formatHistoryDateLabel(dateInput = new Date()) {
  const d = dateInput instanceof Date ? dateInput : new Date(dateInput);
  if (Number.isNaN(d.getTime())) return '';
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  const dd = String(d.getDate()).padStart(2, '0');
  const hh = String(d.getHours()).padStart(2, '0');
  const min = String(d.getMinutes()).padStart(2, '0');
  return `${mm}.${dd} ${hh}:${min}`;
}

/**
 * Strips extensions, trailing version/mix tags, and dates to extract the core track title stem.
 */
export function normalizeTrackStem(fileName = '') {
  const baseNoExt = String(fileName || '')
    .normalize('NFC')
    .replace(/\.[^/.]+$/, '')
    .toLowerCase()
    .trim();

  if (!baseNoExt) return '';

  let s = baseNoExt;
  let prev = null;
  const trailingBracketTag = /\s*[([][^()[\]]*[)\]]\s*$/;
  const trailingVersionToken =
    /(?:[_\s.-]+)(?:v\d+(?:\.\d+)?|ver\.?\s*\d*|version\s*\d*|mix\s*\d*|master(?:ed)?\s*\d*|remaster(?:ed)?\s*\d*|demo\s*\d*|rough\s*\d*|edit\s*\d*|bounce\s*\d*|rev\s*\d*|final\s*\d*|real\s*final|(?:믹스|믹싱|마스터(?:링)?|데모|수정(?:본)?|최종(?:본)?|진짜최종|완성(?:본)?)+(?:\s*\d*)?|20\d{6}|\d{6})\s*$/i;

  while (s !== prev) {
    prev = s;
    const withoutBracket = s.replace(trailingBracketTag, '').trim();
    if (withoutBracket) s = withoutBracket;
    const withoutToken = s.replace(trailingVersionToken, '').trim();
    if (withoutToken) s = withoutToken;
  }

  s = s.replace(/[_\s.-]+/g, ' ').trim();
  return s || baseNoExt.replace(/[_\s.-]+/g, ' ').trim();
}

/**
 * Extracts normalized numeric metrics from an analysis report payload.
 */
export function extractMetrics(reportData) {
  const overall = round1(
    reportData?.dual_scores?.genre_score ??
      reportData?.dual_brain?.final_hit_score ??
      0
  );
  const globalScore = round1(
    reportData?.dual_scores?.global_score ?? overall
  );
  const structure = round1(
    reportData?.dual_scores?.engine_a_score ??
      reportData?.engine_a_score ??
      reportData?.dual_brain?.left_brain_ml?.score ??
      overall
  );
  const sound = round1(
    reportData?.dual_scores?.engine_b_score ??
      reportData?.engine_b_score ??
      reportData?.dual_brain?.right_brain_dl?.score ??
      72
  );
  const feat = reportData?.extracted_features || {};
  const tempo = Number(feat.tempo ?? 0) || 0;
  const key = feat.key;
  const mode = feat.mode;
  const durationSec = Number(feat.duration_ms ?? 0) / 1000;
  const loudness = round1(feat.loudness ?? -9);
  const energy = Math.round(Number(feat.energy ?? 0.5) * 100);
  const groove = Math.round(Number(feat.danceability ?? 0.5) * 100);
  const lowMudRaw = feat?.spectral_profile?.low_mud_pct;
  const lowMud =
    lowMudRaw !== undefined && lowMudRaw !== null ? round1(lowMudRaw) : null;

  const numOrNull = (v) => {
    if (v === undefined || v === null || v === '') return null;
    const n = Number(v);
    return Number.isFinite(n) ? n : null;
  };
  const meter = reportData?.studio_metering || feat?.studio_metering || {};
  const truePeakDb = numOrNull(meter?.true_peak?.true_peak_dbtp);
  const integratedLufs =
    numOrNull(meter?.loudness_standard?.integrated_lufs) ?? numOrNull(feat.loudness);
  const low120Phase = numOrNull(meter?.stereo_phase?.low_120hz_phase_corr);
  const monoStatus = meter?.stereo_phase?.mono_status || null;
  const vocalToMudDb = numOrNull(meter?.vocal_pocket?.vocal_to_mud_db);
  const vocalPocketStatus = meter?.vocal_pocket?.vocal_pocket_status || null;
  const crestDb = numOrNull(feat?.spectral_profile?.crest_factor_db);

  return {
    overall,
    globalScore,
    structure,
    sound,
    tempo,
    key,
    mode,
    durationSec,
    loudness,
    energy,
    groove,
    lowMud,
    truePeakDb,
    integratedLufs,
    low120Phase,
    monoStatus,
    vocalToMudDb,
    vocalPocketStatus,
    crestDb,
    isInstrumental: Boolean(reportData?.is_instrumental),
  };
}

function buildRevisionChecklist(cur, prev, isEn) {
  const fmtDb = (v) => `${v > 0 ? '+' : ''}${v.toFixed(1)}`;
  const items = [];

  if (prev.truePeakDb !== null && prev.truePeakDb > -1.0 && cur.truePeakDb !== null) {
    const solved = cur.truePeakDb <= -1.0;
    const improved = cur.truePeakDb <= prev.truePeakDb - 0.25;
    items.push({
      id: 'true_peak',
      solved,
      improved,
      label: isEn ? 'True-Peak Clipping Guard' : '트루피크 클리핑 해소',
      detail: isEn
        ? `${fmtDb(prev.truePeakDb)} → ${fmtDb(cur.truePeakDb)} dBTP (${solved ? 'Passed ≤ -1.0' : 'Target ≤ -1.0'})`
        : `${fmtDb(prev.truePeakDb)} → ${fmtDb(cur.truePeakDb)} dBTP (${solved ? '-1.0 이하 통과' : '권장 -1.0 이하'})`,
    });
  }

  const mudThreshold = prev.isInstrumental ? 32.0 : 30.0;
  const hasVocalMudIssue =
    (!prev.isInstrumental &&
      (prev.vocalPocketStatus === 'LOW_MID_MUD_MASKING' ||
        prev.vocalPocketStatus === 'VOCAL_MASKED_BY_SIDES')) ||
    (prev.lowMud !== null && prev.lowMud > mudThreshold);

  if (hasVocalMudIssue) {
    if (prev.lowMud !== null && cur.lowMud !== null) {
      const diff = round1(cur.lowMud - prev.lowMud);
      const solved =
        cur.lowMud <= mudThreshold ||
        diff <= -2.0 ||
        (!cur.isInstrumental && cur.vocalPocketStatus === 'FORWARD_CLEAR_POCKET');
      const improved = diff <= -0.8;
      items.push({
        id: 'low_mud',
        solved,
        improved,
        label: isEn ? 'Low-Mid Mud & Vocal Pocket' : '저중역(200~500Hz) 먹먹함',
        detail: isEn
          ? `${prev.lowMud.toFixed(1)}% → ${cur.lowMud.toFixed(1)}% (${diff > 0 ? `+${diff}` : diff}%p)`
          : `${prev.lowMud.toFixed(1)}% → ${cur.lowMud.toFixed(1)}% (${diff > 0 ? `+${diff}` : diff}%p)`,
      });
    } else if (prev.vocalToMudDb !== null && cur.vocalToMudDb !== null) {
      const diff = round1(cur.vocalToMudDb - prev.vocalToMudDb);
      const solved = cur.vocalPocketStatus === 'FORWARD_CLEAR_POCKET' || diff >= 1.2;
      items.push({
        id: 'vocal_pocket',
        solved,
        improved: diff >= 0.4,
        label: isEn ? 'Vocal Pocket Clarity' : '보컬 포켓 선명도',
        detail: `${prev.vocalToMudDb.toFixed(1)} → ${cur.vocalToMudDb.toFixed(1)} dB (${diff > 0 ? `+${diff}` : diff}dB)`,
      });
    }
  }

  if (
    prev.low120Phase !== null &&
    (prev.low120Phase < 0.7 || prev.monoStatus === 'CRITICAL_PHASE_CANCEL') &&
    cur.low120Phase !== null
  ) {
    const solved = cur.low120Phase >= 0.7 && cur.monoStatus !== 'CRITICAL_PHASE_CANCEL';
    const improved = cur.low120Phase - prev.low120Phase >= 0.06;
    items.push({
      id: 'low_phase',
      solved,
      improved,
      label: isEn ? 'Sub-120Hz Mono Phase' : '120Hz 이하 저역 위상',
      detail: isEn
        ? `${prev.low120Phase.toFixed(2)} → ${cur.low120Phase.toFixed(2)} (${solved ? 'Mono-safe' : 'Target 0.70+'})`
        : `${prev.low120Phase.toFixed(2)} → ${cur.low120Phase.toFixed(2)} (${solved ? '모노 호환 안정' : '권장 0.70+'})`,
    });
  }

  if (prev.integratedLufs !== null && cur.integratedLufs !== null) {
    if (prev.integratedLufs < -13.0) {
      const solved = cur.integratedLufs >= -13.0 && cur.integratedLufs <= -6.0;
      const improved = cur.integratedLufs - prev.integratedLufs >= 0.8;
      items.push({
        id: 'loudness_low',
        solved,
        improved,
        label: isEn ? 'Streaming Loudness Boost' : '스트리밍 음압 보정',
        detail: isEn
          ? `${prev.integratedLufs.toFixed(1)} → ${cur.integratedLufs.toFixed(1)} LUFS (${solved ? 'Stream-ready' : 'Target ≥ -13'})`
          : `${prev.integratedLufs.toFixed(1)} → ${cur.integratedLufs.toFixed(1)} LUFS (${solved ? '기준 진입' : '목표 -13 이상'})`,
      });
    } else if (prev.integratedLufs > -6.5) {
      const solved = cur.integratedLufs <= -7.0 || (cur.crestDb !== null && cur.crestDb >= 7.0);
      items.push({
        id: 'loudness_crush',
        solved,
        improved: cur.integratedLufs < prev.integratedLufs - 0.5,
        label: isEn ? 'Ease Over-Limiting Punch' : '과도한 리미팅 완화',
        detail: `${prev.integratedLufs.toFixed(1)} → ${cur.integratedLufs.toFixed(1)} LUFS`,
      });
    }
  }

  const trimmed = items.slice(0, 3);
  const resolvedCount = trimmed.filter((i) => i.solved).length;
  return {
    items: trimmed,
    totalCount: trimmed.length,
    resolvedCount,
    remainingCount: trimmed.length - resolvedCount,
  };
}

/**
 * Finds the best matching earlier version from history using normalized title stem
 * and musical skeleton (BPM, Key/Mode, Duration).
 */
export function findBestPreviousMatch(
  currentData,
  historyList = [],
  currentEntryId = null
) {
  if (!currentData || !Array.isArray(historyList) || historyList.length === 0) {
    return null;
  }

  let candidates;
  if (currentEntryId !== null && currentEntryId !== undefined) {
    const idx = historyList.findIndex(
      (h) => String(h.id) === String(currentEntryId)
    );
    candidates =
      idx >= 0
        ? historyList.slice(idx + 1)
        : historyList.filter((h) => h?.data && h.data !== currentData);
  } else {
    candidates = historyList.filter((h) => h?.data && h.data !== currentData);
  }

  const cur = extractMetrics(currentData);
  const stem1 = normalizeTrackStem(currentData?.file_name);

  let best = null;

  for (const cand of candidates) {
    if (!cand?.data) continue;
    const candM = extractMetrics(cand.data);
    const stem2 = normalizeTrackStem(cand.data?.file_name);
    const isGeneric = GENERIC_STEMS.has(stem1) || GENERIC_STEMS.has(stem2);

    let stemScore = 0;
    if (stem1 && stem2 && stem1 === stem2) {
      stemScore = isGeneric ? 25 : 55;
    } else if (
      !isGeneric &&
      Math.min(stem1.length, stem2.length) >= 3 &&
      (stem1.includes(stem2) || stem2.includes(stem1))
    ) {
      stemScore = 42;
    }

    const hasTempo = cur.tempo > 0 && candM.tempo > 0;
    const tempoDiff = hasTempo ? Math.abs(cur.tempo - candM.tempo) : Infinity;
    let tempoMatch = 0;
    if (tempoDiff <= 1.5) {
      tempoMatch = 2;
    } else if (
      tempoDiff <= 3.5 ||
      (hasTempo &&
        Math.min(
          Math.abs(2 * cur.tempo - candM.tempo),
          Math.abs(cur.tempo - 2 * candM.tempo)
        ) <= 2.5)
    ) {
      tempoMatch = 1;
    }

    const hasKeys =
      cur.key !== undefined &&
      cur.key !== null &&
      candM.key !== undefined &&
      candM.key !== null &&
      cur.mode !== undefined &&
      cur.mode !== null &&
      candM.mode !== undefined &&
      candM.mode !== null;
    let keyMatch = 0;
    if (hasKeys) {
      if (cur.key === candM.key && cur.mode === candM.mode) {
        keyMatch = 2;
      } else if (
        (cur.mode !== candM.mode &&
          ((cur.mode === 1 && (cur.key + 9) % 12 === candM.key) ||
            (candM.mode === 1 && (candM.key + 9) % 12 === cur.key))) ||
        cur.key === candM.key
      ) {
        keyMatch = 1;
      }
    }

    const durDiff =
      cur.durationSec > 0 && candM.durationSec > 0
        ? Math.abs(cur.durationSec - candM.durationSec)
        : null;

    const titleEligible =
      stemScore >= 42 &&
      (tempoMatch >= 1 ||
        keyMatch >= 1 ||
        (durDiff !== null && durDiff <= 15) ||
        (stemScore >= 55 && tempoDiff <= 15));

    const dnaEligible =
      stemScore < 42 &&
      tempoMatch === 2 &&
      keyMatch >= 1 &&
      durDiff !== null &&
      durDiff <= 4.5;

    if (!titleEligible && !dnaEligible) continue;

    const matchReason = titleEligible ? 'title_and_dna' : 'audio_dna';
    const combined =
      stemScore +
      tempoMatch * 12 +
      keyMatch * 8 +
      (durDiff !== null && durDiff <= 4.5
        ? 10
        : durDiff !== null && durDiff <= 15
          ? 4
          : 0) +
      (titleEligible ? 20 : 0);

    if (
      !best ||
      (best.matchReason === 'audio_dna' && matchReason === 'title_and_dna') ||
      (best.matchReason === matchReason && combined > best.combined + 20)
    ) {
      best = { entry: cand, matchReason, combined };
    }
  }

  return best ? { entry: best.entry, matchReason: best.matchReason } : null;
}

/**
 * Builds metric deltas and a KKIRI producer growth comment comparing current vs. previous entry.
 */
export function buildGrowthComparison(currentData, prevEntry, lang = 'ko', options = {}) {
  if (!currentData || !prevEntry?.data) return null;

  const cur = extractMetrics(currentData);
  const prev = extractMetrics(prevEntry.data);

  const overallDelta = round1(cur.overall - prev.overall);
  const structureDelta = round1(cur.structure - prev.structure);
  const soundDelta = round1(cur.sound - prev.sound);
  const globalDelta = round1(cur.globalScore - prev.globalScore);
  const loudnessDelta = round1(cur.loudness - prev.loudness);
  const energyDelta = cur.energy - prev.energy;
  const grooveDelta = cur.groove - prev.groove;
  const lowMudDelta =
    cur.lowMud !== null && prev.lowMud !== null
      ? round1(cur.lowMud - prev.lowMud)
      : null;

  const isEn = lang === 'en';
  const includeChecklist = options?.includeChecklist !== false;
  const revisionChecklist = includeChecklist ? buildRevisionChecklist(cur, prev, isEn) : null;
  let kkiriComment;

  if (overallDelta >= 3) {
    if (soundDelta >= 2) {
      kkiriComment = isEn
        ? `Huge leap! Mixing & Sound Quality jumped +${soundDelta} pts (${prev.loudness}dB → ${cur.loudness}dB), making the master noticeably more chart-ready.`
        : `사운드 완성도가 +${soundDelta}점이나 올라가면서(음압 ${prev.loudness}dB → ${cur.loudness}dB) 곡 체급이 확 살아났어요! 아주 좋은 방향의 수정입니다.`;
    } else if (Math.abs(loudnessDelta) >= 0.8) {
      kkiriComment = isEn
        ? `Strong progress (+${overallDelta} pts)! Adjusting loudness (${prev.loudness}dB → ${cur.loudness}dB) helped your chorus cut through cleanly.`
        : `이전 버전보다 +${overallDelta}점 상승했어요! 음압 밸런스(${prev.loudness}dB → ${cur.loudness}dB)를 잡으면서 존재감이 훨씬 선명해졌습니다.`;
    } else if (structureDelta >= 2) {
      kkiriComment = isEn
        ? `Great arrangement upgrade! Songcraft & Structure rose +${structureDelta} pts, tightening the commercial pacing.`
        : `작곡·편곡 구조 점수가 +${structureDelta}점 상승하며 전체 진행과 밀도가 훨씬 단단해졌어요!`;
    } else {
      kkiriComment = isEn
        ? `Awesome growth (+${overallDelta} pts)! Both mix balance and groove tightened up compared to your previous bounce.`
        : `이전 버전 대비 종합 +${overallDelta}점이나 성장했어요! 전반적인 믹스 밸런스와 펀치감이 확실히 좋아졌습니다.`;
    }
  } else if (overallDelta > 0) {
    kkiriComment = isEn
      ? `Steady climb (+${overallDelta} pts)! Check the #1 prescription in AI Sound Doctor below to unlock the next big jump.`
      : `조금씩 +${overallDelta}점 상승 중이에요! 아래 AI 사운드 닥터의 1순위 처방까지 반영하면 점수 폭이 더 크게 뛸 거예요.`;
  } else if (overallDelta === 0) {
    const shiftText =
      Math.abs(loudnessDelta) >= 0.3
        ? isEn
          ? `Loudness shifted (${prev.loudness}dB → ${cur.loudness}dB)`
          : `음압이 ${prev.loudness}dB → ${cur.loudness}dB로 조정되었고`
        : isEn
          ? `Energy shifted by ${energyDelta >= 0 ? `+${energyDelta}` : energyDelta}%p`
          : `에너지 변화(${energyDelta >= 0 ? `+${energyDelta}` : energyDelta}%p)가 감지되었고`;
    kkiriComment = isEn
      ? `Overall score held steady (${cur.overall} pts). ${shiftText} while keeping the same commercial tier.`
      : `${shiftText}, 종합 점수는 ${cur.overall}점으로 안정적으로 유지되고 있습니다.`;
  } else {
    const dropReasons = [];
    if (soundDelta <= -1.5) {
      dropReasons.push(
        isEn ? `mixing clarity (${soundDelta} pts)` : `사운드 완성도(${soundDelta}점)`
      );
    }
    if (energyDelta <= -4) {
      dropReasons.push(
        isEn ? `track energy (${energyDelta}%p)` : `트랙 에너지(${energyDelta}%p)`
      );
    }
    if (loudnessDelta <= -1.0) {
      dropReasons.push(
        isEn ? `loudness (${prev.loudness}dB → ${cur.loudness}dB)` : `음압(${prev.loudness}dB → ${cur.loudness}dB)`
      );
    }
    const detail =
      dropReasons.length > 0
        ? isEn
          ? `Check whether heavy limiting or EQ cuts affected ${dropReasons.join(', ')}.`
          : `${dropReasons.join(', ')} 부분이 이전 버전보다 내려갔어요. 과한 리미팅이나 EQ 컷이 없었는지 확인해 보세요.`
        : isEn
          ? `Compare dynamics and tonal balance against your previous bounce to see if the earlier master hit harder.`
          : `이전 버전과 다이내믹·톤 밸런스를 비교해 보며 어느 쪽이 더 시원하게 뚫고 나오는지 체크해 보세요.`;

    kkiriComment = isEn
      ? `Slightly lower than the previous bounce (${overallDelta} pts). ${detail}`
      : `직전 버전보다 ${overallDelta}점 내려갔어요. ${detail}`;
  }

  return {
    cur,
    prev,
    overallDelta,
    structureDelta,
    soundDelta,
    globalDelta,
    loudnessDelta,
    energyDelta,
    grooveDelta,
    lowMudDelta,
    revisionChecklist,
    kkiriComment,
  };
}
