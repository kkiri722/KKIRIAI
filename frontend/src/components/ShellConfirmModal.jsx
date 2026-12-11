import React from 'react';

export default function ShellConfirmModal({
  isOpen,
  onClose,
  onConfirm,
  title,
  message,
  cost = 3,
  currentBalance = 0,
  isAdmin = false,
  confirmLabel,
  cancelLabel,
  lang = 'ko',
  onOpenShop = null,
}) {
  if (!isOpen) return null;
  const isEn = lang === 'en';
  const effectiveCost = isAdmin ? 0 : Number(cost || 0);
  const isFree = effectiveCost <= 0;
  const isShort = !isAdmin && effectiveCost > 0 && Number(currentBalance) < effectiveCost;
  const remaining = Math.max(0, Number(currentBalance) - effectiveCost);

  return (
    <div
      role="dialog"
      aria-modal="true"
      onClick={onClose}
      style={{
        position: 'fixed',
        inset: 0,
        zIndex: 9999,
        background: 'rgba(0, 0, 0, 0.72)',
        backdropFilter: 'blur(6px)',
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
          maxWidth: '390px',
          borderRadius: '18px',
          background: 'linear-gradient(160deg, #161820 0%, #0d0f14 100%)',
          border: '1px solid rgba(30, 215, 96, 0.35)',
          boxShadow: '0 20px 50px rgba(0, 0, 0, 0.65)',
          padding: '22px 20px',
          color: '#f4f4f5',
          display: 'flex',
          flexDirection: 'column',
          gap: '14px',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <img
            src="/icon-192.png"
            alt="KKIRI"
            style={{
              width: '44px',
              height: '44px',
              borderRadius: '50%',
              objectFit: 'cover',
              border: '1.5px solid rgba(30, 215, 96, 0.6)',
              boxShadow: '0 0 14px rgba(30, 215, 96, 0.25)',
              flexShrink: 0,
            }}
          />
          <div style={{ fontSize: '15.5px', fontWeight: 900, color: '#ffffff', lineHeight: 1.35 }}>
            {title}
          </div>
        </div>

        <div
          style={{
            whiteSpace: 'pre-line',
            lineHeight: 1.6,
            fontSize: '13.5px',
            color: '#e4e4e7',
          }}
        >
          {message}
        </div>

        <div
          style={{
            padding: '10px 12px',
            borderRadius: '10px',
            background: 'rgba(255, 255, 255, 0.04)',
            border: '1px solid rgba(255, 255, 255, 0.08)',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            fontSize: '12px',
            color: '#d4d4d8',
            fontWeight: 700,
          }}
        >
          {isAdmin ? (
            <>
              <span>{isEn ? 'ADMIN Unlimited' : 'ADMIN 관리자 계정'}</span>
              <span style={{ color: '#1ed760' }}>{isEn ? '0 Shells deducted' : '패스/조개 차감 없음'}</span>
            </>
          ) : isFree ? (
            <>
              <span>{isEn ? 'Daily Free Pass Applied' : '오늘 무료 일일 패스 적용'}</span>
              <span style={{ color: '#1ed760' }}>{isEn ? '0 Shells deducted' : '조개 차감 없음 (0개)'}</span>
            </>
          ) : isEn ? (
            <>
              <span>Mission Shells 🐚 {currentBalance}</span>
              <span style={{ color: '#1ed760' }}>After 🐚 {remaining}</span>
            </>
          ) : (
            <>
              <span>보유 미션 조개 🐚 {currentBalance}개</span>
              <span style={{ color: '#1ed760' }}>사용 후 🐚 {remaining}개</span>
            </>
          )}
        </div>

        <div style={{ display: 'flex', gap: '8px', marginTop: '2px' }}>
          <button
            type="button"
            onClick={onClose}
            style={{
              flex: 1,
              padding: '11px 12px',
              borderRadius: '11px',
              border: '1px solid rgba(255, 255, 255, 0.14)',
              background: 'rgba(255, 255, 255, 0.05)',
              color: '#d4d4d8',
              fontSize: '13px',
              fontWeight: 800,
              cursor: 'pointer',
            }}
          >
            {cancelLabel || (isEn ? 'Not yet' : '잠깐만요')}
          </button>
          <button
            type="button"
            onClick={() => {
              if (isShort && onOpenShop) {
                onClose?.();
                onOpenShop({ requiredShells: cost, featureName: title });
                return;
              }
              onConfirm?.();
            }}
            style={{
              flex: 1.4,
              padding: '11px 12px',
              borderRadius: '11px',
              border: 'none',
              background: isShort && onOpenShop
                ? 'linear-gradient(90deg, #38bdf8, #1ed760)'
                : 'linear-gradient(90deg, #1ed760, #16a34a)',
              color: '#04130a',
              fontSize: '13px',
              fontWeight: 900,
              cursor: 'pointer',
            }}
          >
            {isShort && onOpenShop
              ? (isEn ? 'Open Daily Missions →' : '오늘의 미션 보기 →')
              : (confirmLabel || (isFree ? (isEn ? 'Start Free' : '무료로 시작하기') : (isEn ? `Spend 🐚 ${effectiveCost}` : `🐚 ${effectiveCost}개 사용하기`)))}
          </button>
        </div>
      </div>
    </div>
  );
}
