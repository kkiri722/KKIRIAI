import React, { useState, useEffect, useMemo } from 'react';
import { CHANGELOG_CONFIG, CHANGELOG_CONFIG_EN } from '../changelogConfig';

const STORAGE_KEY = 'kkiri_changelog_dismissed';

// 설정 객체의 텍스트가 조금이라도 바뀌면 새로운 해시 생성 -> 새 글씨일 때 팝업 자동 재노출
function computeConfigHash(cfg) {
  const str = JSON.stringify({
    badge: cfg.badge,
    title: cfg.title,
    subtitle: cfg.subtitle,
    items: cfg.items,
    info: cfg.info,
  });
  let h = 5381;
  for (let i = 0; i < str.length; i++) {
    h = ((h << 5) + h) ^ str.charCodeAt(i);
  }
  return (h >>> 0).toString(36);
}

function getTodayStr() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

export default function WhatsNewModal({ forceOpen = false, onCloseForce, suspendAutoOpen = false, lang = 'ko' }) {
  const isEn = lang === 'en';
  const cfg = isEn ? CHANGELOG_CONFIG_EN : CHANGELOG_CONFIG;
  const configHash = useMemo(() => computeConfigHash(CHANGELOG_CONFIG), []);
  const [open, setOpen] = useState(false);
  const [expandedIdx, setExpandedIdx] = useState(null);

  useEffect(() => {
    if (!CHANGELOG_CONFIG.enabled || suspendAutoOpen) return;
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null');
      // 동일 버전의 업데이트 노트를 이미 1회 확인했으면 자동 팝업 생략
      if (saved && saved.hash === configHash) {
        return;
      }
      const timer = setTimeout(() => setOpen(true), 350);
      return () => clearTimeout(timer);
    } catch {
      setOpen(true);
    }
  }, [configHash, suspendAutoOpen]);

  const isVisible = forceOpen || open;
  if (!isVisible) return null;

  const handleClose = () => {
    try {
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({ date: getTodayStr(), hash: configHash })
      );
    } catch { /* ignore */ }
    setOpen(false);
    if (onCloseForce) onCloseForce();
  };

  const handleDismissToday = () => {
    try {
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify({ date: getTodayStr(), hash: configHash })
      );
    } catch { /* ignore */ }
    handleClose();
  };

  return (
    <div
      onClick={handleClose}
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 1200,
        background: 'rgba(0, 0, 0, 0.72)',
        backdropFilter: 'blur(6px)',
        WebkitBackdropFilter: 'blur(6px)',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '16px',
      }}
    >
      <div
        onClick={(e) => e.stopPropagation()}
        style={{
          width: '100%',
          maxWidth: '500px',
          maxHeight: '88vh',
          overflowY: 'auto',
          borderRadius: '18px',
          background: 'linear-gradient(165deg, #13131a 0%, #0b0b10 100%)',
          border: '1px solid rgba(30, 215, 96, 0.38)',
          boxShadow: '0 24px 60px rgba(0, 0, 0, 0.75), 0 0 30px rgba(30, 215, 96, 0.12)',
          padding: '22px',
          color: '#f4f4f5',
        }}
      >
        {/* 상단 배지 & 닫기 */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '12px' }}>
          <span
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '6px',
              fontSize: '10.5px',
              fontWeight: 900,
              padding: '4px 10px',
              borderRadius: '999px',
              background: 'rgba(30, 215, 96, 0.14)',
              color: '#1ed760',
              border: '1px solid rgba(30, 215, 96, 0.4)',
              letterSpacing: '0.4px',
            }}
          >
            <span
              style={{
                width: '6px',
                height: '6px',
                borderRadius: '50%',
                background: '#1ed760',
                boxShadow: '0 0 8px #1ed760',
                display: 'inline-block',
              }}
            />
            {cfg.badge}
          </span>
          <button
            type="button"
            onClick={handleClose}
            aria-label={isEn ? 'Close' : '닫기'}
            style={{
              background: 'rgba(255,255,255,0.06)',
              border: '1px solid rgba(255,255,255,0.1)',
              color: '#a1a1aa',
              width: '28px',
              height: '28px',
              borderRadius: '50%',
              cursor: 'pointer',
              fontSize: '13px',
              fontWeight: 800,
            }}
          >
            ✕
          </button>
        </div>

        <h3 style={{ margin: cfg.subtitle ? '0 0 6px' : '0 0 16px', fontSize: '18px', fontWeight: 900, color: '#ffffff', lineHeight: 1.35 }}>
          {cfg.title}
        </h3>
        {cfg.subtitle && (
          <p style={{ margin: '0 0 16px', fontSize: '12.5px', color: '#a1a1aa', lineHeight: 1.55 }}>
            {cfg.subtitle}
          </p>
        )}

        {/* 업데이트 항목 카드 리스트 */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', marginBottom: '18px' }}>
          {cfg.items.map((item, idx) => {
            const col = item.color || '#1ed760';
            const hasDetails = Array.isArray(item.details) && item.details.length > 0;
            const isExpanded = expandedIdx === idx;
            const toggleCard = () => {
              if (!hasDetails) return;
              setExpandedIdx(isExpanded ? null : idx);
            };
            return (
              <div
                key={idx}
                role={hasDetails ? 'button' : undefined}
                tabIndex={hasDetails ? 0 : undefined}
                aria-expanded={hasDetails ? isExpanded : undefined}
                onClick={toggleCard}
                onKeyDown={(e) => {
                  if (hasDetails && (e.key === 'Enter' || e.key === ' ')) {
                    e.preventDefault();
                    toggleCard();
                  }
                }}
                style={{
                  padding: '14px 15px',
                  borderRadius: '13px',
                  background: isExpanded
                    ? 'linear-gradient(145deg, rgba(255, 255, 255, 0.065) 0%, rgba(255, 255, 255, 0.03) 100%)'
                    : 'linear-gradient(145deg, rgba(255, 255, 255, 0.045) 0%, rgba(255, 255, 255, 0.02) 100%)',
                  border: isExpanded ? `1px solid ${col}55` : '1px solid rgba(255, 255, 255, 0.09)',
                  borderLeft: `3px solid ${col}`,
                  cursor: hasDetails ? 'pointer' : 'default',
                  transition: 'border-color 0.16s ease, background 0.16s ease',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px', marginBottom: '6px' }}>
                  <span
                    style={{
                      fontSize: '10.5px',
                      fontWeight: 800,
                      padding: '2px 8px',
                      borderRadius: '999px',
                      background: `${col}1f`,
                      border: `1px solid ${col}44`,
                      color: col,
                      letterSpacing: '0.2px',
                    }}
                  >
                    {item.step ? `${item.step} · ${item.tag}` : item.tag}
                  </span>
                  {hasDetails && (
                    <span
                      style={{
                        fontSize: '11px',
                        fontWeight: 700,
                        color: isExpanded ? col : '#a1a1aa',
                        whiteSpace: 'nowrap',
                      }}
                    >
                      {isEn ? (isExpanded ? 'Hide ▴' : 'Details ▾') : (isExpanded ? '접기 ▴' : '자세히 보기 ▾')}
                    </span>
                  )}
                </div>
                <div style={{ fontSize: '13.5px', fontWeight: 850, color: '#ffffff', letterSpacing: '-0.2px', lineHeight: 1.35, marginBottom: '5px' }}>
                  {item.title}
                </div>
                <div style={{ fontSize: '12px', color: '#c4c4cc', lineHeight: 1.56 }}>
                  {item.desc}
                </div>
                {isExpanded && hasDetails && (
                  <ul
                    style={{
                      margin: '11px 0 0',
                      padding: '10px 0 0 16px',
                      borderTop: '1px solid rgba(255, 255, 255, 0.08)',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '6px',
                      fontSize: '11.8px',
                      color: '#d4d4d8',
                      lineHeight: 1.55,
                    }}
                  >
                    {item.details.map((detail, dIdx) => (
                      <li key={dIdx}>{detail}</li>
                    ))}
                  </ul>
                )}
              </div>
            );
          })}
        </div>

        {/* 스튜디오 기본 정보란 */}
        {cfg.info && (
          <div
            style={{
              padding: '13px 14px',
              borderRadius: '13px',
              background: 'rgba(255, 255, 255, 0.03)',
              border: '1px solid rgba(255, 255, 255, 0.09)',
              marginBottom: '16px',
              display: 'flex',
              flexDirection: 'column',
              gap: '8px',
            }}
          >
            <div style={{ fontSize: '11.5px', fontWeight: 900, color: '#e4e4e7', letterSpacing: '0.2px' }}>
              {cfg.info.heading}
            </div>
            {(cfg.info.rows || []).map((row, rIdx) => (
              <div key={rIdx} style={{ fontSize: '11.5px', lineHeight: 1.5, color: '#a1a1aa' }}>
                <strong style={{ color: '#e4e4e7', fontWeight: 800, marginRight: '6px' }}>{row.label}</strong>
                <span>{row.text}</span>
              </div>
            ))}
            <div
              style={{
                display: 'flex',
                flexWrap: 'wrap',
                alignItems: 'center',
                gap: '10px',
                paddingTop: '6px',
                borderTop: '1px solid rgba(255, 255, 255, 0.07)',
                fontSize: '11px',
                color: '#71717a',
              }}
            >
              <a href="/terms.html" target="_blank" rel="noreferrer" style={{ color: '#a1a1aa', textDecoration: 'none' }}>
                {isEn ? 'Terms & Refund' : '이용약관·환불규정'}
              </a>
              <span>·</span>
              <a href="/privacy.html" target="_blank" rel="noreferrer" style={{ color: '#a1a1aa', textDecoration: 'none' }}>
                {isEn ? 'Privacy Policy' : '개인정보처리방침'}
              </a>
              <span>·</span>
              <a href="mailto:436dus@gmail.com" style={{ color: '#1ed760', textDecoration: 'none', fontWeight: 700 }}>
                436dus@gmail.com
              </a>
            </div>
          </div>
        )}

        {/* 하단 버튼 (오늘 그만보기 + 확인) */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '10px' }}>
          <button
            type="button"
            onClick={handleDismissToday}
            style={{
              background: 'transparent',
              border: '1px solid rgba(255,255,255,0.14)',
              color: '#a1a1aa',
              padding: '9px 13px',
              borderRadius: '10px',
              fontSize: '12px',
              fontWeight: 700,
              cursor: 'pointer',
            }}
          >
            {isEn ? 'Hide Today' : '오늘 하루 그만보기'}
          </button>
          <button
            type="button"
            onClick={handleClose}
            style={{
              flex: 1,
              background: 'linear-gradient(90deg, #1ed760, #16a34a)',
              border: 'none',
              color: '#04130a',
              padding: '10px 16px',
              borderRadius: '10px',
              fontSize: '13px',
              fontWeight: 900,
              cursor: 'pointer',
            }}
          >
            {isEn ? 'Got It · Enter Studio' : '확인하고 스튜디오 시작하기'}
          </button>
        </div>
      </div>
    </div>
  );
}
