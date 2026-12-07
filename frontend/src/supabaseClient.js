import { createClient } from '@supabase/supabase-js';

const supabaseUrl =
  import.meta.env.VITE_SUPABASE_URL || 'https://jinythhqgbrklnbabklx.supabase.co';
const supabaseAnonKey =
  import.meta.env.VITE_SUPABASE_ANON_KEY || 'sb_publishable_5HKAt-NGu7RufucCGEEbLw_A-cblrIq';

let supabaseInstance = null;

if (supabaseUrl && supabaseAnonKey) {
  try {
    supabaseInstance = createClient(supabaseUrl, supabaseAnonKey);
    if (typeof document !== 'undefined' && typeof supabaseInstance?.auth?.startAutoRefresh === 'function') {
      document.addEventListener('visibilitychange', () => {
        try {
          if (document.visibilityState === 'visible') {
            supabaseInstance.auth.startAutoRefresh();
          } else {
            supabaseInstance.auth.stopAutoRefresh();
          }
        } catch {
          // ignore
        }
      });
    }
  } catch (err) {
    console.warn('Supabase 초기화 예외:', err);
  }
}

export async function getFreshAccessToken(forceRefresh = false) {
  if (!supabaseInstance) return '';
  if (forceRefresh) {
    try {
      const { data: refreshed, error } = await supabaseInstance.auth.refreshSession();
      return !error ? (refreshed?.session?.access_token || '') : '';
    } catch {
      return '';
    }
  }

  try {
    const { data } = await supabaseInstance.auth.getSession();
    const session = data?.session;
    const expMs = Number(session?.expires_at || 0) * 1000;
    if (session?.access_token && expMs > Date.now() + 90_000) {
      return session.access_token;
    }

    const { data: refreshed, error } = await supabaseInstance.auth.refreshSession();
    if (!error && refreshed?.session?.access_token) {
      return refreshed.session.access_token;
    }
    if (session?.access_token && expMs > Date.now() + 5_000) {
      return session.access_token;
    }
  } catch {
    // ignore refresh lookup failure
  }
  return '';
}

export const supabase = supabaseInstance;
