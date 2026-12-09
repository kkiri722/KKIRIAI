export const MAX_AUDIO_MB = 25;
export const MAX_AUDIO_BYTES = MAX_AUDIO_MB * 1024 * 1024;
export const MAX_AUDIO_DURATION_SEC = 360;

export function formatAudioDuration(seconds) {
  const totalSec = Math.max(0, Math.round(Number(seconds || 0)));
  const mins = Math.floor(totalSec / 60);
  const secs = totalSec % 60;
  return `${mins}:${String(secs).padStart(2, '0')}`;
}

export function probeAudioDurationSec(file) {
  return new Promise((resolve) => {
    if (!file || typeof document === 'undefined' || typeof URL === 'undefined') {
      resolve(null);
      return;
    }

    const audio = document.createElement('audio');
    const objectUrl = URL.createObjectURL(file);
    let settled = false;
    let timer = null;

    const cleanup = (result) => {
      if (settled) return;
      settled = true;
      if (timer) clearTimeout(timer);
      audio.onloadedmetadata = null;
      audio.onerror = null;
      try {
        audio.removeAttribute('src');
        audio.load();
      } catch {
        /* ignore cleanup errors */
      }
      URL.revokeObjectURL(objectUrl);
      resolve(result);
    };

    timer = setTimeout(() => cleanup(null), 2500);
    audio.preload = 'metadata';
    audio.onloadedmetadata = () => {
      const dur = Number(audio.duration);
      cleanup(Number.isFinite(dur) && dur > 0 ? dur : null);
    };
    audio.onerror = () => cleanup(null);
    audio.src = objectUrl;
  });
}

export async function validateAudioFileClient(file, { isEn = false } = {}) {
  if (!file) {
    return { ok: false, reason: 'missing', message: '' };
  }

  if (file.size > MAX_AUDIO_BYTES) {
    return {
      ok: false,
      reason: 'size',
      message: isEn
        ? `⚠️ File size exceeds ${MAX_AUDIO_MB}MB. Please convert to MP3 or compress below ${MAX_AUDIO_MB}MB before uploading.`
        : `⚠️ 파일 용량이 ${MAX_AUDIO_MB}MB를 초과합니다. 원활한 AI 분석을 위해 MP3 파일로 변환하거나 용량을 줄여서 업로드해 주세요!`,
    };
  }

  const durationSec = await probeAudioDurationSec(file);
  if (durationSec !== null && durationSec > MAX_AUDIO_DURATION_SEC + 0.5) {
    const durLabel = formatAudioDuration(durationSec);
    const maxMin = Math.round(MAX_AUDIO_DURATION_SEC / 60);
    return {
      ok: false,
      reason: 'duration',
      durationSec,
      message: isEn
        ? `⚠️ Track length (${durLabel}) exceeds the ${maxMin}-minute limit. Please upload a track ${maxMin} minutes or shorter.`
        : `⚠️ 곡 길이(${durLabel})가 너무 깁니다! 원활한 분석·마스터링을 위해 최대 ${maxMin}분 이하 음원만 업로드해 주세요.`,
    };
  }

  return { ok: true, durationSec };
}
