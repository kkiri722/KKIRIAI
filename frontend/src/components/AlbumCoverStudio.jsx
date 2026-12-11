import React, { useState, useMemo, useEffect, useRef } from 'react';
import { getFreshAccessToken } from '../supabaseClient';
import ShellConfirmModal from './ShellConfirmModal';

const API_BASE_URL =
  import.meta.env.VITE_COVER_API_URL ||
  import.meta.env.VITE_API_URL ||
  'https://kkiri722-kkiri722-hit-backend.hf.space';
const PAYWALL_ENABLED = String(import.meta.env.VITE_ENABLE_PAYWALL).toLowerCase() === 'true';

const ART_STYLES = [
  { id: 'y2k_chrome', label: '3D 크롬/Y2K', emoji: '💿', colors: ['#c7d2fe', '#38bdf8', '#e879f9'] },
  { id: 'analog_film', label: '아날로그 필름 실사', emoji: '📷', colors: ['#f59e0b', '#b45309', '#78716c'] },
  { id: 'emotional_anime', label: '감성 일러스트', emoji: '🌙', colors: ['#a78bfa', '#38bdf8', '#f9a8d4'] },
  { id: 'minimal_typo', label: '미니멀 타이포', emoji: '▫️', colors: ['#f4f4f5', '#18181b', '#1ed760'] },
  { id: 'dark_cyberpunk', label: '다크 사이버펑크', emoji: '🌆', colors: ['#06b6d4', '#d946ef', '#0f172a'] },
];

const ART_STYLES_EN = [
  { id: 'y2k_chrome', label: '3D Chrome / Y2K', colors: ['#c7d2fe', '#38bdf8', '#e879f9'] },
  { id: 'analog_film', label: 'Analog 35mm Film', colors: ['#f59e0b', '#b45309', '#78716c'] },
  { id: 'emotional_anime', label: 'Dreamy Illustration', colors: ['#a78bfa', '#38bdf8', '#f9a8d4'] },
  { id: 'minimal_typo', label: 'Minimal Typography', colors: ['#f4f4f5', '#18181b', '#1ed760'] },
  { id: 'dark_cyberpunk', label: 'Dark Cyberpunk', colors: ['#06b6d4', '#d946ef', '#0f172a'] },
];

const MOOD_CHIPS = ['#비오는새벽', '#빈티지필름', '#3D크롬', '#몽환적밤하늘', '#미니멀소품'];
const MOOD_CHIPS_EN = ['#RainyMidnight', '#VintageFilm', '#3DChrome', '#DreamySky', '#MinimalObject'];

// 오프라인/로딩 전에도 즉시 보여줄 장르별 TF-IDF 시그니처 컬러 기본값 (15,824곡 DB 실측치)
const DEFAULT_GENRE_SIGNATURE = {
  'k-pop': { kr: ['#e156bb', '#5767a8', '#d7622f'], global: ['#db6882', '#48ba96', '#dd49b3'], n: 1083 },
  pop: { kr: ['#e35d8a', '#4f7bd9', '#f2a649'], global: ['#d95b78', '#4a89dc', '#e89b48'], n: 1746 },
  'hip-hop': { kr: ['#454623', '#a947bf', '#5fc5b6'], global: ['#5b362a', '#be6b51', '#2c4655'], n: 899 },
  'r-n-b': { kr: ['#56372b', '#68a9c3', '#5a74b4'], global: ['#593427', '#b97054', '#c8a669'], n: 1401 },
  'indie-pop': { kr: ['#7ba892', '#d48a6a', '#6b7eb8'], global: ['#6b9b8a', '#c97f62', '#5e72a8'], n: 1340 },
  edm: { kr: ['#273259', '#6db6ce', '#702550'], global: ['#c36347', '#223257', '#c4384d'], n: 3221 },
  rock: { kr: ['#93a92f', '#338fbf', '#1a4c5d'], global: ['#5a392e', '#c8ac61', '#5a222a'], n: 1507 },
  acoustic: { kr: ['#c9ab67', '#cb8d6d', '#5b392a'], global: ['#573528', '#c9ac68', '#b87357'], n: 3147 },
  'singer-songwriter': { kr: ['#b8926a', '#6b7d8c', '#8c5a44'], global: ['#a8825a', '#5b6d7c', '#7c4a34'], n: 1480 },
};

const COVER_LOADING_STEPS = [
  '차트 음원 스펙 & 앨범 커버 빅데이터에서 시그니처 컬러를 추출하고 있어요...',
  'KKIRI가 당신의 음악 DNA에 딱 맞는 전용 물감을 팔레트에 짜서 섞고 있어요!',
  '캔버스 위에 붓터치로 물감을 묻혀가며 3가지 앨범 자켓 시안을 정성껏 그리고 있어요...',
  '조명과 색감 디테일을 다듬고 타이포그래피 각인을 선명하게 마무리하고 있어요!',
  '유통사 등록용 3000px급 마스터 화질로 코팅 중이에요! 거의 다 완성됐어요!',
];

const COVER_LOADING_STEPS_EN = [
  'Extracting signature chart palettes from chart audio & cover big data...',
  'Mixing custom pigments tuned specifically to your track’s sonic DNA...',
  'Drafting 3 tailored album artwork concepts on studio canvas...',
  'Refining lighting contrast and crisp release typography...',
  'Upscaling to 3000x3000 distributor-ready master quality...',
];

const GENRE_ALIAS = { indie: 'indie-pop', jazz: 'acoustic' };
const VALID_GENRES = ['k-pop', 'pop', 'hip-hop', 'r-n-b', 'indie-pop', 'edm', 'rock', 'acoustic', 'singer-songwriter'];
const COVER_GENRE_OPTIONS = [
  { value: 'k-pop', ko: 'K-POP', en: 'K-POP' },
  { value: 'pop', ko: 'POP', en: 'POP' },
  { value: 'hip-hop', ko: '힙합 (Hip-Hop)', en: 'Hip-Hop' },
  { value: 'r-n-b', ko: 'R&B / 소울', en: 'R&B / Soul' },
  { value: 'acoustic', ko: '발라드 · 어쿠스틱', en: 'Ballad / Acoustic' },
  { value: 'indie-pop', ko: '인디팝', en: 'Indie Pop' },
  { value: 'edm', ko: 'EDM / 일렉트로닉', en: 'EDM / Electronic' },
  { value: 'rock', ko: '록 / 밴드', en: 'Rock / Band' },
  { value: 'singer-songwriter', ko: '싱어송라이터', en: 'Singer-Songwriter' },
];

const normGenre = (g) => {
  const k = String(g || 'pop').toLowerCase();
  const m = GENRE_ALIAS[k] || k;
  return VALID_GENRES.includes(m) ? m : 'pop';
};

// 장르·DNA 기반 추천 스타일 (빅데이터 브리핑)
function recommendStyle(genre, valence, energy) {
  if (genre === 'edm' || (energy >= 0.75 && valence < 0.5)) return 'dark_cyberpunk';
  if (genre === 'k-pop' || (genre === 'pop' && energy >= 0.6)) return 'y2k_chrome';
  if (genre === 'acoustic' || genre === 'singer-songwriter') return 'analog_film';
  if (genre === 'indie-pop' || genre === 'r-n-b') return 'emotional_anime';
  if (genre === 'hip-hop') return 'minimal_typo';
  return valence >= 0.55 ? 'y2k_chrome' : 'emotional_anime';
}

function loadTracks() {
  const tracks = [];
  const seen = new Set();
  const push = (data, key) => {
    if (!data || typeof data !== 'object') return;
    const f = data.extracted_features || {};
    const name = data.file_name || `Track ${key}`;
    if (seen.has(name)) return;
    seen.add(name);
    tracks.push({
      key: String(key),
      name,
      genre: normGenre(data.detected_genre || data.genre),
      tempo: Number(f.tempo ?? 110),
      valence: Number(f.valence ?? 0.5),
      energy: Number(f.energy ?? 0.5),
      acousticness: Number(f.acousticness ?? 0.3),
    });
  };
  try {
    const last = JSON.parse(localStorage.getItem('anr_last_active_result') || 'null');
    if (last) push(last.data || last, 'last');
  } catch { /* ignore */ }
  try {
    const hist = JSON.parse(localStorage.getItem('anr_studio_history') || '[]');
    hist.forEach((h, i) => push(h.data, h.id ?? i));
  } catch { /* ignore */ }
  return tracks;
}

const loadImage = (src) =>
  new Promise((resolve, reject) => {
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => resolve(img);
    img.onerror = reject;
    img.src = src;
  });

const AI_COVER_NOTICE_SESSION_KEY = 'kkiri_ai_cover_notice_ack_v1';

// PNG CRC32 table & IPTC/XMP metadata injector (preserves DigitalSourceType=trainedAlgorithmicMedia on Canvas export)
let _crcTable = null;
function getCrcTable() {
  if (_crcTable) return _crcTable;
  const table = new Uint32Array(256);
  for (let n = 0; n < 256; n += 1) {
    let c = n;
    for (let k = 0; k < 8; k += 1) {
      c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    }
    table[n] = c >>> 0;
  }
  _crcTable = table;
  return table;
}

function crc32(bytes) {
  const table = getCrcTable();
  let c = 0xffffffff;
  for (let i = 0; i < bytes.length; i += 1) {
    c = table[(c ^ bytes[i]) & 0xff] ^ (c >>> 8);
  }
  return (c ^ 0xffffffff) >>> 0;
}

function buildAiCoverXmpPacket() {
  return (
    '<?xpacket begin="\ufeff" id="W5M0MpCehiHzreSzNTczkc9d"?>' +
    '<x:xmpmeta xmlns:x="adobe:ns:meta/">' +
    '<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">' +
    '<rdf:Description rdf:about="" ' +
    'xmlns:Iptc4xmpExt="http://iptc.org/std/Iptc4xmpExt/2008-02-29/" ' +
    'xmlns:xmp="http://ns.adobe.com/xap/1.0/" ' +
    'xmlns:dc="http://purl.org/dc/elements/1.1/">' +
    '<Iptc4xmpExt:DigitalSourceType>http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia</Iptc4xmpExt:DigitalSourceType>' +
    '<xmp:CreatorTool>KKIRI AI Album Cover Studio</xmp:CreatorTool>' +
    '<dc:description><rdf:Alt><rdf:li xml:lang="x-default">Generated with Generative AI (KKIRI AI)</rdf:li></rdf:Alt></dc:description>' +
    '</rdf:Description>' +
    '</rdf:RDF>' +
    '</x:xmpmeta>' +
    '<?xpacket end="w"?>'
  );
}

async function injectPngXmpMetadata(pngBlob) {
  try {
    const buf = new Uint8Array(await pngBlob.arrayBuffer());
    const sig = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a];
    if (buf.length < 33 || sig.some((b, i) => buf[i] !== b)) return pngBlob;
    // Ensure first chunk at offset 12..15 is IHDR (8B sig + 4B len + 4B 'IHDR' + 13B data + 4B CRC = 33)
    const isIhdr = buf[12] === 0x49 && buf[13] === 0x48 && buf[14] === 0x44 && buf[15] === 0x52;
    if (!isIhdr) return pngBlob;

    const enc = new TextEncoder();
    const keyword = enc.encode('XML:com.adobe.xmp');
    const xmpBytes = enc.encode(buildAiCoverXmpPacket());
    // iTXt payload: keyword + NUL + compFlag(0) + compMethod(0) + langTag(empty) + NUL + transKeyword(empty) + NUL + text
    const chunkData = new Uint8Array(keyword.length + 5 + xmpBytes.length);
    chunkData.set(keyword, 0);
    let pos = keyword.length;
    chunkData[pos++] = 0; // NUL after keyword
    chunkData[pos++] = 0; // compression flag = uncompressed
    chunkData[pos++] = 0; // compression method = 0
    chunkData[pos++] = 0; // empty language tag NUL
    chunkData[pos++] = 0; // empty translated keyword NUL
    chunkData.set(xmpBytes, pos);

    const typeAndData = new Uint8Array(4 + chunkData.length);
    typeAndData.set([0x69, 0x54, 0x58, 0x74], 0); // 'iTXt'
    typeAndData.set(chunkData, 4);

    const fullChunk = new Uint8Array(4 + typeAndData.length + 4);
    const dv = new DataView(fullChunk.buffer);
    dv.setUint32(0, chunkData.length, false);
    fullChunk.set(typeAndData, 4);
    dv.setUint32(4 + typeAndData.length, crc32(typeAndData), false);

    return new Blob([buf.subarray(0, 33), fullChunk, buf.subarray(33)], { type: 'image/png' });
  } catch {
    return pngBlob;
  }
}

const downloadCanvas = (canvas, filename, { embedAiXmp = true } = {}) => {
  canvas.toBlob(async (blob) => {
    if (!blob) return;
    const finalBlob = embedAiXmp ? await injectPngXmpMetadata(blob) : blob;
    const url = URL.createObjectURL(finalBlob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  }, 'image/png');
};

const TYPO_PRESETS = [
  { id: 'editorial', ko: '에디토리얼', en: 'Editorial' },
  { id: 'modern', ko: '모던 볼드', en: 'Modern Bold' },
  { id: 'minimal', ko: '미니멀 상단', en: 'Minimal Top' },
  { id: 'none', ko: '글자 끄기', en: 'Text Off' },
];

const FINISH_PRESETS = [
  { id: 'original', ko: '원본', en: 'Original' },
  { id: 'analog', ko: '아날로그 필름', en: 'Analog Film' },
  { id: 'cinematic', ko: '시네마틱', en: 'Cinematic' },
  { id: 'crisp', ko: '선명·글로시', en: 'Vivid Pop' },
];

let _cachedGrainTile = null;
function getGrainTileCanvas() {
  if (_cachedGrainTile) return _cachedGrainTile;
  const c = document.createElement('canvas');
  c.width = 256;
  c.height = 256;
  const gctx = c.getContext('2d');
  const imgData = gctx.createImageData(256, 256);
  const d = imgData.data;
  let seed = 1337;
  for (let i = 0; i < d.length; i += 4) {
    seed = (seed * 1664525 + 1013904223) >>> 0;
    const v = 96 + ((seed >>> 24) & 0x3f); // 96..159 neutral luminance noise
    d[i] = v;
    d[i + 1] = v;
    d[i + 2] = v;
    d[i + 3] = 255;
  }
  gctx.putImageData(imgData, 0, 0);
  _cachedGrainTile = c;
  return c;
}

function wrapCanvasLines(ctx, text, maxWidth, maxLines = 2) {
  const clean = String(text || '').trim();
  if (!clean) return [];
  if (ctx.measureText(clean).width <= maxWidth) return [clean];
  const tokens = clean.includes(' ') ? clean.split(/\s+/) : Array.from(clean);
  const joiner = clean.includes(' ') ? ' ' : '';
  const lines = [];
  let cur = '';
  for (let i = 0; i < tokens.length; i += 1) {
    const tok = tokens[i];
    const test = cur ? `${cur}${joiner}${tok}` : tok;
    if (ctx.measureText(test).width <= maxWidth) {
      cur = test;
    } else if (lines.length < maxLines - 1) {
      if (cur) lines.push(cur);
      cur = tok;
    } else {
      let clipped = cur || tok;
      while (clipped.length > 1 && ctx.measureText(`${clipped}…`).width > maxWidth) {
        clipped = clipped.slice(0, -1);
      }
      lines.push(`${clipped}…`);
      return lines;
    }
  }
  if (cur) lines.push(cur);
  return lines.slice(0, maxLines);
}

function drawParentalAdvisory(ctx, size) {
  const w = Math.round(size * 0.165);
  const h = Math.round(w * 0.62);
  const pad = Math.round(size * 0.055);
  const x = size - w - pad;
  const y = size - h - pad;
  ctx.save();
  ctx.shadowColor = 'rgba(0,0,0,0.45)';
  ctx.shadowBlur = Math.max(4, size * 0.01);
  ctx.fillStyle = '#09090b';
  ctx.fillRect(x, y, w, h);
  ctx.shadowColor = 'transparent';
  ctx.strokeStyle = '#ffffff';
  ctx.lineWidth = Math.max(1.5, size * 0.0045);
  ctx.strokeRect(x + ctx.lineWidth / 2, y + ctx.lineWidth / 2, w - ctx.lineWidth, h - ctx.lineWidth);

  const innerPad = Math.max(2, Math.round(w * 0.08));
  const midY = y + Math.round(h * 0.44);
  ctx.fillStyle = '#ffffff';
  ctx.fillRect(x + innerPad, midY, w - innerPad * 2, Math.round(h * 0.25));

  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  ctx.font = `900 ${Math.round(h * 0.2)}px "Pretendard", Arial, sans-serif`;
  ctx.fillText('PARENTAL', x + w / 2, y + h * 0.25, w - innerPad * 2.2);

  ctx.fillStyle = '#09090b';
  ctx.font = `900 ${Math.round(h * 0.18)}px "Pretendard", Arial, sans-serif`;
  ctx.fillText('ADVISORY', x + w / 2, midY + h * 0.13, w - innerPad * 2.4);

  ctx.fillStyle = '#ffffff';
  ctx.font = `800 ${Math.round(h * 0.14)}px "Pretendard", Arial, sans-serif`;
  ctx.fillText('EXPLICIT CONTENT', x + w / 2, y + h * 0.83, w - innerPad * 2.2);
  ctx.restore();
}

function hexToRgbTuple(hex, fallback = [30, 215, 96]) {
  const clean = String(hex || '').replace('#', '').trim();
  if (!/^[0-9a-fA-F]{6}$/.test(clean)) return fallback;
  return [
    parseInt(clean.slice(0, 2), 16),
    parseInt(clean.slice(2, 4), 16),
    parseInt(clean.slice(4, 6), 16),
  ];
}

function drawBaseEditionToCanvas(ctx, img, size, edition = 'full', palette = [], filterStr = 'none') {
  const s = Math.min(img.width, img.height);
  const sx = (img.width - s) / 2;
  const sy = (img.height - s) / 2;

  ctx.save();
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = 'high';

  if (edition === 'framed') {
    // Edition B: Blurred atmospheric sleeve + centered framed square artwork
    if ('filter' in ctx) {
      ctx.filter = `blur(${Math.max(12, Math.round(size * 0.032))}px) brightness(0.42) saturate(1.18)`;
    }
    const pad = Math.round(size * 0.06);
    ctx.drawImage(img, sx, sy, s, s, -pad, -pad, size + pad * 2, size + pad * 2);
    if ('filter' in ctx) ctx.filter = 'none';

    const p0 = hexToRgbTuple(palette[0], [30, 215, 96]);
    const glow = ctx.createRadialGradient(size * 0.5, size * 0.45, size * 0.05, size * 0.5, size * 0.5, size * 0.65);
    glow.addColorStop(0, `rgba(${p0[0]}, ${p0[1]}, ${p0[2]}, 0.22)`);
    glow.addColorStop(1, 'rgba(6, 6, 10, 0.45)');
    ctx.fillStyle = glow;
    ctx.fillRect(0, 0, size, size);

    const frameSize = Math.round(size * 0.64);
    const fx = Math.round((size - frameSize) / 2);
    const fy = Math.round((size - frameSize) / 2);

    ctx.save();
    ctx.shadowColor = 'rgba(0, 0, 0, 0.72)';
    ctx.shadowBlur = Math.max(16, Math.round(size * 0.045));
    ctx.shadowOffsetY = Math.round(size * 0.016);
    ctx.fillStyle = '#09090b';
    ctx.fillRect(fx, fy, frameSize, frameSize);
    ctx.restore();

    ctx.save();
    if ('filter' in ctx && filterStr !== 'none') ctx.filter = filterStr;
    ctx.drawImage(img, sx, sy, s, s, fx, fy, frameSize, frameSize);
    if ('filter' in ctx) ctx.filter = 'none';
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.28)';
    ctx.lineWidth = Math.max(1.5, size * 0.0028);
    ctx.strokeRect(fx, fy, frameSize, frameSize);
    ctx.restore();
  } else if (edition === 'duotone') {
    // Edition C: 1.38x macro zoom crop + chart-palette high-contrast duotone grading
    const cropS = Math.round(s / 1.38);
    const csx = Math.round((img.width - cropS) / 2);
    const csy = Math.round((img.height - cropS) * 0.42);
    const workSize = Math.min(size, 1080);
    const off = document.createElement('canvas');
    off.width = workSize;
    off.height = workSize;
    const octx = off.getContext('2d');
    octx.imageSmoothingEnabled = true;
    octx.imageSmoothingQuality = 'high';
    if ('filter' in octx && filterStr !== 'none') octx.filter = filterStr;
    octx.drawImage(img, csx, csy, cropS, cropS, 0, 0, workSize, workSize);
    if ('filter' in octx) octx.filter = 'none';

    const imgData = octx.getImageData(0, 0, workSize, workSize);
    const d = imgData.data;
    const c0 = hexToRgbTuple(palette[0], [22, 34, 68]);
    const c1 = hexToRgbTuple(palette[1] || palette[2], [110, 231, 183]);
    // Deep shadow anchor & luminous highlight anchor derived from chart signature palette
    const sh = [Math.round(c0[0] * 0.22), Math.round(c0[1] * 0.22), Math.round(c0[2] * 0.26)];
    const hi = [
      Math.min(255, Math.round(c1[0] * 0.62 + 96)),
      Math.min(255, Math.round(c1[1] * 0.62 + 96)),
      Math.min(255, Math.round(c1[2] * 0.62 + 96)),
    ];
    for (let i = 0; i < d.length; i += 4) {
      const lum = (0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2]) / 255;
      // Smooth S-curve contrast boost
      const t = lum * lum * (3 - 2 * lum);
      d[i] = Math.round(sh[0] + (hi[0] - sh[0]) * t);
      d[i + 1] = Math.round(sh[1] + (hi[1] - sh[1]) * t);
      d[i + 2] = Math.round(sh[2] + (hi[2] - sh[2]) * t);
    }
    octx.putImageData(imgData, 0, 0);
    ctx.drawImage(off, 0, 0, workSize, workSize, 0, 0, size, size);
  } else {
    // Edition A: Original full-bleed square artwork
    if ('filter' in ctx && filterStr !== 'none') ctx.filter = filterStr;
    ctx.drawImage(img, sx, sy, s, s, 0, 0, size, size);
    if ('filter' in ctx) ctx.filter = 'none';
  }

  ctx.restore();
}

async function buildCoverEditions(masterCover, paletteColors = [], isEn = false) {
  const img = await loadImage(masterCover.image);
  const thumbSize = 480;
  const specs = [
    {
      id: 'A',
      edition: 'full',
      label: isEn ? 'Concept A · Hero Full' : '시안 A · 차트 트렌드 풀샷',
    },
    {
      id: 'B',
      edition: 'framed',
      label: isEn ? 'Concept B · Editorial Frame' : '시안 B · 에디토리얼 액자형',
    },
    {
      id: 'C',
      edition: 'duotone',
      label: isEn ? 'Concept C · Duotone Close-up' : '시안 C · 차트 듀오톤 클로즈업',
    },
  ];
  return specs.map((sp) => {
    if (sp.edition === 'full') {
      return {
        ...masterCover,
        id: sp.id,
        edition: sp.edition,
        label: sp.label,
        baseImage: masterCover.image,
      };
    }
    const c = document.createElement('canvas');
    c.width = thumbSize;
    c.height = thumbSize;
    drawBaseEditionToCanvas(c.getContext('2d'), img, thumbSize, sp.edition, paletteColors, 'none');
    return {
      ...masterCover,
      id: sp.id,
      edition: sp.edition,
      label: sp.label,
      image: c.toDataURL('image/jpeg', 0.9),
      baseImage: masterCover.image,
    };
  });
}

function drawFinishedCoverToCanvas(ctx, img, size, { finishPreset = 'original', typoStyle = 'editorial', title = '', artist = '', showExplicit = false, edition = 'full', palette = [] } = {}) {
  const filters = {
    original: 'none',
    analog: 'contrast(1.06) saturate(1.04)',
    cinematic: 'contrast(1.12) saturate(1.08) brightness(0.98)',
    crisp: 'contrast(1.08) saturate(1.14) brightness(1.02)',
  };
  drawBaseEditionToCanvas(ctx, img, size, edition, palette, filters[finishPreset] || 'none');

  // Analog/Cinematic tint + radial vignette (works across 100% of mobile WebViews)
  if (finishPreset === 'analog' || finishPreset === 'cinematic') {
    if (finishPreset === 'analog') {
      ctx.save();
      ctx.fillStyle = 'rgba(245, 195, 130, 0.05)';
      ctx.fillRect(0, 0, size, size);
      ctx.restore();
    }
    const vigAlpha = finishPreset === 'cinematic' ? 0.34 : 0.22;
    const vig = ctx.createRadialGradient(size * 0.5, size * 0.48, size * 0.34, size * 0.5, size * 0.5, size * 0.74);
    vig.addColorStop(0, 'rgba(0,0,0,0)');
    vig.addColorStop(1, `rgba(10,8,6,${vigAlpha})`);
    ctx.fillStyle = vig;
    ctx.fillRect(0, 0, size, size);
  } else if (finishPreset === 'crisp') {
    const sheen = ctx.createLinearGradient(0, 0, size, size);
    sheen.addColorStop(0, 'rgba(255,255,255,0.04)');
    sheen.addColorStop(0.5, 'rgba(255,255,255,0)');
    sheen.addColorStop(1, 'rgba(0,0,0,0.08)');
    ctx.fillStyle = sheen;
    ctx.fillRect(0, 0, size, size);
  }

  // Fine cached film grain pattern (<5ms even at 3000px)
  const grainAlpha = finishPreset === 'analog' ? 0.075 : finishPreset === 'cinematic' ? 0.045 : 0;
  if (grainAlpha > 0) {
    ctx.save();
    const pattern = ctx.createPattern(getGrainTileCanvas(), 'repeat');
    if (pattern) {
      ctx.globalCompositeOperation = 'overlay';
      ctx.globalAlpha = grainAlpha;
      const grainScale = Math.max(1, size / 900);
      if (ctx.scale) {
        ctx.scale(grainScale, grainScale);
        ctx.fillStyle = pattern;
        ctx.fillRect(0, 0, size / grainScale, size / grainScale);
      } else {
        ctx.fillStyle = pattern;
        ctx.fillRect(0, 0, size, size);
      }
    }
    ctx.restore();
  }

  // Pro Canvas Typography Overlay
  const cleanTitle = String(title || '').trim();
  const cleanArtist = String(artist || '').trim();
  if (typoStyle !== 'none' && (cleanTitle || cleanArtist)) {
    const padX = Math.round(size * 0.075);
    const maxW = showExplicit && typoStyle === 'modern' ? size * 0.68 : size - padX * 2;
    ctx.save();

    if (typoStyle === 'minimal') {
      const scrim = ctx.createLinearGradient(0, 0, 0, size * 0.34);
      scrim.addColorStop(0, 'rgba(0,0,0,0.52)');
      scrim.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = scrim;
      ctx.fillRect(0, 0, size, size * 0.34);

      ctx.textAlign = 'center';
      ctx.textBaseline = 'top';
      ctx.shadowColor = 'rgba(0,0,0,0.55)';
      ctx.shadowBlur = size * 0.015;
      ctx.fillStyle = 'rgba(255,255,255,0.96)';

      let curY = Math.round(size * 0.068);
      if (cleanArtist) {
        ctx.font = `600 ${Math.round(size * 0.025)}px "Pretendard", sans-serif`;
        ctx.fillText(cleanArtist.toUpperCase().split('').join(' '), size / 2, curY, maxW);
        curY += Math.round(size * 0.042);
      }
      if (cleanTitle) {
        let fSize = cleanTitle.length > 16 ? Math.round(size * 0.042) : Math.round(size * 0.052);
        ctx.font = `700 ${fSize}px "Pretendard", sans-serif`;
        const lines = wrapCanvasLines(ctx, cleanTitle, maxW, 2);
        lines.forEach((ln) => {
          ctx.fillText(ln, size / 2, curY);
          curY += Math.round(fSize * 1.18);
        });
      }
    } else if (typoStyle === 'modern') {
      const scrim = ctx.createLinearGradient(0, size * 0.56, 0, size);
      scrim.addColorStop(0, 'rgba(0,0,0,0)');
      scrim.addColorStop(1, 'rgba(0,0,0,0.68)');
      ctx.fillStyle = scrim;
      ctx.fillRect(0, size * 0.56, size, size * 0.44);

      ctx.textAlign = 'left';
      ctx.textBaseline = 'bottom';
      ctx.shadowColor = 'rgba(0,0,0,0.65)';
      ctx.shadowBlur = size * 0.02;

      let bottomY = size - Math.round(size * 0.065);
      if (cleanArtist) {
        ctx.fillStyle = 'rgba(244,244,245,0.88)';
        ctx.font = `700 ${Math.round(size * 0.028)}px "Pretendard", sans-serif`;
        ctx.fillText(cleanArtist.toUpperCase(), padX, bottomY, maxW);
        bottomY -= Math.round(size * 0.045);
      }
      if (cleanTitle) {
        let fSize = cleanTitle.length > 18 ? Math.round(size * 0.064) : cleanTitle.length > 11 ? Math.round(size * 0.078) : Math.round(size * 0.092);
        ctx.fillStyle = '#ffffff';
        ctx.font = `900 ${fSize}px "Pretendard", -apple-system, sans-serif`;
        const lines = wrapCanvasLines(ctx, cleanTitle, maxW, 2);
        for (let i = lines.length - 1; i >= 0; i -= 1) {
          ctx.fillText(lines[i], padX, bottomY);
          bottomY -= Math.round(fSize * 1.08);
        }
      }
    } else {
      // 'editorial' (default serif showcase)
      const scrim = ctx.createLinearGradient(0, size * 0.55, 0, size);
      scrim.addColorStop(0, 'rgba(0,0,0,0)');
      scrim.addColorStop(1, 'rgba(0,0,0,0.66)');
      ctx.fillStyle = scrim;
      ctx.fillRect(0, size * 0.55, size, size * 0.45);

      ctx.textAlign = 'center';
      ctx.textBaseline = 'bottom';
      ctx.shadowColor = 'rgba(0,0,0,0.62)';
      ctx.shadowBlur = size * 0.022;

      const safeMaxW = showExplicit ? size * 0.66 : maxW;
      let bottomY = size - Math.round(size * 0.064);
      if (cleanArtist) {
        ctx.fillStyle = 'rgba(244,244,245,0.86)';
        ctx.font = `600 ${Math.round(size * 0.025)}px "Pretendard", sans-serif`;
        const spaced = cleanArtist.length <= 18 ? cleanArtist.toUpperCase().split('').join(' ') : cleanArtist.toUpperCase();
        ctx.fillText(spaced, size / 2, bottomY, safeMaxW);
        bottomY -= Math.round(size * 0.045);
      }
      if (cleanTitle) {
        let fSize = cleanTitle.length > 18 ? Math.round(size * 0.058) : cleanTitle.length > 11 ? Math.round(size * 0.072) : Math.round(size * 0.086);
        ctx.fillStyle = '#ffffff';
        ctx.font = `700 ${fSize}px "Playfair Display", "Noto Serif KR", Georgia, serif`;
        const lines = wrapCanvasLines(ctx, cleanTitle, safeMaxW, 2);
        for (let i = lines.length - 1; i >= 0; i -= 1) {
          ctx.fillText(lines[i], size / 2, bottomY);
          bottomY -= Math.round(fSize * 1.12);
        }
      }
    }
    ctx.restore();
  }

  if (showExplicit) {
    drawParentalAdvisory(ctx, size);
  }
}

const sampleGradient = (colors, i) =>
  `linear-gradient(${135 + i * 40}deg, ${colors[i % colors.length]}, ${colors[(i + 1) % colors.length]} 60%, ${colors[(i + 2) % colors.length]})`;

const labelStyle = { fontSize: '12px', fontWeight: 800, color: '#d4d4d8', marginBottom: '6px', display: 'block' };
const inputStyle = {
  width: '100%',
  boxSizing: 'border-box',
  padding: '10px 12px',
  borderRadius: '9px',
  border: '1px solid rgba(255,255,255,0.12)',
  background: 'rgba(0,0,0,0.35)',
  color: '#fff',
  fontSize: '13px',
  outline: 'none',
};

function Badge({ children, color = '#1ed760' }) {
  return (
    <span
      style={{
        fontSize: '11.5px',
        fontWeight: 800,
        padding: '4px 9px',
        borderRadius: '999px',
        color,
        border: `1px solid ${color}55`,
        background: `${color}1f`,
      }}
    >
      {children}
    </span>
  );
}

const COVER_SHELL_COST = 5;

export default function AlbumCoverStudio({
  isPro: isProProp = false,
  user = null,
  shellTokens = 0,
  hubEconomy = null,
  onApplyEconomy = null,
  lang = 'ko',
  isActive = false,
  incomingTrack = null,
  onConsumeIncomingTrack = null,
  onConsumeShells,
  onSyncShellTokens = null,
  onOpenAuth,
  onOpenShop = null,
}) {
  const isEn = lang === 'en';
  const isHubAdmin = Boolean(hubEconomy?.is_admin);
  const effectiveCost = isHubAdmin ? 0 : COVER_SHELL_COST;
  const coverDailyRemaining = isHubAdmin ? 999 : (hubEconomy?.daily_pass?.cover_daily_remaining ?? 1);
  const activeArtStyles = isEn ? ART_STYLES_EN : ART_STYLES;
  const activeMoodChips = isEn ? MOOD_CHIPS_EN : MOOD_CHIPS;
  const activeCoverSteps = isEn ? COVER_LOADING_STEPS_EN : COVER_LOADING_STEPS;

  const [tracks, setTracks] = useState(() => loadTracks());
  const [trackKey, setTrackKey] = useState(() => loadTracks()[0]?.key || '');
  const [selectedGenre, setSelectedGenre] = useState(() => loadTracks()[0]?.genre || 'k-pop');

  const [market, setMarket] = useState('kr'); // 'kr' (국내 K-Chart 가중) | 'global' (글로벌 21개국)
  const [trendStats, setTrendStats] = useState(null);

  const [title, setTitle] = useState('');
  const [artist, setArtist] = useState('');
  const [typography, setTypography] = useState(true);
  const [userPrompt, setUserPrompt] = useState('');
  const [artStyle, setArtStyle] = useState('y2k_chrome');
  const [styleTouched, setStyleTouched] = useState(false);
  const [wizardStep, setWizardStep] = useState(1); // 1: 마켓 -> 2: 장르·스타일 -> 3: 타이틀·장면 -> 4: 최종확인·생성
  const lastAutoTitleRef = useRef('');

  const [loading, setLoading] = useState(false);
  const [loadingStep, setLoadingStep] = useState(0);
  const [error, setError] = useState('');
  const [result, setResult] = useState(null);
  const [selectedId, setSelectedId] = useState('A');
  const [mockupMode, setMockupMode] = useState('spotify');
  const [typoStyle, setTypoStyle] = useState('editorial');
  const [finishPreset, setFinishPreset] = useState('original');
  const [showExplicit, setShowExplicit] = useState(false);
  const [finishedPreviewUrl, setFinishedPreviewUrl] = useState('');
  const [exporting, setExporting] = useState('');
  const [pendingExportType, setPendingExportType] = useState(''); // '' | 'square' | 'vertical'

  const [localPro, setLocalPro] = useState(() => localStorage.getItem('anr_is_pro') === 'true');
  const [showUpgrade, setShowUpgrade] = useState(false);
  const [showShellConfirm, setShowShellConfirm] = useState(false);
  const isPro = Boolean(isProProp || localPro);
  const locked = PAYWALL_ENABLED && !isPro;

  const refreshTracks = () => {
    const t = loadTracks();
    setTracks(t);
    if (!t.find((x) => x.key === trackKey)) {
      setTrackKey(t[0]?.key || '');
      if (t[0]?.genre) setSelectedGenre(t[0].genre);
    }
  };

  useEffect(() => {
    const onStorage = () => refreshTracks();
    window.addEventListener('storage', onStorage);
    return () => window.removeEventListener('storage', onStorage);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [trackKey]);

  // 같은 탭에서 1곡 분석 → 앨범 커버 전환 시 최신 분석 곡 자동 동기화
  useEffect(() => {
    if (!isActive && !incomingTrack) return;
    const freshTracks = loadTracks();
    setTracks(freshTracks);
    if (freshTracks.length === 0) {
      if (incomingTrack) onConsumeIncomingTrack?.();
      return;
    }

    const cleanStem = (v) => String(v || '').replace(/\.[^.]+$/, '').replace(/[_]+/g, ' ').trim().toLowerCase();
    const targetName = cleanStem(incomingTrack?.fileName);
    const matched = targetName
      ? freshTracks.find((t) => cleanStem(t.name) === targetName || t.name.toLowerCase() === String(incomingTrack?.fileName || '').toLowerCase()) || freshTracks[0]
      : freshTracks[0];

    if (incomingTrack || !trackKey || !freshTracks.some((x) => x.key === trackKey)) {
      setTrackKey(matched.key);
      if (matched.genre) setSelectedGenre(matched.genre);
      const nextAutoTitle = matched.name.replace(/\.[^.]+$/, '').replace(/[_]+/g, ' ').trim();
      if (nextAutoTitle && (!title || title === lastAutoTitleRef.current)) {
        lastAutoTitleRef.current = nextAutoTitle;
        setTitle(nextAutoTitle);
      }
    }
    if (incomingTrack) {
      onConsumeIncomingTrack?.();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isActive, incomingTrack]);

  // 백엔드 15,824곡 차트 커버 통계 로드 (실패 시 내장 실측치 사용)
  useEffect(() => {
    fetch(`${API_BASE_URL}/api/cover-trends-stats`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d && d.status === 'success') setTrendStats(d);
      })
      .catch(() => {});
  }, []);

  // 로딩 중 단계별 감성 문구 자동 순환 ("KKIRI가 물감을 묻혀서 그리고 있어요" 등)
  useEffect(() => {
    if (!loading) {
      setLoadingStep(0);
      return;
    }
    const timer = setInterval(() => {
      setLoadingStep((prev) => (prev < COVER_LOADING_STEPS.length - 1 ? prev + 1 : prev));
    }, 2800);
    return () => clearInterval(timer);
  }, [loading]);

  const activeTrack = useMemo(() => tracks.find((t) => t.key === trackKey) || null, [tracks, trackKey]);
  const dna = useMemo(
    () => ({
      name: activeTrack?.name || '',
      tempo: activeTrack?.tempo ?? 122,
      valence: activeTrack?.valence ?? 0.68,
      energy: activeTrack?.energy ?? 0.78,
      acousticness: activeTrack?.acousticness ?? 0.15,
      genre: selectedGenre,
    }),
    [activeTrack, selectedGenre]
  );

  const recommended = useMemo(() => recommendStyle(dna.genre, dna.valence, dna.energy), [dna]);

  useEffect(() => {
    if (!styleTouched) setArtStyle(recommended);
  }, [recommended, styleTouched]);

  useEffect(() => {
    if (dna.name && !title) {
      const autoTitle = dna.name.replace(/\.[^.]+$/, '').replace(/[_]+/g, ' ').trim();
      lastAutoTitleRef.current = autoTitle;
      setTitle(autoTitle);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [trackKey]);

  // 현재 장르 + 마켓(국내/글로벌)의 TF-IDF 시그니처 컬러 및 표본 곡 수
  const genreTrendInfo = useMemo(() => {
    const fallback = DEFAULT_GENRE_SIGNATURE[dna.genre] || DEFAULT_GENRE_SIGNATURE.pop;
    const apiScope = trendStats?.[market]?.[dna.genre];
    const sigColors =
      apiScope?.colors?.length >= 3
        ? apiScope.colors.map((c) => c[0])
        : fallback[market] || fallback.kr;
    const sampleCount = apiScope?.n || fallback.n || 1083;
    const totalDbCount = trendStats?.meta?.total_rows || 15824;
    return { sigColors, sampleCount, totalDbCount };
  }, [dna.genre, market, trendStats]);

  const styleColors = (ART_STYLES.find((s) => s.id === artStyle) || ART_STYLES[0]).colors;
  // 시그니처 컬러와 아트 스타일 컬러를 결합한 팔레트
  const palette = useMemo(
    () => [genreTrendInfo.sigColors[0], styleColors[1], genreTrendInfo.sigColors[1] || styleColors[2]],
    [genreTrendInfo.sigColors, styleColors]
  );

  const pct = (v) => `${Math.round(v * 100)}%`;

  const addChip = (chip) => {
    const word = chip.replace('#', '');
    setUserPrompt((p) => (p.includes(word) ? p : `${p}${p ? ', ' : ''}${word}`));
  };

  const handleRequestGenerate = () => {
    if (locked) {
      setShowUpgrade(true);
      return;
    }
    if (!user) {
      setError(
        isEn
          ? `Please sign in to generate 3 AI Cover Art concepts (${COVER_SHELL_COST} 🐚 Shells per run · max 1/day).`
          : `AI 앨범 커버 생성은 로그인 후 이용할 수 있습니다. (1일 최대 1회 · 🐚 조개 ${COVER_SHELL_COST}개 필요)`
      );
      onOpenAuth?.();
      return;
    }
    if (!isHubAdmin && coverDailyRemaining <= 0) {
      setError(
        isEn
          ? 'Daily limit reached: AI Cover Art can be generated once per day. Resets at 00:00 KST!'
          : 'AI 앨범 커버는 하루 최대 1회만 생성할 수 있습니다. 내일 0시(KST)에 다시 열립니다.'
      );
      return;
    }
    if (!isHubAdmin && Number(shellTokens) < effectiveCost) {
      setError(
        isEn
          ? `Insufficient 🐚 Shells (${shellTokens}/${effectiveCost} · Earn Shells via Daily Missions!)`
          : `🐚 조개가 부족합니다! (현재 ${shellTokens}개 / 필요 ${effectiveCost}개 · 오늘의 미션으로 조개 적립)`
      );
      onOpenShop?.({
        requiredShells: effectiveCost,
        featureName: isEn ? 'AI Cover Art Studio' : 'AI 앨범 커버 3종 생성',
      });
      return;
    }
    setError('');
    setShowShellConfirm(true);
  };

  const executeGenerate = async () => {
    if (loading) return;
    setShowShellConfirm(false);
    setLoading(true);
    setLoadingStep(0);
    setError('');
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
    try {
      const fd = new FormData();
      fd.append('genre', dna.genre);
      fd.append('valence', dna.valence);
      fd.append('energy', dna.energy);
      fd.append('acousticness', dna.acousticness);
      fd.append('tempo', dna.tempo);
      fd.append('album_title', title);
      fd.append('artist_name', artist);
      fd.append('include_typography', typography ? 'true' : 'false');
      fd.append('user_prompt', userPrompt);
      fd.append('art_style', artStyle);
      fd.append('market', market);

      const accessToken = await getFreshAccessToken();
      if (!accessToken) {
        onOpenAuth?.();
        throw new Error(isEn ? 'Session expired. Please sign in again.' : '로그인 세션이 만료되었습니다. 다시 로그인해 주세요.');
      }

      // Mock 모드에서도 유저가 KKIRI 페인팅 연출을 최소 2.4초간 감상할 수 있도록 보장
      const fetchWithRetry = async (retries = 2) => {
        for (let attempt = 0; attempt <= retries; attempt++) {
          try {
            return await fetch(`${API_BASE_URL}/api/generate-cover`, {
              method: 'POST',
              headers: {
                Authorization: `Bearer ${accessToken}`,
              },
              body: fd,
            });
          } catch (err) {
            if (attempt === retries) throw err;
            await sleep(2500);
          }
        }
      };

      const [res] = await Promise.all([
        fetchWithRetry(2),
        sleep(2400),
      ]);
      const data = await res.json();
      if (!res.ok || data.status !== 'success') throw new Error(data.detail || (isEn ? 'Generation failed' : '생성 실패'));
      if (data.economy && onApplyEconomy) {
        onApplyEconomy(data.economy);
      } else if (data.tokens_remaining !== undefined && data.tokens_remaining !== null) {
        onSyncShellTokens?.(data.tokens_remaining);
      } else if (onConsumeShells && effectiveCost > 0) {
        const spent = await onConsumeShells(effectiveCost);
        if (spent === false) {
          throw new Error(isEn ? 'Failed to deduct shells. Please check your balance.' : '조개 차감에 실패했어요. 보유 조개를 확인해 주세요.');
        }
      }
      if (Array.isArray(data.covers) && data.covers.length === 1) {
        const expanded = await buildCoverEditions(data.covers[0], data.palette || genreTrendInfo.sigColors, isEn);
        data.covers = expanded;
      }
      setResult(data);
      setSelectedId('A');
      if (!typography) {
        setTypoStyle('none');
      } else if (artStyle === 'y2k_chrome' || artStyle === 'dark_cyberpunk' || artStyle === 'minimal_typo') {
        setTypoStyle('modern');
      } else {
        setTypoStyle('editorial');
      }
      if (artStyle === 'analog_film') {
        setFinishPreset('analog');
      } else if (artStyle === 'dark_cyberpunk') {
        setFinishPreset('cinematic');
      } else {
        setFinishPreset('original');
      }
      setShowExplicit(false);
    } catch (e) {
      const msg = e?.message || String(e);
      if (msg.includes('Failed to fetch') || msg.includes('NetworkError') || e?.name === 'TypeError') {
        setError(
          isEn
            ? 'AI server is waking up or experiencing delay. Please retry in 10–20 seconds! (Failed to fetch)'
            : 'AI 서버가 절전 모드에서 깨어나는 중이거나 연결이 지연되고 있습니다. 10~20초 후 다시 한 번 눌러주세요! (Failed to fetch)'
        );
      } else {
        setError(isEn ? `Cover generation error: ${msg}` : `커버 생성 중 오류: ${msg}`);
      }
    } finally {
      setLoading(false);
    }
  };

  const selected = result?.covers?.find((c) => c.id === selectedId);

  useEffect(() => {
    const srcImg = selected?.baseImage || selected?.image;
    if (!srcImg) {
      setFinishedPreviewUrl('');
      return undefined;
    }
    let cancelled = false;
    (async () => {
      try {
        if (document.fonts?.ready) {
          await Promise.race([document.fonts.ready, new Promise((r) => setTimeout(r, 600))]);
        }
        const img = await loadImage(srcImg);
        if (cancelled) return;
        const size = 720;
        const canvas = document.createElement('canvas');
        canvas.width = size;
        canvas.height = size;
        const ctx = canvas.getContext('2d');
        drawFinishedCoverToCanvas(ctx, img, size, {
          finishPreset,
          typoStyle,
          title,
          artist,
          showExplicit,
          edition: selected?.edition || 'full',
          palette: result?.palette || [],
        });
        if (!cancelled) {
          setFinishedPreviewUrl(canvas.toDataURL('image/jpeg', 0.92));
        }
      } catch {
        if (!cancelled) setFinishedPreviewUrl('');
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [selected, result, finishPreset, typoStyle, title, artist, showExplicit]);

  const runExportSquare = async () => {
    if (!selected) return;
    setExporting('square');
    try {
      if (document.fonts?.ready) {
        await Promise.race([document.fonts.ready, new Promise((r) => setTimeout(r, 600))]);
      }
      const img = await loadImage(selected.baseImage || selected.image);
      const size = 3000;
      const canvas = document.createElement('canvas');
      canvas.width = size;
      canvas.height = size;
      const ctx = canvas.getContext('2d');
      drawFinishedCoverToCanvas(ctx, img, size, {
        finishPreset,
        typoStyle,
        title,
        artist,
        showExplicit,
        edition: selected.edition || 'full',
        palette: result?.palette || [],
      });
      downloadCanvas(canvas, `album_cover_${selected.id}_3000x3000.png`, { embedAiXmp: result?.mode !== 'mock' });
    } catch {
      alert(isEn ? 'Failed to export image.' : '이미지 저장 중 오류가 발생했습니다.');
    } finally {
      setExporting('');
    }
  };

  const runExportVertical = async () => {
    if (!selected) return;
    setExporting('vertical');
    try {
      if (document.fonts?.ready) {
        await Promise.race([document.fonts.ready, new Promise((r) => setTimeout(r, 600))]);
      }
      const img = await loadImage(selected.baseImage || selected.image);
      const sqSize = 1080;
      const finishedSquare = document.createElement('canvas');
      finishedSquare.width = sqSize;
      finishedSquare.height = sqSize;
      drawFinishedCoverToCanvas(finishedSquare.getContext('2d'), img, sqSize, {
        finishPreset,
        typoStyle,
        title,
        artist,
        showExplicit,
        edition: selected.edition || 'full',
        palette: result?.palette || [],
      });

      const W = 1080;
      const H = 1920;
      const canvas = document.createElement('canvas');
      canvas.width = W;
      canvas.height = H;
      const ctx = canvas.getContext('2d');
      ctx.imageSmoothingQuality = 'high';
      const s = Math.min(img.width, img.height);
      const scale = H / s;
      ctx.filter = 'blur(40px) brightness(0.52)';
      ctx.drawImage(img, (img.width - s) / 2, (img.height - s) / 2, s, s, -(s * scale - W) / 2, 0, s * scale, H);
      ctx.filter = 'none';
      const cs = 920;
      ctx.shadowColor = 'rgba(0,0,0,0.6)';
      ctx.shadowBlur = 60;
      ctx.shadowOffsetY = 24;
      ctx.drawImage(finishedSquare, 0, 0, sqSize, sqSize, (W - cs) / 2, 380, cs, cs);
      ctx.shadowColor = 'transparent';
      downloadCanvas(canvas, `album_cover_${selected.id}_1080x1920.png`, { embedAiXmp: result?.mode !== 'mock' });
    } catch {
      alert(isEn ? 'Failed to export image.' : '이미지 저장 중 오류가 발생했습니다.');
    } finally {
      setExporting('');
    }
  };

  const handleRequestExport = (type) => {
    if (!selected || exporting) return;
    let acknowledged = false;
    try {
      acknowledged = sessionStorage.getItem(AI_COVER_NOTICE_SESSION_KEY) === '1';
    } catch { /* ignore */ }
    if (result?.mode !== 'mock' && !acknowledged) {
      setPendingExportType(type);
      return;
    }
    if (type === 'square') runExportSquare();
    else runExportVertical();
  };

  const confirmAiNoticeAndExport = () => {
    const type = pendingExportType;
    setPendingExportType('');
    try {
      sessionStorage.setItem(AI_COVER_NOTICE_SESSION_KEY, '1');
    } catch { /* ignore */ }
    if (type === 'square') runExportSquare();
    else if (type === 'vertical') runExportVertical();
  };

  const activatePro = () => {
    localStorage.setItem('anr_is_pro', 'true');
    setLocalPro(true);
    setShowUpgrade(false);
  };

  const isSpotify = mockupMode === 'spotify';
  const mockTitle = title || (isEn ? 'Track Title' : '곡 제목');
  const mockArtist = artist || (isEn ? 'Artist Name' : '아티스트');
  const activeGenreLabel =
    COVER_GENRE_OPTIONS.find((g) => g.value === selectedGenre)?.[isEn ? 'en' : 'ko'] ||
    selectedGenre.toUpperCase();
  const activeStyleLabel =
    activeArtStyles.find((s) => s.id === artStyle)?.label || artStyle;

  const wizardSteps = isEn
    ? [
        { num: 1, label: 'Market' },
        { num: 2, label: 'Style' },
        { num: 3, label: 'Details' },
        { num: 4, label: 'Create' },
      ]
    : [
        { num: 1, label: '마켓' },
        { num: 2, label: '스타일' },
        { num: 3, label: '디테일' },
        { num: 4, label: '생성' },
      ];

  return (
    <div className="app-stage-container" style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
      <div className="lounge-header" style={{ marginBottom: 0 }}>
        <h2 className="lounge-title">
          {isEn ? 'Create your album cover' : '앨범 커버를 만들어보세요'}
        </h2>
        <p className="lounge-subtitle">
          {isEn
            ? 'Pick 4 quick steps to generate 3 album cover concepts.'
            : '4단계 선택으로 앨범 커버 3종을 바로 제작합니다.'}
        </p>
      </div>

      {/* 인공지능기본법 사전 고지 & 저작권 면책 배너 */}
      <div
        style={{
          padding: '9px 12px',
          borderRadius: '10px',
          background: 'rgba(56, 189, 248, 0.08)',
          border: '1px solid rgba(56, 189, 248, 0.28)',
          fontSize: '11.5px',
          lineHeight: 1.55,
          color: '#bae6fd',
        }}
      >
        {isEn
          ? '🤖 Generative AI Service Notice: Artwork is created using generative AI. Downloaded PNG files embed AI provenance metadata (IPTC/XMP), and pure AI images may have copyright registration limits.'
          : '🤖 생성형 AI 사전 고지: 본 스튜디오는 생성형 AI를 활용해 앨범 커버를 제작합니다. 저장 파일에는 AI 생성 식별 메타데이터(IPTC/XMP)가 자동 포함되며, 순수 AI 생성물은 단독 저작권 등록이 제한될 수 있습니다.'}
      </div>

      {/* 단계형 위자드 진행 바 (생성 중/결과 화면 제외) */}
      {!loading && !result && (
        <div className="glass-panel cover-wizard-bar">
          <div className="cover-wizard-steps">
            {wizardSteps.map((st) => {
              const isCurrent = wizardStep === st.num;
              const isDone = wizardStep > st.num;
              return (
                <button
                  key={st.num}
                  type="button"
                  className={`cover-wizard-pill ${isCurrent ? 'current' : ''} ${isDone ? 'done' : ''}`}
                  onClick={() => setWizardStep(st.num)}
                >
                  <span className="cover-wizard-num">{isDone ? '✓' : st.num}</span>
                  <span>{st.label}</span>
                </button>
              );
            })}
          </div>
          {wizardStep > 1 && (
            <button
              type="button"
              className="cover-wizard-back-btn"
              onClick={() => setWizardStep((s) => Math.max(1, s - 1))}
            >
              {isEn ? '← Back' : '← 이전 단계'}
            </button>
          )}
        </div>
      )}

      {/* STEP 1: 타겟 차트 감성 기준 선택 (카드 클릭 시 즉시 STEP 2 이동) */}
      {!loading && !result && wizardStep === 1 && (
        <div className="glass-panel cover-step-card" style={{ padding: '14px' }}>
          <div style={{ marginBottom: '10px' }}>
            <div style={{ fontSize: '10.5px', fontWeight: 900, color: '#f472b6', letterSpacing: '0.5px', marginBottom: '3px' }}>
              STEP 1 / 4
            </div>
            <div style={{ fontSize: '15px', fontWeight: 900, color: '#ffffff' }}>
              {isEn ? 'Select Your Target Chart Visual Market' : '타겟 차트 감성 기준 선택'}
            </div>
            <div style={{ fontSize: '11.5px', color: '#a1a1aa', marginTop: '3px' }}>
              {isEn
                ? 'Tap a market card below to continue to Step 2.'
                : '카드를 선택하면 바로 다음 단계로 넘어갑니다.'}
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(250px, 1fr))', gap: '10px' }}>
            {(isEn
              ? [
                  {
                    key: 'kr',
                    badge: 'Korea Chart Optimized',
                    title: 'KR K-Chart Aesthetic Direction',
                    sub: 'Melon · Genie · FLO · Bugs Top 100',
                    desc: 'High-saturation focal accents and modern framing tuned for K-Chart CTR.',
                    accent: '#1ed760',
                    bgActive: 'linear-gradient(135deg, rgba(30,215,96,0.20) 0%, rgba(16,185,129,0.06) 100%)',
                    colors: (DEFAULT_GENRE_SIGNATURE[dna.genre] || DEFAULT_GENRE_SIGNATURE.pop).kr,
                  },
                  {
                    key: 'global',
                    badge: 'Worldwide Streaming & Reels',
                    title: 'GLOBAL 21-Market Chart Aesthetic',
                    sub: 'Billboard · Apple Music · Spotify Global',
                    desc: 'Bold high-contrast lighting and cinematic global streaming artwork grammar.',
                    accent: '#38bdf8',
                    bgActive: 'linear-gradient(135deg, rgba(56,189,248,0.22) 0%, rgba(139,92,246,0.08) 100%)',
                    colors: (DEFAULT_GENRE_SIGNATURE[dna.genre] || DEFAULT_GENRE_SIGNATURE.pop).global,
                  },
                ]
              : [
                  {
                    key: 'kr',
                    badge: '국내 음원 사이트 최적화',
                    title: 'KR 국내 K-차트 감성 기준',
                    sub: '멜론 · 지니 · 플로 · 벅스 TOP 100',
                    desc: '고채도 포인트와 인물·소품 클로즈업 중심의 국내 스트리밍 최적화 색감',
                    accent: '#1ed760',
                    bgActive: 'linear-gradient(135deg, rgba(30,215,96,0.20) 0%, rgba(16,185,129,0.06) 100%)',
                    colors: (DEFAULT_GENRE_SIGNATURE[dna.genre] || DEFAULT_GENRE_SIGNATURE.pop).kr,
                  },
                  {
                    key: 'global',
                    badge: '해외 스트리밍 & 릴스 최적화',
                    title: 'GLOBAL 글로벌 21개국 차트 감성',
                    sub: '빌보드 · 애플뮤직 · 스포티파이 글로벌',
                    desc: '과감한 명암 대비와 시네마틱 무드 중심의 글로벌 21개국 아트워크 문법',
                    accent: '#38bdf8',
                    bgActive: 'linear-gradient(135deg, rgba(56,189,248,0.22) 0%, rgba(139,92,246,0.08) 100%)',
                    colors: (DEFAULT_GENRE_SIGNATURE[dna.genre] || DEFAULT_GENRE_SIGNATURE.pop).global,
                  },
                ]
            ).map((item) => {
              const active = market === item.key;
              return (
                <div
                  key={item.key}
                  onClick={() => {
                    setMarket(item.key);
                    setWizardStep(2);
                  }}
                  style={{
                    padding: '13px 14px',
                    borderRadius: '13px',
                    cursor: 'pointer',
                    background: active ? item.bgActive : 'rgba(0,0,0,0.35)',
                    border: active ? `2px solid ${item.accent}` : '1px solid rgba(255,255,255,0.12)',
                    boxShadow: active ? `0 0 22px ${item.accent}2e` : 'none',
                    transition: 'all 0.18s ease',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    gap: '7px',
                  }}
                >
                  <div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
                      <span
                        style={{
                          fontSize: '10.5px',
                          fontWeight: 800,
                          padding: '2px 8px',
                          borderRadius: '999px',
                          background: active ? item.accent : 'rgba(255,255,255,0.08)',
                          color: active ? '#04130a' : '#a1a1aa',
                        }}
                      >
                        {item.badge}
                      </span>
                      <div style={{ display: 'flex', gap: '4px', alignItems: 'center' }}>
                        {item.colors.map((c, idx) => (
                          <span
                            key={c + idx}
                            title={`${isEn ? 'Signature Color' : '시그니처 컬러'} ${c}`}
                            style={{
                              width: '14px',
                              height: '14px',
                              borderRadius: '50%',
                              background: c,
                              border: '1px solid rgba(255,255,255,0.6)',
                              display: 'inline-block',
                            }}
                          />
                        ))}
                      </div>
                    </div>
                    <div style={{ fontSize: '15.5px', fontWeight: 900, color: '#ffffff' }}>
                      {item.title}
                    </div>
                    <div style={{ fontSize: '11.5px', fontWeight: 700, color: item.accent, marginTop: '3px' }}>
                      {item.sub}
                    </div>
                  </div>
                  <div style={{ fontSize: '11.5px', color: '#d4d4d8', lineHeight: 1.55 }}>
                    {item.desc}
                  </div>
                  <div style={{ fontSize: '12px', fontWeight: 800, color: item.accent, textAlign: 'right' }}>
                    {isEn ? 'Select & Next →' : '선택하고 다음으로 →'}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* STEP 2: 커버 장르 & 아트 스타일 선택 (아트 스타일 클릭 시 즉시 STEP 3 이동) */}
      {!loading && !result && wizardStep === 2 && (
        <div className="glass-panel cover-step-card" style={{ padding: '16px', display: 'flex', flexDirection: 'column', gap: '14px' }}>
          <div>
            <div style={{ fontSize: '11px', fontWeight: 900, color: '#f472b6', letterSpacing: '0.5px', marginBottom: '4px' }}>
              STEP 2 / 4
            </div>
            <div style={{ fontSize: '16px', fontWeight: 900, color: '#ffffff' }}>
              {isEn ? 'Pick Cover Genre & Art Style' : '커버 분위기와 아트 스타일을 골라주세요'}
            </div>
            <div style={{ fontSize: '12px', color: '#a1a1aa', marginTop: '4px' }}>
              {isEn
                ? 'Choose a cover mood genre if needed, then tap an Art Style card to jump to Step 3.'
                : '원하는 장르 감성을 확인한 뒤, 아래 아트 스타일을 클릭하면 바로 다음 단계로 넘어갑니다.'}
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', padding: '12px', borderRadius: '11px', background: 'rgba(0,0,0,0.28)', border: '1px solid rgba(255,255,255,0.08)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px' }}>
              <span style={{ fontSize: '12px', fontWeight: 800, color: '#1ed760' }}>
                {isEn ? 'Cover Genre & Track Sync (Optional)' : '커버 장르 & 최근 분석곡 연동 (선택)'}
              </span>
              <button
                type="button"
                onClick={refreshTracks}
                style={{ fontSize: '11px', background: 'transparent', color: '#a1a1aa', border: '1px solid rgba(255,255,255,0.12)', borderRadius: '8px', padding: '3px 8px', cursor: 'pointer' }}
              >
                {isEn ? 'Refresh' : '새로고침'}
              </button>
            </div>

            {tracks.length > 0 && (
              <select
                value={trackKey}
                onChange={(e) => {
                  const nextKey = e.target.value;
                  setTrackKey(nextKey);
                  const picked = tracks.find((t) => t.key === nextKey);
                  if (picked?.genre) setSelectedGenre(picked.genre);
                  setTitle('');
                }}
                style={inputStyle}
              >
                {tracks.map((t) => (
                  <option key={t.key} value={t.key}>
                    {t.name}
                  </option>
                ))}
              </select>
            )}

            <select
              value={selectedGenre}
              onChange={(e) => setSelectedGenre(e.target.value)}
              aria-label={isEn ? 'Cover Genre' : '커버 장르'}
              style={inputStyle}
            >
              {COVER_GENRE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {isEn ? `Cover Genre: ${opt.en}` : `커버 장르: ${opt.ko}`}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label style={labelStyle}>{isEn ? 'Art Direction Style (Tap to continue)' : '아트 스타일 (클릭 시 다음 단계로 이동)'}</label>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(125px, 1fr))', gap: '10px' }}>
              {activeArtStyles.map((s) => {
                const on = artStyle === s.id;
                return (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => {
                      setArtStyle(s.id);
                      setStyleTouched(true);
                      setWizardStep(3);
                    }}
                    style={{
                      padding: '12px 10px',
                      borderRadius: '11px',
                      cursor: 'pointer',
                      textAlign: 'center',
                      color: on ? '#1ed760' : '#e4e4e7',
                      background: on ? 'rgba(30,215,96,0.14)' : 'rgba(0,0,0,0.34)',
                      border: on ? '1.5px solid rgba(30,215,96,0.7)' : '1px solid rgba(255,255,255,0.12)',
                      fontSize: '12.5px',
                      fontWeight: 800,
                      transition: 'all 0.15s ease',
                    }}
                  >
                    <div style={{ height: '36px', borderRadius: '7px', marginBottom: '8px', background: `linear-gradient(120deg, ${s.colors.join(',')})` }} />
                    {s.label}
                    {s.id === recommended && <div style={{ fontSize: '10px', color: '#fbbf24', marginTop: '3px' }}>{isEn ? '★ AI Pick' : '★ AI 추천'}</div>}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="cover-wizard-nav-row">
            <button type="button" className="cover-wizard-sec-btn" onClick={() => setWizardStep(1)}>
              {isEn ? '← Market' : '← 차트 감성으로'}
            </button>
            <button type="button" className="cover-wizard-next-btn" onClick={() => setWizardStep(3)}>
              {isEn ? 'Next: Title & Scene →' : '다음: 타이틀·장면 →'}
            </button>
          </div>
        </div>
      )}

      {/* STEP 3: 타이틀 · 아티스트 · 장면/물건 입력 */}
      {!loading && !result && wizardStep === 3 && (
        <div className="glass-panel cover-step-card" style={{ padding: '16px', display: 'flex', flexDirection: 'column', gap: '14px' }}>
          <div>
            <div style={{ fontSize: '11px', fontWeight: 900, color: '#f472b6', letterSpacing: '0.5px', marginBottom: '4px' }}>
              STEP 3 / 4
            </div>
            <div style={{ fontSize: '16px', fontWeight: 900, color: '#ffffff' }}>
              {isEn ? 'Title, Artist & Visual Scene' : '타이틀과 원하는 장면을 적어주세요'}
            </div>
            <div style={{ fontSize: '12px', color: '#a1a1aa', marginTop: '4px' }}>
              {isEn
                ? 'All fields are optional — leave blank to let KKIRI design purely from chart aesthetics.'
                : '비워두셔도 괜찮습니다. 원하는 단어만 톡톡 골라 넣고 다음으로 넘어가세요.'}
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '12px' }}>
            <div>
              <label style={labelStyle}>{isEn ? 'Album / Single Title' : '앨범 타이틀'}</label>
              <input style={inputStyle} value={title} onChange={(e) => setTitle(e.target.value)} placeholder={isEn ? 'e.g. Midnight Chrome' : '예: Midnight Chrome'} maxLength={40} />
            </div>
            <div>
              <label style={labelStyle}>{isEn ? 'Artist Name' : '아티스트명'}</label>
              <input style={inputStyle} value={artist} onChange={(e) => setArtist(e.target.value)} placeholder={isEn ? 'e.g. KKIRI' : '예: KKIRI'} maxLength={30} />
            </div>
          </div>

          <div
            onClick={() => setTypography((v) => !v)}
            style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', cursor: 'pointer', padding: '11px 13px', borderRadius: '10px', background: 'rgba(0,0,0,0.3)', border: '1px solid rgba(255,255,255,0.08)' }}
          >
            <span style={{ fontSize: '12.5px', fontWeight: 800, color: '#e4e4e7' }}>
              {isEn ? 'Render Title & Artist Typography on Cover' : '앨범커버에 타이틀명/아티스트명 넣기'}
            </span>
            <span style={{ width: '42px', height: '23px', borderRadius: '999px', background: typography ? '#1ed760' : '#3f3f46', position: 'relative', transition: 'all 0.15s' }}>
              <span style={{ position: 'absolute', top: '3px', left: typography ? '22px' : '3px', width: '17px', height: '17px', borderRadius: '50%', background: '#fff', transition: 'all 0.15s' }} />
            </span>
          </div>
          <div style={{ fontSize: '11px', color: '#a1a1aa', marginTop: '-8px', paddingLeft: '2px' }}>
            {isEn
              ? '✨ Rendered in crisp lossless typography on 3000px export — adjust font style & position freely after generation.'
              : '✨ 생성 후 결과 화면에서 깨짐 없는 3000px 고화질 폰트·위치·마감 필터를 실시간으로 바꿀 수 있어요.'}
          </div>

          <div>
            <label style={labelStyle}>{isEn ? 'Scene & Objects to Include' : '넣고 싶은 장면·물건'}</label>
            <input style={inputStyle} value={userPrompt} onChange={(e) => setUserPrompt(e.target.value)} placeholder={isEn ? 'e.g. Rainy midnight city neon reflections' : '예: 비 오는 새벽 서울 네온사인'} maxLength={120} />
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '8px' }}>
              {activeMoodChips.map((c) => (
                <button key={c} type="button" onClick={() => addChip(c)} style={{ padding: '5px 10px', borderRadius: '999px', fontSize: '11.5px', fontWeight: 700, cursor: 'pointer', color: '#7dd3fc', background: 'rgba(56,189,248,0.1)', border: '1px solid rgba(56,189,248,0.35)' }}>
                  {c}
                </button>
              ))}
            </div>
          </div>

          <div className="cover-wizard-nav-row">
            <button type="button" className="cover-wizard-sec-btn" onClick={() => setWizardStep(2)}>
              {isEn ? '← Style' : '← 스타일 다시 고르기'}
            </button>
            <button type="button" className="cover-wizard-next-btn" onClick={() => setWizardStep(4)}>
              {isEn ? 'Next: Review & Generate →' : '다음: 최종 확인 →'}
            </button>
          </div>
        </div>
      )}

      {/* STEP 4: 최종 요약 확인 · 시그니처 팔레트 프리뷰 · 생성 실행 */}
      {!loading && !result && wizardStep === 4 && (
        <div className="glass-panel cover-step-card" style={{ padding: '16px', display: 'flex', flexDirection: 'column', gap: '14px' }}>
          <div>
            <div style={{ fontSize: '11px', fontWeight: 900, color: '#f472b6', letterSpacing: '0.5px', marginBottom: '4px' }}>
              STEP 4 / 4
            </div>
            <div style={{ fontSize: '16px', fontWeight: 900, color: '#ffffff' }}>
              {isEn ? 'Review & Paint 3 Cover Concepts' : '선택한 설정을 확인하고 커버 3종을 생성하세요'}
            </div>
          </div>

          <div className="cover-summary-grid">
            <button type="button" className="cover-summary-item" onClick={() => setWizardStep(1)}>
              <span>{isEn ? 'Market (Edit)' : '차트 감성 (수정)'}</span>
              <strong>{market === 'global' ? (isEn ? 'GLOBAL 21-Market' : '글로벌 21개국') : (isEn ? 'KR K-Chart' : '국내 K-차트')}</strong>
            </button>
            <button type="button" className="cover-summary-item" onClick={() => setWizardStep(2)}>
              <span>{isEn ? 'Genre · Style (Edit)' : '장르 · 스타일 (수정)'}</span>
              <strong>{activeGenreLabel} · {activeStyleLabel}</strong>
            </button>
            <button type="button" className="cover-summary-item" onClick={() => setWizardStep(3)}>
              <span>{isEn ? 'Title · Artist (Edit)' : '타이틀 · 아티스트 (수정)'}</span>
              <strong>
                {title || artist ? `${title || '-'} / ${artist || '-'}` : (isEn ? 'Auto / Minimal' : '자동 · 타이포 ' + (typography ? 'ON' : 'OFF'))}
              </strong>
            </button>
            <button type="button" className="cover-summary-item" onClick={() => setWizardStep(3)}>
              <span>{isEn ? 'Scene Motif (Edit)' : '장면 키워드 (수정)'}</span>
              <strong>{userPrompt || (isEn ? 'Chart Big-Data Auto' : '차트 빅데이터 자동 구성')}</strong>
            </button>
          </div>

          {/* 추출된 TF-IDF 시그니처 컬러 팔레트 */}
          <div style={{ padding: '12px', borderRadius: '11px', background: 'rgba(0,0,0,0.28)', border: '1px solid rgba(255,255,255,0.08)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px', fontSize: '11.5px' }}>
              <span style={{ fontWeight: 800, color: '#e4e4e7' }}>
                {isEn ? 'Chart Signature Color Palette' : '적용될 빅데이터 시그니처 컬러'}
              </span>
              <span style={{ color: '#7dd3fc', fontWeight: 700 }}>
                {genreTrendInfo.sampleCount.toLocaleString()} {isEn ? 'tracks DB' : '곡 실측'}
              </span>
            </div>
            <div style={{ display: 'flex', gap: '8px' }}>
              {genreTrendInfo.sigColors.map((c, idx) => (
                <div key={c + idx} style={{ flex: 1, textAlign: 'center', fontSize: '10.5px', color: '#d4d4d8' }}>
                  <div style={{ height: '30px', borderRadius: '7px', background: c, border: '1px solid rgba(255,255,255,0.2)', marginBottom: '4px' }} />
                  {c}
                </div>
              ))}
            </div>
          </div>

          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '11.5px', padding: '9px 12px', borderRadius: '10px', background: 'rgba(255,255,255,0.04)', border: '1px solid rgba(255,255,255,0.08)' }}>
            {user ? (
              isHubAdmin ? (
                <>
                  <span style={{ color: '#4ade80', fontWeight: 700 }}>
                    {isEn ? 'ADMIN Unlimited Access (0 Shells spent)' : 'ADMIN 무제한 권한 적용 중 (조개 차감 없음)'}
                  </span>
                  <span style={{ color: '#a1a1aa', fontSize: '11px' }}>∞</span>
                </>
              ) : (
                <>
                  <span style={{ color: '#e4e4e7' }}>
                    {isEn ? (
                      <>
                        🐚 Shells: <strong style={{ color: Number(shellTokens) >= effectiveCost ? '#1ed760' : '#fbbf24' }}>{shellTokens}/20</strong> / Cost: <strong style={{ color: '#f9a8d4' }}>{effectiveCost}</strong>
                      </>
                    ) : (
                      <>
                        🐚 보유 미션 조개 <strong style={{ color: Number(shellTokens) >= effectiveCost ? '#1ed760' : '#fbbf24' }}>{shellTokens}/20개</strong> / 1회 <strong style={{ color: '#f9a8d4' }}>{effectiveCost}개</strong>
                      </>
                    )}
                  </span>
                  <span style={{ color: coverDailyRemaining > 0 ? '#a1a1aa' : '#f87171', fontSize: '11px' }}>
                    {isEn
                      ? `Daily ${coverDailyRemaining}/1 left`
                      : `오늘 남은 생성 ${coverDailyRemaining}/1회`}
                  </span>
                </>
              )
            ) : (
              <span style={{ color: '#fbbf24' }}>
                {isEn
                  ? `Sign in required · Earn Mission Shells via Daily Missions (${COVER_SHELL_COST} Shells · 1/day)`
                  : `로그인 후 이용 가능 · 1일 1회 생성 · 🐚 조개 ${COVER_SHELL_COST}개 (미션으로 무료 적립)`}
              </span>
            )}
          </div>

          {error && <div style={{ fontSize: '12px', color: '#f87171' }}>{error}</div>}

          <div className="cover-wizard-nav-row">
            <button type="button" className="cover-wizard-sec-btn" onClick={() => setWizardStep(3)}>
              {isEn ? '← Details' : '← 이전 단계'}
            </button>
            <button
              type="button"
              onClick={handleRequestGenerate}
              disabled={loading || (!isHubAdmin && user && coverDailyRemaining <= 0)}
              style={{
                flex: 1,
                padding: '14px',
                borderRadius: '12px',
                border: 'none',
                cursor: loading ? 'wait' : 'pointer',
                background: (!user || (!isHubAdmin && (coverDailyRemaining <= 0 || Number(shellTokens) < effectiveCost))) ? 'linear-gradient(90deg,#3f3f46,#27272a)' : 'linear-gradient(90deg,#1ed760,#16a34a)',
                color: (!user || (!isHubAdmin && (coverDailyRemaining <= 0 || Number(shellTokens) < effectiveCost))) ? '#e4e4e7' : '#04130a',
                fontWeight: 900,
                fontSize: '13.5px',
                opacity: loading ? 0.7 : 1,
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '8px',
              }}
            >
              {!user ? (
                <>
                  <span>{isEn ? 'Sign In & Generate Covers' : '로그인하고 앨범 커버 생성'}</span>
                  <span className="btn-shell-badge muted">🐚 {COVER_SHELL_COST}</span>
                </>
              ) : isHubAdmin ? (
                <>
                  <span>{isEn ? 'Generate 3 Album Covers' : '앨범 커버 3종 생성'}</span>
                  <span className="btn-shell-badge">ADMIN ∞</span>
                </>
              ) : coverDailyRemaining <= 0 ? (
                <>
                  <span>{isEn ? 'Daily Limit Used (1/1)' : '오늘 생성 완료 (1일 1회 제한)'}</span>
                  <span className="btn-shell-badge muted">0 / 1</span>
                </>
              ) : Number(shellTokens) < effectiveCost ? (
                <>
                  <span>{isEn ? `Low Shells · ${shellTokens} left` : `미션으로 조개 모으기 · 보유 ${shellTokens}`}</span>
                  <span className="btn-shell-badge muted">🐚 {effectiveCost}</span>
                </>
              ) : (
                <>
                  <span>{isEn ? 'Generate 3 Album Covers' : '앨범 커버 3종 생성'}</span>
                  <span className="btn-shell-badge">🐚 {effectiveCost}</span>
                </>
              )}
            </button>
          </div>
        </div>
      )}

      {/* 생성 중 & 결과 쇼케이스 */}
      {(loading || result) && (
        <div className="glass-panel cover-step-card" style={{ padding: '16px', display: 'flex', flexDirection: 'column', gap: '14px' }}>
          {loading && (
            <div style={{ padding: '18px 14px', borderRadius: '12px', background: 'rgba(15, 15, 22, 0.75)', border: '1px solid rgba(30,215,96,0.35)', textAlign: 'center' }}>
              <div className="kkiri-loading-stage" style={{ width: '84px', height: '84px', marginBottom: '10px' }}>
                <img src="/kkiri-loading.webp" alt="KKIRI" />
              </div>

              <div style={{ fontSize: '15px', fontWeight: 900, color: '#1ed760', marginBottom: '6px' }}>
                {isEn ? 'KKIRI Studio is painting your custom album cover!' : 'KKIRI가 당신에게 딱 맞는 앨범 커버를 그리고 있어요!'}
              </div>
              <div style={{ fontSize: '13px', fontWeight: 800, color: '#ffffff', minHeight: '22px', marginBottom: '10px' }}>
                {activeCoverSteps[loadingStep]}
              </div>

              <div style={{ display: 'flex', justifyContent: 'center', gap: '8px', marginBottom: '12px' }}>
                {genreTrendInfo.sigColors.map((c, idx) => (
                  <span
                    key={c + idx}
                    style={{
                      width: '22px',
                      height: '22px',
                      borderRadius: '50%',
                      background: c,
                      border: '2px solid rgba(255,255,255,0.7)',
                      boxShadow: `0 0 12px ${c}`,
                      display: 'inline-block',
                    }}
                  />
                ))}
              </div>

              <div className="loading-step-bar" style={{ marginBottom: '14px' }}>
                <div
                  className="loading-step-fill"
                  style={{ width: `${((loadingStep + 1) / activeCoverSteps.length) * 100}%`, transition: 'width 0.5s ease' }}
                />
              </div>

              <div className="stepper-checklist" style={{ textAlign: 'left', display: 'flex', flexDirection: 'column', gap: '6px' }}>
                {activeCoverSteps.map((msg, idx) => (
                  <div
                    key={idx}
                    className={`stepper-item ${loadingStep === idx ? 'active' : loadingStep > idx ? 'done' : ''}`}
                    style={{
                      fontSize: '11.5px',
                      padding: '7px 10px',
                      borderRadius: '8px',
                      background: loadingStep === idx ? 'rgba(30,215,96,0.14)' : 'rgba(255,255,255,0.03)',
                      color: loadingStep === idx ? '#1ed760' : loadingStep > idx ? '#d4d4d8' : '#71717a',
                      fontWeight: loadingStep === idx ? 800 : 600,
                    }}
                  >
                    {loadingStep > idx ? '✓ ' : loadingStep === idx ? '▶ ' : '• '}
                    {msg}
                  </div>
                ))}
              </div>
            </div>
          )}

          {!loading && result && (
            <>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '8px' }}>
                <button
                  type="button"
                  className="cover-wizard-back-btn"
                  onClick={() => {
                    setResult(null);
                    setWizardStep(1);
                  }}
                >
                  {isEn ? '← New Cover Settings' : '← 설정 바꿔서 새로 만들기'}
                </button>
                <div style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
                  <Badge color="#38bdf8">
                    {result.market === 'global'
                      ? (isEn ? 'Global Chart Spec' : '글로벌 차트 기준')
                      : (isEn ? 'K-Chart Spec' : '국내 K-차트 기준')}
                  </Badge>
                  {result.mode === 'mock' && <Badge color="#fbbf24">{isEn ? 'Sample Preview' : '샘플(Mock) 모드'}</Badge>}
                </div>
              </div>
              <div style={{ fontSize: '14.5px', fontWeight: 900, color: '#e4e4e7' }}>
                {isEn ? '3 Generated Concepts · Pick Your Favorite' : '3종 시안 완성 · 마음에 드는 1장을 선택하세요'}
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '8px' }}>
                {result.covers.map((c) => {
                  const on = c.id === selectedId;
                  return (
                    <div key={c.id} onClick={() => setSelectedId(c.id)} style={{ cursor: 'pointer' }}>
                      <img src={c.image} alt={c.label} style={{ width: '100%', aspectRatio: '1 / 1', objectFit: 'cover', borderRadius: '10px', border: on ? '3px solid #1ed760' : '3px solid transparent', boxShadow: on ? '0 0 18px rgba(30,215,96,0.45)' : 'none', display: 'block', boxSizing: 'border-box' }} />
                      <div style={{ fontSize: '10.5px', fontWeight: 800, textAlign: 'center', marginTop: '5px', color: on ? '#1ed760' : '#a1a1aa' }}>{c.label}</div>
                    </div>
                  );
                })}
              </div>

              {selected && (
                <>
                  {/* 실시간 아트워크 마감 & 타이포 스튜디오 */}
                  <div className="cover-finish-panel">
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                      <span style={{ fontSize: '13px', fontWeight: 900, color: '#ffffff' }}>
                        {isEn ? 'Pro Typography & Finish Studio' : '실시간 타이포 & 아트워크 마감 스튜디오'}
                      </span>
                      <span style={{ fontSize: '11px', fontWeight: 700, color: '#1ed760' }}>
                        {isEn ? 'Free real-time tuning · 3000px lossless' : '조개 소모 없이 실시간 수정 · 3000px 적용'}
                      </span>
                    </div>

                    <div className="cover-finish-hero">
                      <img
                        src={finishedPreviewUrl || selected.image}
                        alt={selected.label}
                        className="cover-finish-hero-img"
                      />
                    </div>

                    <div>
                      <div className="cover-finish-section-label">
                        {isEn ? 'Typography Layout' : '타이포 레이아웃'}
                      </div>
                      <div className="cover-finish-pills">
                        {TYPO_PRESETS.map((p) => (
                          <button
                            key={p.id}
                            type="button"
                            className={`cover-finish-pill ${typoStyle === p.id ? 'active' : ''}`}
                            onClick={() => setTypoStyle(p.id)}
                          >
                            {isEn ? p.en : p.ko}
                          </button>
                        ))}
                      </div>
                    </div>

                    {typoStyle !== 'none' && (
                      <div className="cover-finish-inputs">
                        <input
                          style={inputStyle}
                          value={title}
                          onChange={(e) => setTitle(e.target.value)}
                          placeholder={isEn ? 'Edit Title...' : '타이틀 입력/수정'}
                          maxLength={40}
                          aria-label={isEn ? 'Cover Title' : '커버 타이틀'}
                        />
                        <input
                          style={inputStyle}
                          value={artist}
                          onChange={(e) => setArtist(e.target.value)}
                          placeholder={isEn ? 'Edit Artist...' : '아티스트 입력/수정'}
                          maxLength={30}
                          aria-label={isEn ? 'Cover Artist' : '커버 아티스트'}
                        />
                      </div>
                    )}

                    <div>
                      <div className="cover-finish-section-label">
                        {isEn ? 'Artwork Finishing Filter' : '아트워크 마감 필터'}
                      </div>
                      <div className="cover-finish-pills">
                        {FINISH_PRESETS.map((f) => (
                          <button
                            key={f.id}
                            type="button"
                            className={`cover-finish-pill ${finishPreset === f.id ? 'active' : ''}`}
                            onClick={() => setFinishPreset(f.id)}
                          >
                            {isEn ? f.en : f.ko}
                          </button>
                        ))}
                        <button
                          type="button"
                          className={`cover-finish-pill ${showExplicit ? 'active' : ''}`}
                          onClick={() => setShowExplicit((v) => !v)}
                        >
                          {showExplicit ? '✓ Explicit' : '+ Explicit'}
                        </button>
                      </div>
                    </div>
                  </div>

                  <div style={{ display: 'flex', gap: '6px' }}>
                    {(isEn ? [['spotify', 'Spotify'], ['melon', 'Melon']] : [['spotify', '스포티파이'], ['melon', '멜론']]).map(([k, l]) => (
                      <button key={k} type="button" onClick={() => setMockupMode(k)} style={{ flex: 1, padding: '7px', borderRadius: '8px', cursor: 'pointer', fontSize: '12px', fontWeight: 800, color: mockupMode === k ? '#1ed760' : '#a1a1aa', background: mockupMode === k ? 'rgba(30,215,96,0.12)' : 'transparent', border: mockupMode === k ? '1px solid rgba(30,215,96,0.5)' : '1px solid rgba(255,255,255,0.1)' }}>
                        {l}
                      </button>
                    ))}
                  </div>

                  {/* 모바일 스트리밍 플레이어 목업 */}
                  <div style={{ width: '250px', margin: '0 auto', borderRadius: '34px', padding: '10px', background: '#0b0b0f', border: '3px solid #27272a', boxShadow: '0 10px 40px rgba(0,0,0,0.6)' }}>
                    <div style={{ borderRadius: '26px', padding: '18px 16px 16px', background: isSpotify ? `linear-gradient(180deg, ${palette[0]}55, #121212 70%)` : 'linear-gradient(180deg, #1a2e1a, #0d0d0d 70%)', color: '#fff' }}>
                      <div style={{ fontSize: '10px', textAlign: 'center', opacity: 0.7, marginBottom: '12px' }}>
                        {isSpotify ? (isEn ? '▾  Now Playing' : '▾  지금 재생 중') : (isEn ? '‹  Melon Player' : '‹  멜론 플레이어')}
                      </div>
                      <img src={finishedPreviewUrl || selected.image} alt="mockup cover" style={{ width: '100%', aspectRatio: '1 / 1', objectFit: 'cover', borderRadius: isSpotify ? '6px' : '50%', boxShadow: '0 8px 24px rgba(0,0,0,0.5)', display: 'block' }} />
                      <div style={{ marginTop: '14px', textAlign: isSpotify ? 'left' : 'center' }}>
                        <div style={{ fontSize: '15px', fontWeight: 800, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{mockTitle}</div>
                        <div style={{ fontSize: '12px', opacity: 0.7 }}>{mockArtist}</div>
                      </div>
                      <div style={{ height: '4px', borderRadius: '2px', background: 'rgba(255,255,255,0.2)', marginTop: '12px' }}>
                        <div style={{ width: '38%', height: '100%', borderRadius: '2px', background: isSpotify ? '#fff' : '#00cd3c' }} />
                      </div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '9px', opacity: 0.6, marginTop: '4px' }}><span>1:14</span><span>3:12</span></div>
                      <div style={{ display: 'flex', justifyContent: 'space-around', alignItems: 'center', marginTop: '8px', fontSize: '18px' }}>
                        <span>⏮</span>
                        <span style={{ width: '40px', height: '40px', borderRadius: '50%', background: isSpotify ? '#fff' : '#00cd3c', color: '#000', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '16px' }}>▶</span>
                        <span>⏭</span>
                      </div>
                    </div>
                  </div>

                  <button type="button" onClick={() => handleRequestExport('square')} disabled={!!exporting} style={{ padding: '12px', borderRadius: '10px', border: 'none', cursor: 'pointer', background: '#1ed760', color: '#04130a', fontWeight: 900, fontSize: '12.5px' }}>
                    {exporting === 'square'
                      ? (isEn ? 'Exporting...' : '저장 중...')
                      : (isEn ? '↓ Export 3000px Master Artwork (1:1 PNG)' : '↓ 유통사 등록용 고해상도 자켓 다운로드 (1:1 정사각형 PNG)')}
                  </button>
                  <button type="button" onClick={() => handleRequestExport('vertical')} disabled={!!exporting} style={{ padding: '12px', borderRadius: '10px', cursor: 'pointer', background: 'rgba(139,92,246,0.18)', border: '1px solid rgba(139,92,246,0.55)', color: '#e9d5ff', fontWeight: 900, fontSize: '12.5px' }}>
                    {exporting === 'vertical'
                      ? (isEn ? 'Exporting...' : '저장 중...')
                      : (isEn ? '↓ Export Vertical Promo Canvas (9:16 PNG)' : '↓ 릴스·쇼츠·틱톡 배경용 세로 버전 저장 (9:16 세로형 PNG)')}
                  </button>
                </>
              )}
            </>
          )}
        </div>
      )}

      {/* 안내 모달 */}
      {showUpgrade && (
        <div onClick={() => setShowUpgrade(false)} style={{ position: 'fixed', inset: 0, zIndex: 1000, background: 'rgba(0,0,0,0.7)', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '16px' }}>
          <div onClick={(e) => e.stopPropagation()} className="glass-panel" style={{ maxWidth: '360px', width: '100%', padding: '22px', borderRadius: '16px', background: '#14141a', border: '1px solid rgba(30,215,96,0.4)' }}>
            <div style={{ fontSize: '17px', fontWeight: 900, color: '#1ed760', marginBottom: '8px' }}>
              {isEn ? 'Mission Shells Required' : '미션 조개 안내'}
            </div>
            <div style={{ fontSize: '13px', color: '#d4d4d8', lineHeight: 1.7, marginBottom: '16px' }}>
              {isEn
                ? 'AI Cover Art (3 concepts + 3000px export) uses 5 Mission Shells (max 1/day). Earn Shells for free via Daily Missions!'
                : 'AI 앨범 커버 3종 생성은 1일 최대 1회, 미션 조개 5개로 무료 이용할 수 있어요. 오늘의 미션에서 조개를 모아보세요!'}
            </div>
            <button
              type="button"
              onClick={() => {
                setShowUpgrade(false);
                onOpenShop?.({ requiredShells: effectiveCost, featureName: isEn ? 'AI Cover Art Studio' : 'AI 앨범 커버 3종 생성' });
              }}
              style={{ width: '100%', padding: '12px', borderRadius: '10px', border: 'none', background: '#1ed760', color: '#04130a', fontWeight: 900, cursor: 'pointer', marginBottom: '8px' }}
            >
              {isEn ? 'View Daily Missions →' : '오늘의 미션 보기 →'}
            </button>
            <button type="button" onClick={() => setShowUpgrade(false)} style={{ width: '100%', padding: '8px', background: 'transparent', border: 'none', color: '#71717a', cursor: 'pointer', fontSize: '12px' }}>
              {isEn ? 'Close' : '닫기'}
            </button>
          </div>
        </div>
      )}

      {/* AI 생성물 다운로드 1회 법적 고지 모달 */}
      {pendingExportType && (
        <div
          onClick={() => setPendingExportType('')}
          style={{
            position: 'fixed',
            inset: 0,
            zIndex: 1100,
            background: 'rgba(0, 0, 0, 0.72)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '16px',
          }}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="glass-panel"
            style={{
              maxWidth: '390px',
              width: '100%',
              padding: '20px',
              borderRadius: '16px',
              background: '#14141a',
              border: '1px solid rgba(56, 189, 248, 0.45)',
            }}
          >
            <div style={{ fontSize: '15.5px', fontWeight: 900, color: '#38bdf8', marginBottom: '10px' }}>
              {isEn ? 'AI Artwork Download Notice' : '생성형 AI 아트워크 다운로드 안내'}
            </div>
            <div style={{ fontSize: '12.5px', color: '#e4e4e7', lineHeight: 1.65, marginBottom: '14px' }}>
              {isEn ? (
                <>
                  <p style={{ margin: '0 0 8px' }}>• This artwork was created using generative AI.</p>
                  <p style={{ margin: '0 0 8px' }}>• An IPTC/XMP provenance tag (<strong>trainedAlgorithmicMedia</strong>) is automatically embedded in the PNG file.</p>
                  <p style={{ margin: 0 }}>• Pure AI-generated images may have copyright registration limits; please check your distributor&apos;s AI cover guidelines.</p>
                </>
              ) : (
                <>
                  <p style={{ margin: '0 0 8px' }}>• 본 이미지는 <strong>생성형 AI를 활용하여 제작</strong>되었습니다.</p>
                  <p style={{ margin: '0 0 8px' }}>• 다운로드되는 PNG 파일 내부에는 법적 표시 기준에 맞춘 AI 식별 메타데이터(<strong>IPTC/XMP trainedAlgorithmicMedia</strong>)가 자동 삽입됩니다.</p>
                  <p style={{ margin: 0 }}>• 순수 AI 생성물은 단독 저작권 등록이 제한될 수 있으며, 음원 유통사별 AI 커버 정책을 함께 확인해 주세요.</p>
                </>
              )}
            </div>
            <div style={{ display: 'flex', gap: '8px' }}>
              <button
                type="button"
                onClick={() => setPendingExportType('')}
                style={{
                  flex: 1,
                  padding: '10px',
                  borderRadius: '10px',
                  border: '1px solid rgba(255,255,255,0.14)',
                  background: 'transparent',
                  color: '#a1a1aa',
                  fontWeight: 700,
                  cursor: 'pointer',
                  fontSize: '12.5px',
                }}
              >
                {isEn ? 'Cancel' : '취소'}
              </button>
              <button
                type="button"
                onClick={confirmAiNoticeAndExport}
                style={{
                  flex: 1.6,
                  padding: '10px',
                  borderRadius: '10px',
                  border: 'none',
                  background: '#1ed760',
                  color: '#04130a',
                  fontWeight: 900,
                  cursor: 'pointer',
                  fontSize: '12.5px',
                }}
              >
                {isEn ? 'Confirm & Download' : '확인하고 다운로드'}
              </button>
            </div>
          </div>
        </div>
      )}

      <ShellConfirmModal
        isOpen={showShellConfirm}
        onClose={() => setShowShellConfirm(false)}
        onConfirm={executeGenerate}
        cost={effectiveCost}
        currentBalance={Number(shellTokens ?? 0)}
        isAdmin={isHubAdmin}
        lang={lang}
        onOpenShop={onOpenShop}
        title={
          isHubAdmin
            ? (isEn ? 'Generate 3 Covers (ADMIN ∞)?' : '앨범 커버 3종 생성 (ADMIN)')
            : (isEn ? `🐚 ${effectiveCost} Shells required` : `🐚 조개 ${effectiveCost}개가 필요해요!`)
        }
        message={
          isEn
            ? 'KKIRI will paint 3 custom cover concepts (Daily limit: 1/day).\nReady to start?'
            : 'KKIRI가 물감 풀어서 3종 커버를 그려드릴게요 (하루 최대 1회).\n지금 바로 시작할까요?'
        }
        confirmLabel={
          isHubAdmin
            ? (isEn ? 'Generate Covers (ADMIN ∞)' : '커버 생성 (ADMIN)')
            : (isEn ? `🐚 Spend ${effectiveCost} & Start` : `🐚 ${effectiveCost}개 쓰고 시작`)
        }
        cancelLabel={isEn ? 'Cancel' : '취소'}
      />
    </div>
  );
}
