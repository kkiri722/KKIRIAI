import React, { useState, useEffect, useRef } from 'react';
import { supabase } from '../supabaseClient';

const GOOGLE_CLIENT_ID =
  import.meta.env.VITE_GOOGLE_CLIENT_ID ||
  '774281555198-ffno5091d2fbvg82ct3fttsi97g9emqa.apps.googleusercontent.com';

export default function AuthModal({ isOpen, onClose, onAuthSuccess }) {
  const [mode, setMode] = useState('login'); // 'login' | 'signup'
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [noticeMsg, setNoticeMsg] = useState('');
  const [gsiReady, setGsiReady] = useState(false);
  const googleBtnRef = useRef(null);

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

    setErrorMsg('');
    setNoticeMsg('');
    setLoading(true);

    try {
      if (mode === 'signup') {
        const { data, error } = await supabase.auth.signUp({
          email: email.trim(),
          password,
          options: {
            data: {
              full_name: displayName.trim() || email.split('@')[0],
            },
          },
        });
        if (error) throw error;

        if (data?.user && data?.session) {
          if (onAuthSuccess) onAuthSuccess(data.user);
          onClose();
        } else if (data?.user) {
          setNoticeMsg('가입 확인 메일을 발송했습니다. 메일함에서 인증을 완료한 뒤 로그인해 주세요.');
        }
      } else {
        const { data, error } = await supabase.auth.signInWithPassword({
          email: email.trim(),
          password,
        });
        if (error) throw error;

        if (data?.user) {
          if (onAuthSuccess) onAuthSuccess(data.user);
          onClose();
        }
      }
    } catch (err) {
      setErrorMsg(err.message || '인증 처리 중 오류가 발생했습니다.');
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

          <button type="submit" className="auth-submit-btn" disabled={loading}>
            {loading
              ? '⏳ 처리 중...'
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
