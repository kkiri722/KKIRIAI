// 1곡 분석(SingleAnalyzer)과 다중 비교(TitleSelector)가 공유하는 클라이언트 분석 결과 캐시
const _memCache = new Map();
const _sessionAudioFiles =
  typeof globalThis !== 'undefined'
    ? (globalThis.__kkiriSessionAudioFiles || (globalThis.__kkiriSessionAudioFiles = new Map()))
    : new Map();
const STORAGE_KEY = 'kkiri_predict_cache_v5_1';
const MAX_STORED = 12;

export function rememberSessionAudioFile(entryId, fileName, fileObj) {
  if (!(fileObj instanceof File)) return;
  if (entryId !== null && entryId !== undefined && entryId !== '') {
    _sessionAudioFiles.set(`id:${String(entryId)}`, fileObj);
  }
  const cleanName = String(fileName || fileObj.name || '').trim();
  if (cleanName) {
    _sessionAudioFiles.set(`name:${cleanName}`, fileObj);
  }
}

export function getSessionAudioFile(entryId, fileName) {
  if (entryId !== null && entryId !== undefined && entryId !== '') {
    const byId = _sessionAudioFiles.get(`id:${String(entryId)}`);
    if (byId instanceof File) return byId;
  }
  const cleanName = String(fileName || '').trim();
  if (cleanName) {
    const byName = _sessionAudioFiles.get(`name:${cleanName}`);
    if (byName instanceof File) return byName;
  }
  return null;
}

export function makePredictCacheKey(file, genre = 'auto', explicit = false) {
  if (!file) return '';
  return `${file.name || 'track'}_${file.size || 0}_${file.lastModified || 0}_${genre}_${explicit ? 1 : 0}`;
}

export function getCachedPrediction(key) {
  if (!key) return null;
  if (_memCache.has(key)) return _memCache.get(key);
  try {
    const stored = JSON.parse(sessionStorage.getItem(STORAGE_KEY) || '{}');
    if (stored[key]) {
      _memCache.set(key, stored[key]);
      return stored[key];
    }
  } catch { /* ignore */ }
  return null;
}

export function setCachedPrediction(key, data) {
  if (!key || !data || data.status !== 'success') return;
  _memCache.set(key, data);
  try {
    const stored = JSON.parse(sessionStorage.getItem(STORAGE_KEY) || '{}');
    stored[key] = data;
    const keys = Object.keys(stored);
    if (keys.length > MAX_STORED) {
      delete stored[keys[0]];
    }
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(stored));
  } catch { /* ignore quota errors */ }
}
