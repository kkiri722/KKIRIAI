import React, { useState, useEffect, useMemo } from 'react';
import { CHANGELOG_CONFIG } from '../changelogConfig';

const STORAGE_KEY = 'kkiri_changelog_dismissed';

// 설정 객체의 텍스트가 조금이라도 바뀌면 새로운 해시 생성 -> 새 글씨일 때 팝업 자동 재노출
function computeConfigHash(cfg) {
  const str = JSON.stringify({
    badge: cfg.badge,
    title: cfg.title,
    subtitle: cfg.subtitle,
    items: cfg.items,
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

export default function WhatsNewModal({ forceOpen = false, onCloseForce }) {
  const configHash = useMemo(() => computeConfigHash(CHANGELOG_CONFIG), []);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!CHANGELOG_CONFIG.enabled) return;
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
  }, [configHash]);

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
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
          <span
            style={{
              fontSize: '10.5px',
              fontWeight: 900,
              padding: '4px 10px',
              borderRadius: '999px',
              background: 'rgba(30, 215, 96, 0.16)',
              color: '#1ed760',
              border: '1px solid rgba(30, 215, 96, 0.45)',
              letterSpacing: '0.4px',
            }}
          >
            ✨ {CHANGELOG_CONFIG.badge}
          </span>
          <button
            type="button"
            onClick={handleClose}
            aria-label="닫기"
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

        <h3 style={{ margin: '0 0 6px', fontSize: '18px', fontWeight: 900, color: '#ffffff', lineHeight: 1.35 }}>
          {CHANGELOG_CONFIG.title}
        </h3>
        <p style={{ margin: '0 0 16px', fontSize: '12.5px', color: '#a1a1aa', lineHeight: 1.5 }}>
          {CHANGELOG_CONFIG.subtitle}
        </p>

        {/* 업데이트 항목 카드 리스트 */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', marginBottom: '18px' }}>
          {CHANGELOG_CONFIG.items.map((item, idx) => (
            <div
              key={idx}
              style={{
                padding: '12px 13px',
                borderRadius: '12px',
                background: 'rgba(255, 255, 255, 0.035)',
                border: '1px solid rgba(255, 255, 255, 0.08)',
                borderLeft: `3px solid ${item.color || '#1ed760'}`,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '4px', flexWrap: 'wrap' }}>
                <span style={{ fontSize: '14px' }}>{item.icon}</span>
                <span
                  style={{
                    fontSize: '10px',
                    fontWeight: 800,
                    padding: '2px 7px',
                    borderRadius: '999px',
                    background: `${item.color || '#1ed760'}22`,
                    color: item.color || '#1ed760',
                  }}
                >
                  {item.tag}
                </span>
                <span style={{ fontSize: '13px', fontWeight: 850, color: '#ffffff' }}>
                  {item.title}
                </span>
              </div>
              <div style={{ fontSize: '12px', color: '#d4d4d8', lineHeight: 1.52 }}>
                {item.desc}
              </div>
            </div>
          ))}
        </div>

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
            오늘 하루 그만보기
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
            확인하고 스튜디오 시작하기
          </button>
        </div>
      </div>
    </div>
  );
}
