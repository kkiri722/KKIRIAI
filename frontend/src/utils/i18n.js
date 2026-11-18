const LANG_STORAGE_KEY = 'kkiri_lang';

export function getInitialLang() {
  try {
    const saved = localStorage.getItem(LANG_STORAGE_KEY);
    if (saved === 'ko' || saved === 'en') {
      return saved;
    }
  } catch { /* ignore storage error */ }

  try {
    const browserLang = String(navigator.language || navigator.userLanguage || '').toLowerCase();
    if (browserLang.startsWith('ko')) {
      return 'ko';
    }
    return 'en';
  } catch {
    return 'ko';
  }
}

export function setStoredLang(lang) {
  try {
    if (lang === 'ko' || lang === 'en') {
      localStorage.setItem(LANG_STORAGE_KEY, lang);
    }
  } catch { /* ignore storage error */ }
}
