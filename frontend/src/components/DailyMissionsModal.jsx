import React, { useState } from 'react';
import { getFreshAccessToken } from '../supabaseClient';

const KKIRI_PLUG_URL = 'https://www.kkiriplug.com/';

export default function DailyMissionsModal({
  isOpen,
  onClose,
  user = null,
  economy = null,
  loading = false,
  lang = 'ko',
  apiBaseUrl,
  contextHint = null,
  onOpenAuth = null,
  onApplyEconomy = null,
  onNavigateTab = null,
  onRefreshEconomy = null,
}) {
  const isEn = lang === 'en';
  const [claimingKey, setClaimingKey] = useState('');
  const [statusMsg, setStatusMsg] = useState(null);

  if (!isOpen) return null;

  const shells = Number(economy?.mission_shells ?? 0);
  const maxShells = Number(economy?.max_shells ?? 20);
  const isAdmin = Boolean(economy?.is_admin);
  const pct = Math.min(100, Math.round((shells / Math.max(1, maxShells)) * 100));
  const pass = economy?.daily_pass || {};
  const streak = economy?.streak || {};

  const allMissions = Array.isArray(economy?.missions) ? economy.missions : [];
  const appMissions = allMissions.filter((m) => m.app_supported !== false);
  const webMissions = allMissions.filter((m) => m.app_supported === false);
  const webDoneCount = webMissions.filter((m) => m.completed).length;

  const missionLabels = {
    attendance: {
      title: isEn ? 'Daily Check-In' : '오늘 출석 체크',
      desc: isEn
        ? 'Check in daily for +1 🐚 (3-day +2 · 7-day +4 streak bonus)'
        : '매일 1회 출석하고 3일(+2)·7일(+4) 연속 보너스 받기',
      cta: isEn ? 'Check In' : '출석 체크',
    },
    single_analysis: {
      title: isEn ? 'Analyze 1 Track' : '1곡 기본 분석 1회',
      desc: isEn
        ? 'Complete a single-track analysis for +1 🐚 & +1 free AI Mastering pass'
        : '스튜디오에서 곡 분석을 완료하면 AI 마스터링 +1회 추가',
      cta: isEn ? 'Go to Track Tab' : '1곡 분석 이동 →',
    },
    rhyme_checker: {
      title: isEn ? 'Run Rhyme Checker' : '라임 체커 1회 실행',
      desc: isEn
        ? 'Run lyrics rhyme flow mapping (unlimited)'
        : '가사 라임 분석(무제한)을 1회 이상 실행',
      cta: isEn ? 'Open Rhyme Tab' : '라임 체커 열기 →',
    },
  };

  const handleAttendance = async () => {
    if (!user) {
      onClose?.();
      onOpenAuth?.();
      return;
    }
    setClaimingKey('attendance');
    setStatusMsg(null);
    try {
      const token = await getFreshAccessToken();
      if (!token) {
        onClose?.();
        onOpenAuth?.();
        return;
      }
      const res = await fetch(`${apiBaseUrl}/api/hub/missions/attendance/complete`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data?.detail || (isEn ? 'Failed to complete check-in.' : '출석 체크 처리에 실패했습니다.'));
      }
      if (data.economy) {
        onApplyEconomy?.(data.economy);
      } else {
        await onRefreshEconomy?.();
      }
      if (data.already_completed) {
        setStatusMsg({
          type: 'info',
          text: isEn ? 'Already checked in today!' : '오늘 출석 체크를 이미 완료했습니다.',
        });
      } else {
        const added = Number(data.awarded_shells || 0);
        const sb = Number(data.streak_bonus_shells || 0);
        setStatusMsg({
          type: 'ok',
          text:
            sb > 0
              ? isEn
                ? `Streak bonus! +${added} 🐚 credited!`
                : `연속 출석 보너스 달성! 미션 조개 +${added}개가 지급되었어요.`
              : isEn
                ? `Checked in! +${added} 🐚 credited!`
                : `출석 완료! 미션 조개 +${added}개가 지급되었습니다.`,
        });
      }
    } catch (err) {
      setStatusMsg({
        type: 'err',
        text: err?.message || (isEn ? 'Connection error' : '네트워크 오류가 발생했습니다.'),
      });
    } finally {
      setClaimingKey('');
    }
  };

  const handleNavigateMission = (key) => {
    onClose?.();
    if (key === 'single_analysis') onNavigateTab?.('single');
    else if (key === 'rhyme_checker') onNavigateTab?.('rhyme');
  };

  const openUnifiedWeb = () => {
    window.open(KKIRI_PLUG_URL, '_blank', 'noopener,noreferrer');
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      onClick={onClose}
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 9998,
        background: 'rgba(0, 0, 0, 0.78)',
        backdropFilter: 'blur(8px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '14px',
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          width: '100%',
          maxWidth: '520px',
          maxHeight: '90vh',
          overflowY: 'auto',
          borderRadius: '20px',
          background: 'linear-gradient(165deg, #161820 0%, #0b0d12 100%)',
          border: '1px solid rgba(30, 215, 96, 0.32)',
          boxShadow: '0 24px 60px rgba(0, 0, 0, 0.75)',
          padding: '20px 18px',
          color: '#f4f4f5',
          display: 'flex',
          flexDirection: 'column',
          gap: '13px',
        }}
      >
        {/* Header */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '10px', borderBottom: '1px solid rgba(255,255,255,0.08)', paddingBottom: '12px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <img
              src="/icon-192.png"
              alt="KKIRI"
              style={{
                width: '40px',
                height: '40px',
                borderRadius: '50%',
                objectFit: 'cover',
                border: '1.5px solid rgba(30, 215, 96, 0.6)',
              }}
            />
            <div>
              <div style={{ fontSize: '16px', fontWeight: 900, color: '#ffffff', display: 'flex', alignItems: 'center', gap: '7px', flexWrap: 'wrap' }}>
                <span>{isEn ? '🎁 Daily Pass & Missions' : '오늘의 미션 · 일일 패스'}</span>
                <span style={{ fontSize: '10.5px', fontWeight: 800, color: '#86efac', background: 'rgba(30,215,96,0.12)', border: '1px solid rgba(30,215,96,0.35)', padding: '2px 7px', borderRadius: '999px' }}>
                  kkiriplug.com 연동
                </span>
              </div>
              <div style={{ fontSize: '11.5px', color: '#a1a1aa', marginTop: '2px' }}>
                {isEn
                  ? `Daily free passes reset at midnight KST · Earn up to ${maxShells} Shells`
                  : `매일 리셋되는 무료 패스 + 미션 완료 시 조개(최대 ${maxShells}개) 지급`}
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label={isEn ? 'Close' : '닫기'}
            style={{
              width: '30px',
              height: '30px',
              borderRadius: '999px',
              border: '1px solid rgba(255,255,255,0.14)',
              background: 'rgba(255,255,255,0.06)',
              color: '#d4d4d8',
              fontSize: '13px',
              fontWeight: 800,
              cursor: 'pointer',
              flexShrink: 0,
            }}
          >
            ✕
          </button>
        </div>

        {contextHint?.featureName && (
          <div
            style={{
              padding: '9px 12px',
              borderRadius: '10px',
              background: 'rgba(251, 191, 36, 0.1)',
              border: '1px solid rgba(251, 191, 36, 0.35)',
              color: '#fde68a',
              fontSize: '12px',
              fontWeight: 700,
              lineHeight: 1.45,
            }}
          >
            {isEn
              ? `${contextHint.featureName} needs ${contextHint.requiredShells} 🐚 Shells (Current: ${shells}). Complete missions below or on kkiriplug.com!`
              : `${contextHint.featureName}에는 🐚 조개 ${contextHint.requiredShells}개가 필요해요 (현재 ${shells}개). 아래 미션이나 통합웹에서 무료로 모을 수 있습니다.`}
          </div>
        )}

        {statusMsg && (
          <div
            style={{
              padding: '9px 12px',
              borderRadius: '10px',
              fontSize: '12px',
              fontWeight: 700,
              background:
                statusMsg.type === 'err'
                  ? 'rgba(239, 68, 68, 0.14)'
                  : statusMsg.type === 'ok'
                    ? 'rgba(30, 215, 96, 0.14)'
                    : 'rgba(56, 189, 248, 0.14)',
              border: `1px solid ${
                statusMsg.type === 'err'
                  ? 'rgba(239, 68, 68, 0.45)'
                  : statusMsg.type === 'ok'
                    ? 'rgba(30, 215, 96, 0.45)'
                    : 'rgba(56, 189, 248, 0.45)'
              }`,
              color: statusMsg.type === 'err' ? '#fecaca' : statusMsg.type === 'ok' ? '#bbf7d0' : '#bae6fd',
            }}
          >
            {statusMsg.text}
          </div>
        )}

        {!user ? (
          <div
            style={{
              padding: '18px 16px',
              borderRadius: '14px',
              background: 'rgba(255,255,255,0.04)',
              border: '1px solid rgba(255,255,255,0.1)',
              textAlign: 'center',
            }}
          >
            <div style={{ fontSize: '13.5px', fontWeight: 800, color: '#ffffff' }}>
              {isEn
                ? 'Sign in to claim daily free passes & mission Shells'
                : '로그인하면 매일 무료 이용권과 오늘의 미션 조개를 받을 수 있습니다'}
            </div>
            <div style={{ fontSize: '12px', color: '#a1a1aa', marginTop: '6px', lineHeight: 1.5 }}>
              {isEn
                ? 'Daily free tier: 10 Track Analyses · 1 AI Mastering · 1 Deep Coach · Unlimited Rhyme Checker'
                : '기본 혜택: 1곡 분석 일 10회 · AI 마스터링 일 1회 · Deep Coach 일 1회 · 라임 무제한'}
            </div>
            <button
              type="button"
              onClick={() => {
                onClose?.();
                onOpenAuth?.();
              }}
              style={{
                marginTop: '12px',
                padding: '10px 18px',
                borderRadius: '10px',
                border: 'none',
                background: '#1ed760',
                color: '#04130a',
                fontSize: '13px',
                fontWeight: 900,
                cursor: 'pointer',
              }}
            >
              {isEn ? 'Sign In & Start Missions' : '로그인하고 미션 시작'}
            </button>
          </div>
        ) : (
          <>
            {isAdmin && (
              <div
                style={{
                  padding: '9px 12px',
                  borderRadius: '11px',
                  background: 'rgba(30, 215, 96, 0.09)',
                  border: '1px solid rgba(30, 215, 96, 0.35)',
                  fontSize: '12px',
                  color: '#e4e4e7',
                  lineHeight: 1.45,
                }}
              >
                <strong style={{ color: '#4ade80' }}>ADMIN 관리자 계정</strong>으로 로그인되어 일일 패스·미션 조개 차감 없이 스튜디오 전체 기능을 무제한으로 사용할 수 있습니다.
              </div>
            )}

            {/* Wallet + Daily Pass 4-Grid */}
            <div
              style={{
                padding: '14px',
                borderRadius: '14px',
                background: 'rgba(255,255,255,0.03)',
                border: '1px solid rgba(255,255,255,0.09)',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' }}>
                  <span style={{ fontSize: '13px', fontWeight: 800, color: '#ffffff' }}>
                    {isEn ? '🐚 Mission Shells' : '🐚 보유 미션 조개'}
                  </span>
                  <span
                    style={{
                      padding: '3px 9px',
                      borderRadius: '7px',
                      background: 'rgba(30, 215, 96, 0.14)',
                      border: '1px solid rgba(30, 215, 96, 0.38)',
                      color: '#1ed760',
                      fontSize: '12.5px',
                      fontWeight: 900,
                    }}
                  >
                    {shells} / {maxShells}
                  </span>
                  {isAdmin && (
                    <span
                      style={{
                        padding: '2px 7px',
                        borderRadius: '6px',
                        background: 'rgba(30, 215, 96, 0.15)',
                        border: '1px solid rgba(30, 215, 96, 0.45)',
                        color: '#4ade80',
                        fontSize: '10.5px',
                        fontWeight: 900,
                      }}
                    >
                      ADMIN 무제한
                    </span>
                  )}
                </div>
                <div style={{ fontSize: '11px', color: '#a1a1aa' }}>
                  {shells > 0 && economy?.next_expiry_date
                    ? isEn
                      ? `Next expiry: ${economy.next_expiry_date} (${economy.next_expiry_amount ?? 0} · D-${economy.days_until_expiry ?? 30})`
                      : `다음 소멸 예정: ${economy.next_expiry_date} (${economy.next_expiry_amount ?? 0}개 · D-${economy.days_until_expiry ?? 30})`
                    : isEn
                      ? 'Valid 30 days from earn date (FIFO)'
                      : '획득일 기준 30일 경과 시 순차 소멸'}
                </div>
              </div>

              <div style={{ marginTop: '10px', height: '7px', borderRadius: '999px', background: '#27272a', overflow: 'hidden' }}>
                <div
                  style={{
                    width: `${pct}%`,
                    height: '100%',
                    borderRadius: '999px',
                    background: '#1ed760',
                    transition: 'width 0.3s ease',
                  }}
                />
              </div>

              <div style={{ marginTop: '12px', display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: '8px' }}>
                <div style={{ padding: '9px 10px', borderRadius: '10px', background: '#111319', border: '1px solid rgba(255,255,255,0.06)' }}>
                  <div style={{ fontSize: '10.5px', color: '#71717a' }}>{isEn ? 'Track Analysis' : '1곡 기본 분석'}</div>
                  <div style={{ fontSize: '13px', fontWeight: 800, color: '#ffffff', marginTop: '2px' }}>
                    {pass.single_remaining ?? 10} / {pass.single_limit ?? 10}{isEn ? ' left' : '회'}
                  </div>
                </div>
                <div style={{ padding: '9px 10px', borderRadius: '10px', background: '#111319', border: '1px solid rgba(255,255,255,0.06)' }}>
                  <div style={{ fontSize: '10.5px', color: '#71717a' }}>{isEn ? 'Free AI Mastering' : 'AI 마스터링 무료'}</div>
                  <div style={{ fontSize: '13px', fontWeight: 800, color: '#ffffff', marginTop: '2px' }}>
                    {pass.master_free_remaining ?? 1} / {pass.master_free_total ?? 1}{isEn ? ' left' : '회'}
                  </div>
                </div>
                <div style={{ padding: '9px 10px', borderRadius: '10px', background: '#111319', border: '1px solid rgba(255,255,255,0.06)' }}>
                  <div style={{ fontSize: '10.5px', color: '#71717a' }}>Deep Coach</div>
                  <div style={{ fontSize: '13px', fontWeight: 800, color: '#ffffff', marginTop: '2px' }}>
                    {(pass.deep_coach_free_remaining ?? 1) > 0
                      ? isEn ? 'Free 1 left' : '무료 1회'
                      : isEn
                        ? `${pass.deep_coach_daily_remaining ?? 0}/3 daily`
                        : `일 ${pass.deep_coach_daily_remaining ?? 0}/3회`}
                  </div>
                </div>
                <div style={{ padding: '9px 10px', borderRadius: '10px', background: '#111319', border: '1px solid rgba(255,255,255,0.06)' }}>
                  <div style={{ fontSize: '10.5px', color: '#71717a' }}>{isEn ? 'Album Cover (5🐚)' : '앨범 커버 (5조개)'}</div>
                  <div style={{ fontSize: '13px', fontWeight: 800, color: '#ffffff', marginTop: '2px' }}>
                    {isEn
                      ? `${pass.cover_daily_remaining ?? 1} / 1 daily`
                      : `일 ${pass.cover_daily_remaining ?? 1} / 1회`}
                  </div>
                </div>
              </div>
            </div>

            {/* Attendance Streak Card */}
            <div
              style={{
                padding: '12px 14px',
                borderRadius: '14px',
                background: 'rgba(255,255,255,0.03)',
                border: '1px solid rgba(255,255,255,0.09)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: '10px',
                flexWrap: 'wrap',
              }}
            >
              <div>
                <div style={{ fontSize: '13px', fontWeight: 800, color: '#ffffff', display: 'flex', alignItems: 'center', gap: '7px', flexWrap: 'wrap' }}>
                  <span>🔥 {isEn ? `Streak Day ${streak.current ?? 0}` : `연속 출석 ${streak.current ?? 0}일차`}</span>
                  <span style={{ fontSize: '10.5px', color: '#d4d4d8', background: 'rgba(255,255,255,0.07)', padding: '2px 7px', borderRadius: '6px', fontWeight: 600 }}>
                    {isEn
                      ? `3d +${streak.day3_bonus ?? 2} · 7d +${streak.day7_bonus ?? 4}`
                      : `3일 +${streak.day3_bonus ?? 2}조개 · 7일 +${streak.day7_bonus ?? 4}조개`}
                  </span>
                </div>
                <div style={{ fontSize: '11px', color: '#a1a1aa', marginTop: '3px' }}>
                  {isEn
                    ? `Daily passes reset at midnight KST · Up to ${maxShells} Shells`
                    : `매일 자정(KST) 기준 일일 패스 리셋 · 미션 조개 최대 ${maxShells}개 누적`}
                </div>
              </div>

              <button
                type="button"
                disabled={Boolean(streak.attended_today) || claimingKey === 'attendance' || loading}
                onClick={handleAttendance}
                style={{
                  padding: '8px 13px',
                  borderRadius: '9px',
                  border: streak.attended_today ? '1px solid rgba(255,255,255,0.1)' : 'none',
                  background: streak.attended_today ? '#18181b' : '#1ed760',
                  color: streak.attended_today ? '#71717a' : '#04130a',
                  fontSize: '12px',
                  fontWeight: 900,
                  cursor: streak.attended_today ? 'default' : 'pointer',
                  flexShrink: 0,
                }}
              >
                {streak.attended_today
                  ? isEn ? 'Checked In' : '출석 완료'
                  : claimingKey === 'attendance'
                    ? isEn ? 'Claiming...' : '처리 중...'
                    : isEn ? 'Check In (+1)' : '오늘 출석 체크 (+1)'}
              </button>
            </div>

            {/* App-supported 3 Missions Checklist */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: '12px', fontWeight: 800, color: '#e4e4e7' }}>
                <span>✨ {isEn ? "Today's Studio Missions" : '오늘의 미션 체크리스트'}</span>
                <span style={{ fontSize: '11px', fontWeight: 500, color: '#71717a' }}>
                  {isEn ? 'Credited automatically upon completion' : '완료 시 불이 꺼지며 즉시 지급됩니다'}
                </span>
              </div>

              <div style={{ borderRadius: '14px', border: '1px solid rgba(255,255,255,0.09)', overflow: 'hidden', background: '#13151b' }}>
                {(appMissions.length > 0
                  ? appMissions
                  : [
                      { key: 'attendance', reward_shells: 1, reward_master_bonus: 0, completed: Boolean(streak.attended_today) },
                      { key: 'single_analysis', reward_shells: 1, reward_master_bonus: 1, completed: false },
                      { key: 'rhyme_checker', reward_shells: 1, reward_master_bonus: 0, completed: false },
                    ]
                ).map((m, idx) => {
                  const done = Boolean(m.completed);
                  const lbl = missionLabels[m.key] || {
                    title: m.title || m.key,
                    desc: m.description || '',
                    cta: m.cta_label || '이동',
                  };
                  return (
                    <div
                      key={m.key}
                      style={{
                        padding: '12px 14px',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: '10px',
                        borderTop: idx > 0 ? '1px solid rgba(255,255,255,0.06)' : 'none',
                        opacity: done ? 0.56 : 1,
                        background: done ? '#101216' : 'transparent',
                      }}
                    >
                      <div style={{ minWidth: 0 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '7px', flexWrap: 'wrap' }}>
                          <span
                            style={{
                              width: '7px',
                              height: '7px',
                              borderRadius: '50%',
                              background: done ? '#52525b' : '#1ed760',
                              flexShrink: 0,
                            }}
                          />
                          <span style={{ fontSize: '13px', fontWeight: 800, color: '#ffffff', textDecoration: done ? 'line-through' : 'none' }}>
                            {lbl.title}
                          </span>
                          <span
                            style={{
                              fontSize: '10.5px',
                              fontWeight: 800,
                              color: '#4ade80',
                              background: 'rgba(30, 215, 96, 0.12)',
                              border: '1px solid rgba(30, 215, 96, 0.3)',
                              padding: '1px 7px',
                              borderRadius: '6px',
                            }}
                          >
                            {m.reward_master_bonus > 0
                              ? isEn
                                ? `+${m.reward_shells}🐚 · Mastering +${m.reward_master_bonus}`
                                : `조개 +${m.reward_shells} · 마스터링 +${m.reward_master_bonus}회`
                              : isEn
                                ? `+${m.reward_shells}🐚`
                                : `조개 +${m.reward_shells}`}
                          </span>
                        </div>
                        <div style={{ fontSize: '11.5px', color: '#a1a1aa', marginTop: '3px', paddingLeft: '14px' }}>
                          {lbl.desc}
                        </div>
                      </div>

                      {done ? (
                        <span
                          style={{
                            padding: '6px 10px',
                            borderRadius: '8px',
                            background: 'rgba(30, 215, 96, 0.1)',
                            border: '1px solid rgba(30, 215, 96, 0.28)',
                            color: '#86efac',
                            fontSize: '11.5px',
                            fontWeight: 800,
                            whiteSpace: 'nowrap',
                            flexShrink: 0,
                          }}
                        >
                          ✓ {isEn ? 'Claimed' : '완료·지급됨'}
                        </span>
                      ) : m.key === 'attendance' ? (
                        <button
                          type="button"
                          disabled={claimingKey === 'attendance'}
                          onClick={handleAttendance}
                          style={{
                            padding: '7px 12px',
                            borderRadius: '8px',
                            border: 'none',
                            background: '#1ed760',
                            color: '#04130a',
                            fontSize: '12px',
                            fontWeight: 900,
                            cursor: 'pointer',
                            whiteSpace: 'nowrap',
                            flexShrink: 0,
                          }}
                        >
                          {lbl.cta}
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() => handleNavigateMission(m.key)}
                          style={{
                            padding: '7px 11px',
                            borderRadius: '8px',
                            border: '1px solid rgba(255,255,255,0.14)',
                            background: 'rgba(255,255,255,0.05)',
                            color: '#f4f4f5',
                            fontSize: '11.5px',
                            fontWeight: 800,
                            cursor: 'pointer',
                            whiteSpace: 'nowrap',
                            flexShrink: 0,
                          }}
                        >
                          {lbl.cta}
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          </>
        )}

        {/* Official Unified Web Portal Bridge (kkiriplug.com) */}
        <div
          style={{
            padding: '13px 14px',
            borderRadius: '14px',
            background: 'linear-gradient(135deg, rgba(56, 189, 248, 0.1) 0%, rgba(139, 92, 246, 0.1) 100%)',
            border: '1px solid rgba(56, 189, 248, 0.34)',
            display: 'flex',
            flexDirection: 'column',
            gap: '8px',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px', flexWrap: 'wrap' }}>
            <div style={{ fontSize: '12.5px', fontWeight: 900, color: '#e0f2fe' }}>
              🌐 {isEn ? 'KKIRI Unified Web Hub (kkiriplug.com)' : 'KKIRI 공식 통합웹 (kkiriplug.com)'}
            </div>
            {user && webMissions.length > 0 && (
              <span style={{ fontSize: '10.5px', fontWeight: 800, color: '#bae6fd', background: 'rgba(56,189,248,0.14)', border: '1px solid rgba(56,189,248,0.35)', padding: '2px 8px', borderRadius: '999px' }}>
                {isEn
                  ? `Extra Web Missions ${webDoneCount}/${webMissions.length}`
                  : `통합웹 미션 ${webDoneCount}/${webMissions.length} 완료`}
              </span>
            )}
          </div>
          <div style={{ fontSize: '11.5px', color: '#d4d4d8', lineHeight: 1.5 }}>
            {isEn
              ? 'Official all-in-one KKIRI web workspace synced directly with this account. Short on Shells? Earn up to +3 more daily Shells on kkiriplug.com via Community Feedback, Release Checklist, and 3-Min Audio Quiz!'
              : '지금 계정과 조개·일일 패스가 실시간 연동되는 KKIRI 공식 통합 웹서비스입니다. 조개가 더 필요할 땐 통합웹에서 커뮤니티 · 발매 검수 · 3분 퀴즈 미션을 깨고 조개(+3개)를 추가로 모을 수 있어요!'}
          </div>
          <button
            type="button"
            onClick={openUnifiedWeb}
            style={{
              padding: '10px 12px',
              borderRadius: '10px',
              border: '1px solid rgba(56, 189, 248, 0.48)',
              background: 'rgba(14, 24, 38, 0.85)',
              color: '#7dd3fc',
              fontSize: '12.5px',
              fontWeight: 900,
              cursor: 'pointer',
              textAlign: 'center',
            }}
          >
            {isEn
              ? 'Earn More Shells on kkiriplug.com →'
              : '통합웹(kkiriplug.com)에서 미션 조개 더 모으기 →'}
          </button>
        </div>
      </div>
    </div>
  );
}
