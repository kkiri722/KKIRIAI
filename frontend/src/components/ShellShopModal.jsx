import React, { useEffect, useState, useCallback, useRef } from 'react';
import { supabase, getFreshAccessToken } from '../supabaseClient';
import {
  FALLBACK_SHELL_PACKS,
  fetchPurchaseHistory,
  formatPrice,
  isPlayBillingPlatform,
  loadShellCatalog,
  purchaseShellPack,
  recoverUnconsumedPlayPurchases,
} from '../utils/playBilling';

export default function ShellShopModal({
  isOpen,
  onClose,
  user = null,
  shellTokens = 0,
  lang = 'ko',
  apiBaseUrl,
  contextHint = null,
  onOpenAuth = null,
  onSyncShellTokens = null,
  onPurchaseSuccess = null,
}) {
  const isEn = lang === 'en';
  const [products, setProducts] = useState(FALLBACK_SHELL_PACKS);
  const [selectedSku, setSelectedSku] = useState('kkiri_shells_30');
  const [catalogState, setCatalogState] = useState({
    loading: false,
    billingReady: false,
    inTwaBilling: false,
    serviceAvailable: false,
    mockMode: false,
  });
  const [buyingSku, setBuyingSku] = useState('');
  const [restoring, setRestoring] = useState(false);
  const [statusMsg, setStatusMsg] = useState(null); // { type: 'ok' | 'err' | 'info', text: string }
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyItems, setHistoryItems] = useState([]);
  const [agreedPolicy, setAgreedPolicy] = useState(false);
  const isPlayPlatform = isPlayBillingPlatform();
  const showBillingUi = isPlayPlatform || catalogState.inTwaBilling;

  const refreshCatalog = useCallback(async () => {
    setCatalogState((prev) => ({ ...prev, loading: true }));
    const res = await loadShellCatalog(apiBaseUrl, lang);
    setProducts(res.products);
    setCatalogState({
      loading: false,
      billingReady: res.billingReady,
      inTwaBilling: res.inTwaBilling,
      serviceAvailable: res.serviceAvailable,
      mockMode: res.mockMode,
    });
  }, [apiBaseUrl, lang]);

  const syncTokensRef = useRef(onSyncShellTokens);
  useEffect(() => {
    syncTokensRef.current = onSyncShellTokens;
  }, [onSyncShellTokens]);

  useEffect(() => {
    if (!isOpen) return;
    setStatusMsg(null);
    setAgreedPolicy(false);
    setHistoryOpen(false);
    if (!isPlayPlatform) return;

    refreshCatalog();
    if (!user?.id) return;

    let cancelled = false;
    (async () => {
      try {
        const token = await getFreshAccessToken();
        if (!token || cancelled) return;
        const rec = await recoverUnconsumedPlayPurchases({
          apiBaseUrl,
          accessToken: token,
          getAccessToken: getFreshAccessToken,
        });
        if (cancelled) return;
        if (rec.latestTokens !== null) {
          syncTokensRef.current?.(rec.latestTokens);
        }
        if (rec.recoveredCount > 0) {
          setStatusMsg({
            type: 'ok',
            text: isEn
              ? `Restored +${rec.totalShellsAdded} 🐚 Shells from a pending Play purchase!`
              : `미지급 결제 복구 완료! 🐚 조개 +${rec.totalShellsAdded}개가 지급되었습니다.`,
          });
        }
      } catch {
        /* ignore background cleanup */
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [isOpen, isPlayPlatform, user?.id, apiBaseUrl, isEn, refreshCatalog]);

  const loadHistory = useCallback(async () => {
    if (!supabase || !user) return;
    setHistoryLoading(true);
    try {
      const token = await getFreshAccessToken();
      if (!token) return;
      const items = await fetchPurchaseHistory({
        apiBaseUrl,
        accessToken: token,
        getAccessToken: getFreshAccessToken,
      });
      setHistoryItems(items);
    } finally {
      setHistoryLoading(false);
    }
  }, [apiBaseUrl, user]);

  useEffect(() => {
    if (isOpen && historyOpen && user) {
      loadHistory();
    }
  }, [isOpen, historyOpen, user, loadHistory]);

  if (!isOpen) return null;

  const selectedProduct = products.find((p) => p.product_id === selectedSku) || products[0];
  const canCheckoutNow = catalogState.inTwaBilling && catalogState.billingReady;

  const handleBuy = async (pack) => {
    if (!pack) return;
    if (!user) {
      onOpenAuth?.();
      return;
    }
    if (!catalogState.inTwaBilling) {
      setStatusMsg({
        type: 'info',
        text: isEn
          ? 'Google Play checkout works inside the KKIRI AI Android app. You can preview options here on web.'
          : 'Google Play 인앱 결제는 KKIRI AI 안드로이드 앱에서 바로 진행할 수 있어요. (현재 웹 미리보기 모드)',
      });
      return;
    }
    if (!catalogState.billingReady) {
      setStatusMsg({
        type: 'info',
        text: isEn
          ? 'In-app billing is currently being connected to Google Play Store. Please check back shortly.'
          : '스토어 결제 연동 준비 중입니다. Play Console 상품 등록 완료 후 바로 오픈됩니다.',
      });
      return;
    }
    if (!agreedPolicy) {
      setStatusMsg({
        type: 'info',
        text: isEn
          ? 'Please agree to the Terms & Refund Policy checkbox below before checkout.'
          : '결제 전 아래 약관 및 환불규정 동의 체크박스를 먼저 선택해 주세요.',
      });
      return;
    }

    setBuyingSku(pack.product_id);
    setStatusMsg(null);
    try {
      const accessToken = await getFreshAccessToken();
      if (!accessToken) {
        setStatusMsg({
          type: 'err',
          text: isEn
            ? 'Your login session expired. Please sign in again before checkout.'
            : '로그인 세션이 만료되었습니다. 다시 로그인한 뒤 결제를 진행해 주세요.',
        });
        onOpenAuth?.();
        return;
      }

      const res = await purchaseShellPack({
        sku: pack.product_id,
        apiBaseUrl,
        accessToken,
        getAccessToken: getFreshAccessToken,
        lang,
        priceAmountMicros: pack.priceAmountMicros ?? null,
        currencyCode: pack.currencyCode ?? null,
        termsVersion: '2026-12-04',
      });

      if (res?.canceled) {
        setStatusMsg({
          type: 'info',
          text: isEn ? 'Purchase canceled.' : '결제가 취소되었습니다.',
        });
        return;
      }

      if (res?.ok) {
        onSyncShellTokens?.(res.tokensRemaining);
        onPurchaseSuccess?.(res);
        setStatusMsg({
          type: 'ok',
          text: res.alreadyCredited
            ? (isEn
                ? `Already credited! Current balance: 🐚 ${res.tokensRemaining}`
                : `이미 지급 완료된 결제입니다. 현재 보유 🐚 ${res.tokensRemaining}개`)
            : (isEn
                ? `+${res.shellsAdded} 🐚 Shells credited! New balance: ${res.tokensRemaining}`
                : `🐚 조개 +${res.shellsAdded}개 충전 완료! (보유 ${res.tokensRemaining}개)`),
        });
        if (historyOpen) {
          loadHistory();
        }
      }
    } catch (err) {
      setStatusMsg({
        type: 'err',
        text: err?.message || (isEn ? 'Purchase failed.' : '결제 처리 중 오류가 발생했습니다.'),
      });
    } finally {
      setBuyingSku('');
    }
  };

  const handleRestore = async () => {
    if (!user) {
      onOpenAuth?.();
      return;
    }
    setRestoring(true);
    setStatusMsg(null);
    try {
      const accessToken = await getFreshAccessToken();
      if (!accessToken) {
        setStatusMsg({
          type: 'err',
          text: isEn
            ? 'Your login session expired. Please sign in again.'
            : '로그인 세션이 만료되었습니다. 다시 로그인해 주세요.',
        });
        onOpenAuth?.();
        return;
      }
      const res = await recoverUnconsumedPlayPurchases({
        apiBaseUrl,
        accessToken,
        getAccessToken: getFreshAccessToken,
      });
      if (res.latestTokens !== null) {
        onSyncShellTokens?.(res.latestTokens);
      }
      if (res.recoveredCount > 0) {
        setStatusMsg({
          type: 'ok',
          text: isEn
            ? `Restored +${res.totalShellsAdded} 🐚 Shells from pending Play purchases!`
            : `미지급 결제 복구 완료! 🐚 조개 +${res.totalShellsAdded}개가 지급되었습니다.`,
        });
        if (historyOpen) loadHistory();
      } else {
        setStatusMsg({
          type: 'info',
          text: isEn
            ? 'No pending uncredited Google Play purchases found.'
            : '미지급된 Google Play 결제 건이 없습니다.',
        });
      }
    } finally {
      setRestoring(false);
    }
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
        background: 'rgba(0, 0, 0, 0.76)',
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
          maxWidth: '460px',
          maxHeight: '90vh',
          overflowY: 'auto',
          borderRadius: '20px',
          background: 'linear-gradient(165deg, #161923 0%, #0b0d12 100%)',
          border: '1px solid rgba(30, 215, 96, 0.35)',
          boxShadow: '0 24px 60px rgba(0, 0, 0, 0.72)',
          padding: '20px 18px',
          color: '#f4f4f5',
          display: 'flex',
          flexDirection: 'column',
          gap: '12px',
        }}
      >
        {/* Header */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '10px' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <img
              src="/icon-192.png"
              alt="KKIRI"
              style={{
                width: '40px',
                height: '40px',
                borderRadius: '50%',
                objectFit: 'cover',
                border: '1.5px solid rgba(30, 215, 96, 0.65)',
              }}
            />
            <div>
              <div style={{ fontSize: '16px', fontWeight: 900, color: '#ffffff' }}>
                {showBillingUi
                  ? (isEn ? '🐚 KKIRI Shell Store' : '🐚 조개 충전소')
                  : (isEn ? '🐚 My Shell Wallet' : '🐚 내 조개 지갑')}
              </div>
              <div style={{ fontSize: '11px', color: '#a1a1aa' }}>
                {showBillingUi
                  ? (isEn ? 'Deep Coach · Mastering · AI Covers' : '청음 코칭 · AI 마스터링 · 앨범 커버')
                  : (isEn ? 'Free Shell rewards & synced account wallet' : '무료 조개 적립 및 계정 지갑 안내')}
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexShrink: 0 }}>
            <span
              style={{
                padding: '5px 10px',
                borderRadius: '999px',
                background: 'rgba(30, 215, 96, 0.14)',
                border: '1px solid rgba(30, 215, 96, 0.45)',
                color: '#1ed760',
                fontSize: '12px',
                fontWeight: 900,
                whiteSpace: 'nowrap',
                flexShrink: 0,
              }}
            >
              {user ? (isEn ? `🐚 ${shellTokens}` : `🐚 ${shellTokens}개`) : (isEn ? 'Guest' : '비로그인')}
            </span>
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
              }}
            >
              ✕
            </button>
          </div>
        </div>

        {historyOpen && user ? (
          <>
            {/* Dedicated Charge History Sub-View */}
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: '8px',
                paddingTop: '2px',
              }}
            >
              <button
                type="button"
                onClick={() => setHistoryOpen(false)}
                style={{
                  padding: '7px 11px',
                  borderRadius: '9px',
                  border: '1px solid rgba(255,255,255,0.14)',
                  background: 'rgba(255,255,255,0.05)',
                  color: '#e4e4e7',
                  fontSize: '12px',
                  fontWeight: 800,
                  cursor: 'pointer',
                }}
              >
                {showBillingUi
                  ? (isEn ? '← Back to Store' : '← 충전소로 돌아가기')
                  : (isEn ? '← Back to Wallet' : '← 지갑으로 돌아가기')}
              </button>
              <button
                type="button"
                disabled={historyLoading}
                onClick={loadHistory}
                style={{
                  padding: '7px 11px',
                  borderRadius: '9px',
                  border: '1px solid rgba(30, 215, 96, 0.3)',
                  background: 'rgba(30, 215, 96, 0.1)',
                  color: '#86efac',
                  fontSize: '11.5px',
                  fontWeight: 800,
                  cursor: historyLoading ? 'wait' : 'pointer',
                  opacity: historyLoading ? 0.65 : 1,
                }}
              >
                {historyLoading
                  ? (isEn ? 'Loading...' : '불러오는 중...')
                  : (isEn ? 'Refresh' : '새로고침')}
              </button>
            </div>

            <div
              style={{
                flexShrink: 0,
                maxHeight: '54vh',
                overflowY: 'auto',
                display: 'flex',
                flexDirection: 'column',
                gap: '8px',
                paddingRight: '2px',
              }}
            >
              {historyLoading ? (
                <div style={{ padding: '28px 14px', textAlign: 'center', fontSize: '12.5px', color: '#a1a1aa' }}>
                  {isEn ? 'Loading purchase history...' : '충전 내역을 불러오는 중...'}
                </div>
              ) : historyItems.length === 0 ? (
                <div
                  style={{
                    padding: '28px 14px',
                    textAlign: 'center',
                    fontSize: '12.5px',
                    color: '#71717a',
                    borderRadius: '12px',
                    background: 'rgba(255, 255, 255, 0.025)',
                    border: '1px solid rgba(255, 255, 255, 0.07)',
                  }}
                >
                  {isEn ? 'No completed purchases yet.' : '아직 조개 충전 내역이 없습니다.'}
                </div>
              ) : (
                historyItems.map((row) => {
                  const matchedPack =
                    products.find((p) => p.product_id === row.product_id) ||
                    FALLBACK_SHELL_PACKS.find((p) => p.product_id === row.product_id);
                  const packTitle = matchedPack
                    ? (isEn ? matchedPack.name_en : matchedPack.name_ko)
                    : (isEn ? `+${row.shells_granted} Shells` : `조개 ${row.shells_granted}개`);
                  const isCompleted = row.status === 'completed';
                  const statusLabel = isCompleted
                    ? (isEn ? 'Completed' : '결제 완료')
                    : row.status === 'refunded'
                      ? (isEn ? 'Refunded' : '환불 회수')
                      : row.status === 'revoked'
                        ? (isEn ? 'Revoked' : '취소 회수')
                        : row.status;
                  const paidPriceText =
                    row.price_amount_micros !== null &&
                    row.price_amount_micros !== undefined &&
                    Number.isFinite(Number(row.price_amount_micros))
                      ? formatPrice(
                          Number(row.price_amount_micros) / 1_000_000,
                          row.currency_code || 'KRW',
                          lang
                        )
                      : '';
                  const dateText = row.created_at
                    ? new Date(row.created_at).toLocaleString(isEn ? 'en-US' : 'ko-KR', {
                        year: 'numeric',
                        month: '2-digit',
                        day: '2-digit',
                        hour: '2-digit',
                        minute: '2-digit',
                      })
                    : '';

                  return (
                    <div
                      key={row.id}
                      style={{
                        flexShrink: 0,
                        padding: '12px 13px',
                        borderRadius: '12px',
                        background: 'rgba(255, 255, 255, 0.04)',
                        border: '1px solid rgba(255, 255, 255, 0.09)',
                        display: 'flex',
                        flexDirection: 'column',
                        gap: '6px',
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px' }}>
                        <div style={{ fontSize: '13.5px', fontWeight: 900, color: '#ffffff' }}>
                          🐚 {packTitle} (+{row.shells_granted})
                        </div>
                        <span
                          style={{
                            flexShrink: 0,
                            fontSize: '10.5px',
                            fontWeight: 800,
                            padding: '3px 8px',
                            borderRadius: '999px',
                            background: isCompleted
                              ? 'rgba(30, 215, 96, 0.14)'
                              : 'rgba(248, 113, 113, 0.14)',
                            border: isCompleted
                              ? '1px solid rgba(30, 215, 96, 0.38)'
                              : '1px solid rgba(248, 113, 113, 0.38)',
                            color: isCompleted ? '#86efac' : '#fca5a5',
                          }}
                        >
                          {statusLabel}
                        </span>
                      </div>

                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px', fontSize: '11.5px', color: '#a1a1aa' }}>
                        <span>{dateText}</span>
                        {paidPriceText ? (
                          <strong style={{ color: '#e4e4e7', fontWeight: 800 }}>{paidPriceText}</strong>
                        ) : null}
                      </div>

                      {row.order_id ? (
                        <div style={{ fontSize: '10.5px', color: '#71717a', wordBreak: 'break-all' }}>
                          {isEn ? 'Order ID: ' : '주문번호: '}{row.order_id}
                        </div>
                      ) : null}
                    </div>
                  );
                })
              )}
            </div>
          </>
        ) : (
          <>
            {/* Shortfall context strip */}
            {contextHint?.requiredShells ? (
              <div
                style={{
                  padding: '9px 12px',
                  borderRadius: '10px',
                  background: 'rgba(251, 191, 36, 0.12)',
                  border: '1px solid rgba(251, 191, 36, 0.35)',
                  color: '#fde68a',
                  fontSize: '12px',
                  fontWeight: 700,
                  lineHeight: 1.45,
                }}
              >
                {isEn
                  ? `${contextHint.featureName || 'This studio feature'} requires 🐚 ${contextHint.requiredShells} Shells (Current: 🐚 ${shellTokens}).`
                  : `${contextHint.featureName || '해당 기능'} 실행에 🐚 조개 ${contextHint.requiredShells}개가 필요합니다. (현재 보유: 🐚 ${shellTokens}개)`}
              </div>
            ) : null}

            {/* Usage & Free Daily Check-in Strip */}
            <div
              style={{
                padding: '9px 12px',
                borderRadius: '11px',
                background: 'rgba(255, 255, 255, 0.035)',
                border: '1px solid rgba(255, 255, 255, 0.08)',
                fontSize: '11.5px',
                color: '#d4d4d8',
                lineHeight: 1.5,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'flex-start', gap: '6px' }}>
                <span style={{ color: '#a1a1aa', fontWeight: 700, flexShrink: 0 }}>
                  {isEn ? 'Usage:' : '사용처:'}
                </span>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '1px' }}>
                  <div>
                    {isEn
                      ? 'Deep Coach (3) · Master MP3 (3) / WAV (5)'
                      : 'Deep Coach (3) · 마스터링 MP3 (3) / WAV (5)'}
                  </div>
                  <div>
                    {isEn
                      ? 'Title Picker (5) · Album Cover (10)'
                      : '타이틀 선정 (5) · 앨범 커버 3종 (10)'}
                  </div>
                </div>
              </div>
              <div style={{ color: '#7dd3fc', marginTop: '5px', fontWeight: 700 }}>
                {isEn
                  ? 'Tip: Analyze 1 track daily and KKIRI gifts you +1 Shell!'
                  : '꿀팁: 매일 1곡 분석을 완료하면 끼리가 조개 +1개를 선물해 드려요!'}
              </div>
            </div>

            {showBillingUi ? (
              <>
                {/* Platform Readiness Banner */}
                <div
                  style={{
                    padding: '8px 11px',
                    borderRadius: '10px',
                    background: canCheckoutNow
                      ? 'rgba(30, 215, 96, 0.1)'
                      : 'rgba(56, 189, 248, 0.1)',
                    border: canCheckoutNow
                      ? '1px solid rgba(30, 215, 96, 0.35)'
                      : '1px solid rgba(56, 189, 248, 0.32)',
                    fontSize: '11.5px',
                    fontWeight: 700,
                    color: canCheckoutNow ? '#86efac' : '#bae6fd',
                  }}
                >
                  {catalogState.loading
                    ? (isEn ? 'Checking Google Play Store catalog...' : '스토어 상품 정보를 불러오는 중...')
                    : canCheckoutNow
                      ? (isEn
                          ? 'Google Play In-App Billing ready · Instant automatic credit'
                          : 'Google Play 인앱 결제 준비 완료 · 결제 즉시 지갑 자동 충전')
                      : catalogState.inTwaBilling
                        ? (isEn
                            ? 'Store billing integration in progress · Preview pricing shown'
                            : '스토어 결제 연동 준비 중 · Play Console 상품 승인 후 즉시 결제 가능')
                        : (isEn
                            ? 'Web preview mode · In-app checkout activates in the Google Play Android app'
                            : '현재 웹 미리보기 모드 · Google Play 안드로이드 앱에서 인앱 결제로 바로 충전돼요')}
                </div>

                {/* 4 Pack Cards */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  {products.map((pack) => {
                    const isSelected = selectedSku === pack.product_id;
                    const isBuying = buyingSku === pack.product_id;
                    const labelName = isEn ? pack.name_en : pack.name_ko;
                    const unitNote = isEn ? pack.unit_note_en : pack.unit_note_ko;
                    const priceLabel =
                      pack.displayPrice ||
                      formatPrice(isEn ? pack.fallback_price_usd : pack.fallback_price_krw, isEn ? 'USD' : 'KRW', lang);

                    return (
                      <div
                        key={pack.product_id}
                        onClick={() => setSelectedSku(pack.product_id)}
                        style={{
                          borderRadius: '14px',
                          padding: '10px 13px',
                          cursor: 'pointer',
                          background: isSelected
                            ? 'linear-gradient(135deg, rgba(30, 215, 96, 0.15), rgba(16, 185, 129, 0.06))'
                            : 'rgba(255, 255, 255, 0.03)',
                          border: isSelected
                            ? '1.5px solid rgba(30, 215, 96, 0.72)'
                            : '1px solid rgba(255, 255, 255, 0.1)',
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          gap: '10px',
                          transition: 'all 0.15s ease',
                        }}
                      >
                        <div style={{ minWidth: 0 }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                            <span style={{ fontSize: '14.5px', fontWeight: 900, color: '#ffffff' }}>
                              🐚 {labelName}
                            </span>
                            {pack.badge ? (
                              <span
                                style={{
                                  fontSize: '10px',
                                  fontWeight: 900,
                                  padding: '2px 7px',
                                  borderRadius: '999px',
                                  background: pack.badge === 'BEST' ? '#1ed760' : '#a78bfa',
                                  color: '#07130c',
                                }}
                              >
                                {pack.badge}
                              </span>
                            ) : null}
                          </div>
                          <div style={{ fontSize: '11.5px', color: '#a1a1aa', marginTop: '3px' }}>
                            {unitNote}
                          </div>
                        </div>

                        <button
                          type="button"
                          disabled={Boolean(buyingSku)}
                          onClick={(e) => {
                            e.stopPropagation();
                            setSelectedSku(pack.product_id);
                            handleBuy(pack);
                          }}
                          style={{
                            flexShrink: 0,
                            padding: '9px 13px',
                            borderRadius: '10px',
                            border: 'none',
                            background: canCheckoutNow
                              ? 'linear-gradient(90deg, #1ed760, #16a34a)'
                              : 'rgba(255, 255, 255, 0.12)',
                            color: canCheckoutNow ? '#04130a' : '#f4f4f5',
                            fontSize: '13px',
                            fontWeight: 900,
                            cursor: buyingSku ? 'wait' : 'pointer',
                            opacity: buyingSku && !isBuying ? 0.6 : 1,
                          }}
                        >
                          {isBuying
                            ? (isEn ? 'Processing...' : '결제 중...')
                            : !pack.livePrice && !canCheckoutNow
                              ? `${priceLabel}`
                              : priceLabel}
                        </button>
                      </div>
                    );
                  })}
                </div>

                {/* Status Message */}
                {statusMsg ? (
                  <div
                    style={{
                      padding: '10px 12px',
                      borderRadius: '10px',
                      fontSize: '12px',
                      fontWeight: 700,
                      lineHeight: 1.45,
                      background:
                        statusMsg.type === 'ok'
                          ? 'rgba(30, 215, 96, 0.14)'
                          : statusMsg.type === 'err'
                            ? 'rgba(239, 68, 68, 0.16)'
                            : 'rgba(56, 189, 248, 0.14)',
                      border:
                        statusMsg.type === 'ok'
                          ? '1px solid rgba(30, 215, 96, 0.4)'
                          : statusMsg.type === 'err'
                            ? '1px solid rgba(239, 68, 68, 0.45)'
                            : '1px solid rgba(56, 189, 248, 0.4)',
                      color:
                        statusMsg.type === 'ok'
                          ? '#bbf7d0'
                          : statusMsg.type === 'err'
                            ? '#fecaca'
                            : '#e0f2fe',
                    }}
                  >
                    {statusMsg.text}
                  </div>
                ) : null}

                {/* Pre-checkout Refund Policy Consent */}
                {user && (
                  <label
                    style={{
                      display: 'flex',
                      alignItems: 'flex-start',
                      gap: '8px',
                      padding: '9px 11px',
                      borderRadius: '10px',
                      background: 'rgba(255, 255, 255, 0.03)',
                      border: agreedPolicy
                        ? '1px solid rgba(30, 215, 96, 0.45)'
                        : '1px solid rgba(255, 255, 255, 0.09)',
                      fontSize: '11.5px',
                      color: '#d4d4d8',
                      lineHeight: 1.45,
                      cursor: 'pointer',
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={agreedPolicy}
                      onChange={(e) => setAgreedPolicy(e.target.checked)}
                      style={{ marginTop: '2px', accentColor: '#1ed760', width: '15px', height: '15px', flexShrink: 0 }}
                    />
                    <span>
                      {isEn
                        ? 'I agree to the Terms & Refund Policy (non-refundable once spent; minor consent notice). '
                        : '유료 조개 구매 조건 및 환불 규정(사용 개시 시 청약철회 제한·미성년자 결제 안내)에 동의합니다. '}
                      <a
                        href="/terms.html"
                        target="_blank"
                        rel="noreferrer"
                        onClick={(e) => e.stopPropagation()}
                        style={{ color: '#1ed760', fontWeight: 800, textDecoration: 'underline' }}
                      >
                        {isEn ? '[Terms]' : '[약관·환불규정]'}
                      </a>
                    </span>
                  </label>
                )}

                {/* Primary CTA for selected option + Utility actions */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', marginTop: '2px' }}>
                  {!user ? (
                    <button
                      type="button"
                      onClick={() => onOpenAuth?.()}
                      style={{
                        width: '100%',
                        padding: '12px',
                        borderRadius: '12px',
                        border: 'none',
                        background: 'linear-gradient(90deg, #1ed760, #16a34a)',
                        color: '#04130a',
                        fontSize: '13.5px',
                        fontWeight: 900,
                        cursor: 'pointer',
                      }}
                    >
                      {isEn ? 'Sign In to Top Up Shells' : '로그인하고 조개 충전하기'}
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={Boolean(buyingSku)}
                      onClick={() => handleBuy(selectedProduct)}
                      style={{
                        width: '100%',
                        padding: '12px',
                        borderRadius: '12px',
                        border: 'none',
                        background: canCheckoutNow
                          ? 'linear-gradient(90deg, #1ed760, #16a34a)'
                          : 'rgba(255, 255, 255, 0.12)',
                        color: canCheckoutNow ? '#04130a' : '#f4f4f5',
                        fontSize: '13.5px',
                        fontWeight: 900,
                        cursor: buyingSku ? 'wait' : 'pointer',
                      }}
                    >
                      {buyingSku
                        ? (isEn ? 'Completing Play Checkout...' : '결제 검증 및 조개 지급 중...')
                        : isEn
                          ? `Buy ${selectedProduct?.name_en} (${selectedProduct?.displayPrice || ''})`
                          : `${selectedProduct?.name_ko} 결제하기 (${selectedProduct?.displayPrice || ''})`}
                    </button>
                  )}

                  <div style={{ display: 'flex', gap: '8px' }}>
                    {catalogState.inTwaBilling && (
                      <button
                        type="button"
                        disabled={restoring}
                        onClick={handleRestore}
                        style={{
                          flex: 1,
                          padding: '9px 10px',
                          borderRadius: '10px',
                          border: '1px solid rgba(255,255,255,0.14)',
                          background: 'rgba(255,255,255,0.04)',
                          color: '#d4d4d8',
                          fontSize: '11.5px',
                          fontWeight: 700,
                          cursor: restoring ? 'wait' : 'pointer',
                        }}
                      >
                        {restoring
                          ? (isEn ? 'Checking...' : '확인 중...')
                          : (isEn ? 'Restore Pending Purchases' : '미지급 결제 복구')}
                      </button>
                    )}
                    {user && (
                      <button
                        type="button"
                        onClick={() => setHistoryOpen(true)}
                        style={{
                          flex: 1,
                          padding: '9px 10px',
                          borderRadius: '10px',
                          border: '1px solid rgba(255,255,255,0.14)',
                          background: 'rgba(255,255,255,0.04)',
                          color: '#d4d4d8',
                          fontSize: '11.5px',
                          fontWeight: 700,
                          cursor: 'pointer',
                        }}
                      >
                        {isEn ? 'Charge History' : '충전 내역 보기'}
                      </button>
                    )}
                  </div>
                </div>
              </>
            ) : (
              <>
                {/* Free Shell Rewards & Cross-Device Wallet Guide (PC Web / MS Store) */}
                <div
                  style={{
                    borderRadius: '14px',
                    padding: '13px 14px',
                    background: 'linear-gradient(135deg, rgba(30, 215, 96, 0.08), rgba(56, 189, 248, 0.06))',
                    border: '1px solid rgba(30, 215, 96, 0.28)',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '8px',
                    fontSize: '12px',
                    color: '#e4e4e7',
                    lineHeight: 1.55,
                  }}
                >
                  <div style={{ fontSize: '13px', fontWeight: 900, color: '#1ed760' }}>
                    {isEn ? 'Free Shell Rewards & Wallet Sync' : '무료 조개 적립 · 계정 지갑 동기화'}
                  </div>
                  <div>• {isEn ? 'Sign-up welcome bonus: +4 Shells' : '회원가입 웰컴 조개: +4개 즉시 지급'}</div>
                  <div>• {isEn ? 'First track analysis bonus: +6 Shells (10 total)' : '첫 1곡 분석 런칭 보너스: +6개 (총 10개)'}</div>
                  <div>• {isEn ? 'Daily bonus: +1 Shell on your first track analysis each day' : '매일 첫 1곡 분석 완료 시 +1개 선물'}</div>
                  <div style={{ color: '#a1a1aa', fontSize: '11.5px', paddingTop: '4px', borderTop: '1px solid rgba(255,255,255,0.08)' }}>
                    {isEn
                      ? 'Your Shell balance automatically syncs across every device signed in with the same account.'
                      : '동일한 계정으로 로그인하면 모든 기기에서 보유 조개 잔액이 자동으로 동기화됩니다.'}
                  </div>
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', marginTop: '2px' }}>
                  {!user ? (
                    <button
                      type="button"
                      onClick={() => onOpenAuth?.()}
                      style={{
                        width: '100%',
                        padding: '12px',
                        borderRadius: '12px',
                        border: 'none',
                        background: 'linear-gradient(90deg, #1ed760, #16a34a)',
                        color: '#04130a',
                        fontSize: '13.5px',
                        fontWeight: 900,
                        cursor: 'pointer',
                      }}
                    >
                      {isEn ? 'Sign In for 4+6 Free Shells' : '로그인하고 무료 🐚 4+6개 받기'}
                    </button>
                  ) : (
                    <div style={{ display: 'flex', gap: '8px' }}>
                      <button
                        type="button"
                        onClick={() => setHistoryOpen(true)}
                        style={{
                          flex: 1,
                          padding: '10px 12px',
                          borderRadius: '10px',
                          border: '1px solid rgba(255,255,255,0.14)',
                          background: 'rgba(255,255,255,0.04)',
                          color: '#d4d4d8',
                          fontSize: '12px',
                          fontWeight: 700,
                          cursor: 'pointer',
                        }}
                      >
                        {isEn ? 'Charge History' : '충전 내역 보기'}
                      </button>
                      <button
                        type="button"
                        onClick={onClose}
                        style={{
                          flex: 1,
                          padding: '10px 12px',
                          borderRadius: '10px',
                          border: 'none',
                          background: 'linear-gradient(90deg, #1ed760, #16a34a)',
                          color: '#04130a',
                          fontSize: '12.5px',
                          fontWeight: 900,
                          cursor: 'pointer',
                        }}
                      >
                        {isEn ? 'Close' : '확인'}
                      </button>
                    </div>
                  )}
                </div>
              </>
            )}
          </>
        )}

        {/* Policy Footer */}
        <div style={{ fontSize: '10.5px', color: '#71717a', lineHeight: 1.5, textAlign: 'center', display: 'flex', flexDirection: 'column', gap: '4px' }}>
          {showBillingUi && (
            <div>
              {isEn
                ? 'Processed via Google Play Billing · Unused paid Shells refundable within 7 days; restricted once spent.'
                : 'Google Play 인앱 결제 처리 · 미사용 유료 조개는 7일 내 전액 환불 가능하며 사용 개시 시 환불이 제한됩니다.'}
            </div>
          )}
          <div style={{ display: 'flex', justifyContent: 'center', gap: '10px', flexWrap: 'wrap' }}>
            <a href="/terms.html" target="_blank" rel="noreferrer" style={{ color: '#a1a1aa', textDecoration: 'none' }}>
              {isEn ? 'Terms & Refunds' : '이용약관·환불규정'}
            </a>
            <span>·</span>
            <a href="/privacy.html" target="_blank" rel="noreferrer" style={{ color: '#a1a1aa', textDecoration: 'none' }}>
              {isEn ? 'Privacy Policy' : '개인정보처리방침'}
            </a>
            <span>·</span>
            <a href="https://open.kakao.com/me/kkiriai" target="_blank" rel="noreferrer" style={{ color: '#1ed760', textDecoration: 'none' }}>
              {showBillingUi
                ? (isEn ? '1:1 Refund Support' : '1:1 환불·결제 문의')
                : (isEn ? '1:1 Support' : '1:1 고객센터')}
            </a>
          </div>
        </div>
      </div>
    </div>
  );
}
