import React, { useState, useEffect, useRef } from 'react';
import { supabase } from '../supabaseClient';

const GOOGLE_CLIENT_ID =
  import.meta.env.VITE_GOOGLE_CLIENT_ID ||
  '774281555198-ffno5091d2fbvg82ct3fttsi97g9emqa.apps.googleusercontent.com';

const DEFAULT_API_BASE_URL =
  import.meta.env.VITE_API_URL || 'https://kkiri722-kkiri722-hit-backend.hf.space';

const LOGIN_LOCK_STORAGE_KEY = 'kkiri_login_lock_v1';
const MAX_LOGIN_ATTEMPTS = 5;
const LOCKOUT_MS = 10 * 60 * 1000;

function readLocalLockMap() {
  try {
    const raw = localStorage.getItem(LOGIN_LOCK_STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : {};
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch {
    return {};
  }
}

function writeLocalLockMap(map) {
  try {
    localStorage.setItem(LOGIN_LOCK_STORAGE_KEY, JSON.stringify(map));
  } catch {
    /* ignore storage quota errors */
  }
}

function getLocalLockState(emailNorm) {
  if (!emailNorm) return { count: 0, lockedUntil: 0, remainingSec: 0 };
  const map = readLocalLockMap();
  const entry = map[emailNorm];
  if (!entry || typeof entry !== 'object') {
    return { count: 0, lockedUntil: 0, remainingSec: 0 };
  }
  const now = Date.now();
  const lockedUntil = Number(entry.lockedUntil || 0);
  if (lockedUntil > now) {
    return {
      count: Number(entry.count || MAX_LOGIN_ATTEMPTS),
      lockedUntil,
      remainingSec: Math.max(1, Math.ceil((lockedUntil - now) / 1000)),
    };
  }
  if (lockedUntil > 0) {
    delete map[emailNorm];
    writeLocalLockMap(map);
    return { count: 0, lockedUntil: 0, remainingSec: 0 };
  }
  return { count: Number(entry.count || 0), lockedUntil: 0, remainingSec: 0 };
}

function setLocalLockState(emailNorm, count, lockedUntil = 0) {
  if (!emailNorm) return;
  const map = readLocalLockMap();
  if (count <= 0 && !lockedUntil) {
    delete map[emailNorm];
  } else {
    map[emailNorm] = { count, lockedUntil };
  }
  writeLocalLockMap(map);
}

function formatCountdownText(sec, isEn) {
  const s = Math.max(1, Number(sec || 0));
  const mins = Math.floor(s / 60);
  const rem = s % 60;
  if (isEn) {
    if (mins > 0 && rem > 0) return `${mins}m ${rem}s`;
    if (mins > 0) return `${mins}m`;
    return `${rem}s`;
  }
  if (mins > 0 && rem > 0) return `${mins}분 ${rem}초`;
  if (mins > 0) return `${mins}분`;
  return `${rem}초`;
}

export default function AuthModal({
  isOpen,
  onClose,
  onAuthSuccess,
  apiBaseUrl = '',
  lang = 'ko',
}) {
  const isEn = lang === 'en';
  const effectiveApiBase = apiBaseUrl || DEFAULT_API_BASE_URL;
  const [mode, setMode] = useState('login'); // 'login' | 'signup'
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [noticeMsg, setNoticeMsg] = useState('');
  const [gsiReady, setGsiReady] = useState(false);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const googleBtnRef = useRef(null);

  const normalizedEmail = email.trim().toLowerCase();
  const lockInfo = mode === 'login' ? getLocalLockState(normalizedEmail) : { count: 0, lockedUntil: 0, remainingSec: 0 };
  const activeLockRemainingSec =
    lockInfo.lockedUntil > nowMs
      ? Math.max(1, Math.ceil((lockInfo.lockedUntil - nowMs) / 1000))
      : 0;
  const isLoginLocked = mode === 'login' && activeLockRemainingSec > 0;

  useEffect(() => {
    if (!isOpen || !isLoginLocked) return undefined;
    const id = setInterval(() => {
      setNowMs(Date.now());
    }, 1000);
    return () => clearInterval(id);
  }, [isOpen, isLoginLocked]);

  useEffect(() => {
    if (!isOpen || !supabase) return;

    let cancelled = false;

    const initGoogleGsi = async () => {
      if (!window.google?.accounts?.id || !googleBtnRef.current) return;

      try {
        const randomBytes = new Uint8Array(16);
        window.crypto.getRandomValues(randomBytes);
        const rawNonce = Array.from(randomBytes)
          .map((b) => b.toString(16).padStart(2, '0'))
          .join('');
        const encoded = new TextEncoder().encode(rawNonce);
        const hashBuffer = await window.crypto.subtle.digest('SHA-256', encoded);
        const hashedNonce = Array.from(new Uint8Array(hashBuffer))
          .map((b) => b.toString(16).padStart(2, '0'))
          .join('');

        if (cancelled) return;

        window.google.accounts.id.initialize({
          client_id: GOOGLE_CLIENT_ID,
          nonce: hashedNonce,
          callback: async (response) => {
            if (!response?.credential) return;
            setErrorMsg('');
            setLoading(true);
            try {
              const { data, error } = await supabase.auth.signInWithIdToken({
                provider: 'google',
                token: response.credential,
                nonce: rawNonce,
              });
              if (error) throw error;
              if (data?.user) {
                if (onAuthSuccess) onAuthSuccess(data.user);
                onClose();
              }
            } catch (err) {
              setErrorMsg(err.message || 'Google 토큰 인증 중 오류가 발생했습니다.');
            } finally {
              setLoading(false);
            }
          },
        });

        googleBtnRef.current.innerHTML = '';
        window.google.accounts.id.renderButton(googleBtnRef.current, {
          type: 'standard',
          theme: 'filled_black',
          size: 'large',
          text: 'continue_with',
          shape: 'rectangular',
          width: 320,
          logo_alignment: 'left',
        });
        setGsiReady(true);
      } catch {
        setGsiReady(false);
      }
    };

    const timer = setTimeout(initGoogleGsi, 120);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [isOpen, onAuthSuccess, onClose]);

  if (!isOpen) return null;

  const handleGoogleLogin = async () => {
    if (!supabase) {
      setErrorMsg('Supabase 환경변수가 설정되지 않았습니다.');
      return;
    }
    setErrorMsg('');
    setLoading(true);
    try {
      const { error } = await supabase.auth.signInWithOAuth({
        provider: 'google',
        options: {
          redirectTo: window.location.origin,
        },
      });
      if (error) throw error;
    } catch (err) {
      setErrorMsg(err.message || 'Google 로그인 중 오류가 발생했습니다.');
      setLoading(false);
    }
  };

  const handleEmailAuth = async (e) => {
    e.preventDefault();
    if (!supabase) {
      setErrorMsg('Supabase 환경변수가 설정되지 않았습니다.');
      return;
    }
    if (!email.trim() || !password.trim()) {
      setErrorMsg('이메일과 비밀번호를 모두 입력해 주세요.');
      return;
    }
    if (password.length < 6) {
      setErrorMsg('비밀번호는 최소 6자 이상이어야 합니다.');
      return;
    }

    const cleanEmail = email.trim();
    const cleanEmailLower = cleanEmail.toLowerCase();

    if (mode === 'login') {
      const preLock = getLocalLockState(cleanEmailLower);
      if (preLock.remainingSec > 0) {
        setNowMs(Date.now());
        setErrorMsg(
          isEn
            ? `Login temporarily locked after ${MAX_LOGIN_ATTEMPTS} consecutive failures. Try again in ${formatCountdownText(preLock.remainingSec, true)}.`
            : `로그인 ${MAX_LOGIN_ATTEMPTS}회 연속 실패로 10분간 로그인이 제한되었습니다. (${formatCountdownText(preLock.remainingSec, false)} 후 다시 시도)`
        );
        return;
      }
    }

    setErrorMsg('');
    setNoticeMsg('');
    setLoading(true);

    try {
      if (mode === 'signup') {
        const { data, error } = await supabase.auth.signUp({
          email: cleanEmail,
          password,
          options: {
            data: {
              full_name: displayName.trim() || cleanEmail.split('@')[0],
            },
          },
        });
        if (error) throw error;

        if (data?.user && data?.session) {
          if (onAuthSuccess) onAuthSuccess(data.user);
          onClose();
        } else if (data?.user) {
          setNoticeMsg(
            isEn
              ? 'Verification email sent. Please confirm from your inbox before signing in.'
              : '가입 확인 메일을 발송했습니다. 메일함에서 인증을 완료한 뒤 로그인해 주세요.'
          );
        }
      } else {
        let handledByProxy = false;
        try {
          const res = await fetch(`${effectiveApiBase}/api/auth/login`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              email: cleanEmailLower,
              password,
              lang: isEn ? 'en' : 'ko',
            }),
          });
          const data = await res.json().catch(() => null);

          if (res.ok && data?.access_token && data?.refresh_token) {
            handledByProxy = true;
            setLocalLockState(cleanEmailLower, 0, 0);
            const { data: sessData, error: sessErr } = await supabase.auth.setSession({
              access_token: data.access_token,
              refresh_token: data.refresh_token,
            });
            if (sessErr) throw sessErr;
            const loggedUser = sessData?.user || data.user;
            if (loggedUser) {
              if (onAuthSuccess) onAuthSuccess(loggedUser);
              onClose();
            }
            return;
          }

          if (res.status === 429) {
            handledByProxy = true;
            const retrySec = Math.max(1, Number(data?.retry_after_sec || 600));
            const lockedUntil = Date.now() + retrySec * 1000;
            setLocalLockState(cleanEmailLower, MAX_LOGIN_ATTEMPTS, lockedUntil);
            setNowMs(Date.now());
            setErrorMsg(
              data?.detail ||
                (isEn
                  ? `Too many failed attempts. Locked for ${formatCountdownText(retrySec, true)}.`
                  : `로그인 5회 연속 실패로 10분간 제한됩니다. (${formatCountdownText(retrySec, false)} 후 다시 시도)`)
            );
            return;
          }

          if (res.status === 401) {
            handledByProxy = true;
            const failedCount = Number(data?.failed_count || 1);
            setLocalLockState(cleanEmailLower, failedCount, 0);
            setErrorMsg(
              data?.detail ||
                (isEn ? 'Invalid email or password.' : '이메일 또는 비밀번호가 올바르지 않습니다.')
            );
            return;
          }

          if (res.status === 400 || res.status === 403) {
            handledByProxy = true;
            setErrorMsg(
              data?.detail ||
                (isEn ? 'Unable to sign in with these details.' : '입력 정보를 확인해 주세요.')
            );
            return;
          }
        } catch (proxyErr) {
          if (handledByProxy) throw proxyErr;
        }

        // Resilient fallback ONLY when backend auth proxy is unreachable / >= 500
        const { data, error } = await supabase.auth.signInWithPassword({
          email: cleanEmail,
          password,
        });
        if (error) {
          const msgLower = String(error.message || '').toLowerCase();
          if (msgLower.includes('invalid login credentials') || msgLower.includes('invalid_credentials')) {
            const prev = getLocalLockState(cleanEmailLower);
            const nextCount = Number(prev.count || 0) + 1;
            if (nextCount >= MAX_LOGIN_ATTEMPTS) {
              const until = Date.now() + LOCKOUT_MS;
              setLocalLockState(cleanEmailLower, nextCount, until);
              setNowMs(Date.now());
              setErrorMsg(
                isEn
                  ? 'Login locked for 10 minutes after 5 consecutive failed attempts.'
                  : '로그인 5회 연속 실패로 10분간 로그인이 제한됩니다.'
              );
              return;
            }
            setLocalLockState(cleanEmailLower, nextCount, 0);
            const rem = MAX_LOGIN_ATTEMPTS - nextCount;
            setErrorMsg(
              isEn
                ? `Invalid email or password. (${rem}/${MAX_LOGIN_ATTEMPTS} attempts remaining)`
                : `이메일 또는 비밀번호가 올바르지 않습니다. (남은 시도: ${rem}/${MAX_LOGIN_ATTEMPTS}회)`
            );
            return;
          }
          throw error;
        }

        if (data?.user) {
          setLocalLockState(cleanEmailLower, 0, 0);
          if (onAuthSuccess) onAuthSuccess(data.user);
          onClose();
        }
      }
    } catch (err) {
      setErrorMsg(err.message || (isEn ? 'Authentication failed.' : '인증 처리 중 오류가 발생했습니다.'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-modal-backdrop" onClick={onClose}>
      <div className="auth-modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="auth-modal-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <div className="kkiri-holo-avatar sm">
              <img src="/icon-192.png" alt="KKIRI" />
            </div>
            <div>
              <div className="auth-modal-title">KKIRI AI Sound Producer 멤버십</div>
              <div className="auth-modal-subtitle">분석 기록 영구 보관 & 월간 출석 체크</div>
            </div>
          </div>
          <button type="button" className="auth-close-btn" onClick={onClose}>
            ✕
          </button>
        </div>

        {/* Google 직접 인증 버튼 (jinythhqgbrklnbabklx.supabase.co 노출 방지) */}
        <div
          ref={googleBtnRef}
          style={{
            display: gsiReady ? 'flex' : 'none',
            justifyContent: 'center',
            marginBottom: '8px',
          }}
        />

        {/* 기본 Google 로그인 버튼 (폴백용) */}
        <button
          type="button"
          className="google-oauth-btn"
          onClick={handleGoogleLogin}
          disabled={loading}
          style={gsiReady ? { fontSize: '12px', padding: '8px 12px', opacity: 0.85 } : undefined}
        >
          <span style={{ fontSize: '15px' }}>🌐</span>
          <span>
            {gsiReady
              ? '팝업이 차단된 경우: 브라우저 리다이렉트로 Google 로그인'
              : 'Google 계정으로 1초 만에 계속하기'}
          </span>
        </button>

        <div className="auth-divider">
          <span>또는 일반 이메일로 계속하기</span>
        </div>

        {/* 로그인 / 회원가입 탭 전환 */}
        <div className="auth-mode-tabs">
          <button
            type="button"
            className={`auth-mode-tab ${mode === 'login' ? 'active' : ''}`}
            onClick={() => {
              setMode('login');
              setErrorMsg('');
              setNoticeMsg('');
            }}
          >
            이메일 로그인
          </button>
          <button
            type="button"
            className={`auth-mode-tab ${mode === 'signup' ? 'active' : ''}`}
            onClick={() => {
              setMode('signup');
              setErrorMsg('');
              setNoticeMsg('');
            }}
          >
            3초 이메일 가입
          </button>
        </div>

        <form onSubmit={handleEmailAuth} className="auth-form">
          {mode === 'signup' && (
            <div>
              <label className="auth-input-label">프로듀서 활동명 (선택)</label>
              <input
                type="text"
                className="auth-input"
                placeholder="예: KKIRI Producer"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
              />
            </div>
          )}

          <div>
            <label className="auth-input-label">이메일 주소</label>
            <input
              type="email"
              className="auth-input"
              placeholder="producer@example.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </div>

          <div>
            <label className="auth-input-label">비밀번호 (6자 이상)</label>
            <input
              type="password"
              className="auth-input"
              placeholder="••••••••"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>

          {noticeMsg && (
            <div
              style={{
                padding: '10px 12px',
                borderRadius: '10px',
                background: 'rgba(30, 215, 96, 0.12)',
                border: '1px solid rgba(30, 215, 96, 0.42)',
                color: '#86efac',
                fontSize: '12px',
                fontWeight: 700,
                lineHeight: 1.45,
              }}
            >
              ✅ {noticeMsg}
            </div>
          )}
          {errorMsg && <div className="auth-error-box">⚠️ {errorMsg}</div>}

          <button
            type="submit"
            className="auth-submit-btn"
            disabled={loading || isLoginLocked}
            style={isLoginLocked ? { opacity: 0.55, cursor: 'not-allowed' } : undefined}
          >
            {loading
              ? '⏳ 처리 중...'
              : isLoginLocked
                ? isEn
                  ? `🔒 Locked (${formatCountdownText(activeLockRemainingSec, true)})`
                  : `🔒 로그인 제한 (${formatCountdownText(activeLockRemainingSec, false)} 후 가능)`
                : mode === 'signup'
                  ? '✨ 가입하고 바로 시작하기'
                  : '🔑 스튜디오 로그인'}
          </button>

          <p style={{ fontSize: '11px', color: '#a1a1aa', textAlign: 'center', lineHeight: 1.5, margin: '6px 0 0' }}>
            계속 진행하면{' '}
            <a href="/terms.html" target="_blank" rel="noreferrer" style={{ color: '#1ed760', textDecoration: 'underline' }}>
              이용약관·환불규정
            </a>
            {' '}및{' '}
            <a href="/privacy.html" target="_blank" rel="noreferrer" style={{ color: '#1ed760', textDecoration: 'underline' }}>
              개인정보처리방침
            </a>
            에 동의하는 것으로 간주됩니다.
          </p>
        </form>
      </div>
    </div>
  );
}
