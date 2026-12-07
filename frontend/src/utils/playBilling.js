const PLAY_BILLING_METHOD = 'https://play.google.com/billing';

export const FALLBACK_SHELL_PACKS = [
  {
    product_id: 'kkiri_shells_10',
    shells: 10,
    name_ko: '조개 10개',
    name_en: '10 Shells',
    badge: '',
    fallback_price_krw: 3300,
    fallback_price_usd: '2.49',
    unit_note_ko: '끼리 커피값',
    unit_note_en: "KKIRI's Coffee",
  },
  {
    product_id: 'kkiri_shells_30',
    shells: 30,
    name_ko: '조개 30개',
    name_en: '30 Shells',
    badge: 'BEST',
    fallback_price_krw: 8800,
    fallback_price_usd: '6.99',
    unit_note_ko: '끼리 간식값',
    unit_note_en: "KKIRI's Snack",
  },
  {
    product_id: 'kkiri_shells_100',
    shells: 100,
    name_ko: '조개 100개',
    name_en: '100 Shells',
    badge: '',
    fallback_price_krw: 24900,
    fallback_price_usd: '18.99',
    unit_note_ko: '끼리 밥값',
    unit_note_en: "KKIRI's Meal",
  },
  {
    product_id: 'kkiri_shells_300',
    shells: 300,
    name_ko: '조개 300개',
    name_en: '300 Shells',
    badge: '',
    fallback_price_krw: 50000,
    fallback_price_usd: '36.99',
    unit_note_ko: '끼리 장비값',
    unit_note_en: "KKIRI's Studio Gear",
  },
];

export function isDigitalGoodsSupported() {
  return typeof window !== 'undefined' && typeof window.getDigitalGoodsService === 'function';
}

export function isPlayBillingPlatform() {
  if (typeof window === 'undefined') return false;
  if (isDigitalGoodsSupported()) return true;
  try {
    const ref = typeof document !== 'undefined' ? String(document.referrer || '') : '';
    if (ref.startsWith('android-app://')) return true;
    const ua = typeof navigator !== 'undefined' ? String(navigator.userAgent || '') : '';
    if (/Android/i.test(ua)) return true;
  } catch {
    // ignore
  }
  return false;
}

export async function getPlayBillingService() {
  if (!isDigitalGoodsSupported()) return null;
  try {
    const service = await window.getDigitalGoodsService(PLAY_BILLING_METHOD);
    return service || null;
  } catch {
    return null;
  }
}

export function formatPrice(amount, currency = 'KRW', lang = 'ko') {
  const num = Number(amount);
  if (!Number.isFinite(num)) return String(amount ?? '');
  const cur = String(currency || 'KRW').toUpperCase();
  const locale = lang === 'en' ? 'en-US' : 'ko-KR';
  try {
    return new Intl.NumberFormat(locale, {
      style: 'currency',
      currency: cur,
      maximumFractionDigits: cur === 'KRW' || cur === 'JPY' ? 0 : 2,
    }).format(num);
  } catch {
    return `${cur} ${num}`;
  }
}

export async function loadShellCatalog(apiBaseUrl, lang = 'ko') {
  const isEn = lang === 'en';
  let serverProducts = FALLBACK_SHELL_PACKS;
  let billingReady = false;
  let mockMode = false;

  try {
    const resp = await fetch(`${apiBaseUrl}/api/billing/catalog`);
    if (resp.ok) {
      const data = await resp.json();
      if (Array.isArray(data?.products) && data.products.length > 0) {
        serverProducts = data.products;
      }
      billingReady = Boolean(data?.billing_ready);
      mockMode = Boolean(data?.mock_mode);
    }
  } catch {
    // Keep fallback catalog on transient network error
  }

  const service = await getPlayBillingService();
  const inTwaBilling = Boolean(service);
  let serviceAvailable = false;
  const playDetailsMap = new Map();

  if (service && typeof service.getDetails === 'function') {
    try {
      const skus = serverProducts.map((p) => p.product_id);
      const details = await service.getDetails(skus);
      if (Array.isArray(details) && details.length > 0) {
        serviceAvailable = true;
        details.forEach((d) => {
          if (d?.itemId) playDetailsMap.set(d.itemId, d);
        });
      }
    } catch {
      serviceAvailable = false;
    }
  }

  const products = serverProducts.map((p) => {
    const playItem = playDetailsMap.get(p.product_id);
    const liveVal = playItem?.price?.value;
    const liveCur = playItem?.price?.currency;
    const hasLive = liveVal !== undefined && liveVal !== null && liveCur;

    const fallbackAmount = isEn ? Number(p.fallback_price_usd) : Number(p.fallback_price_krw);
    const fallbackCurrency = isEn ? 'USD' : 'KRW';
    const displayPrice = hasLive
      ? formatPrice(liveVal, liveCur, lang)
      : formatPrice(fallbackAmount, fallbackCurrency, lang);

    const parsedLive = Number(liveVal);
    const priceAmountMicros = hasLive && Number.isFinite(parsedLive) ? Math.round(parsedLive * 1_000_000) : null;

    return {
      ...p,
      title: playItem?.title || (isEn ? p.name_en : p.name_ko),
      description: playItem?.description || (isEn ? p.unit_note_en : p.unit_note_ko),
      displayPrice,
      currencyCode: hasLive ? String(liveCur).toUpperCase() : fallbackCurrency,
      priceAmountMicros,
      livePrice: Boolean(hasLive),
    };
  });

  return {
    products,
    billingReady,
    mockMode,
    inTwaBilling,
    serviceAvailable,
  };
}

function extractPurchaseToken(details) {
  if (!details) return '';
  if (typeof details === 'string') {
    try {
      const parsed = JSON.parse(details);
      return String(parsed?.purchaseToken || parsed?.purchase_token || '').trim();
    } catch {
      return '';
    }
  }
  return String(details.purchaseToken || details.purchase_token || '').trim();
}

async function consumePlayPurchase(service, purchaseToken) {
  if (!service || !purchaseToken) return;
  if (typeof service.consume === 'function') {
    try {
      await service.consume(purchaseToken);
      return;
    } catch {
      /* fallback or already consumed server-side */
    }
  }
  if (typeof service.acknowledge === 'function') {
    try {
      await service.acknowledge(purchaseToken, 'repeatable');
    } catch {
      /* ignore */
    }
  }
}

export async function purchaseShellPack({
  sku,
  apiBaseUrl,
  accessToken = '',
  getAccessToken = null,
  lang = 'ko',
  priceAmountMicros = null,
  currencyCode = null,
  termsVersion = null,
}) {
  const isEn = lang === 'en';
  const initialToken = accessToken || (getAccessToken ? await getAccessToken(false) : '');
  if (!initialToken) {
    throw new Error(isEn ? 'Please sign in first.' : '먼저 로그인해 주세요.');
  }
  if (typeof window === 'undefined' || typeof window.PaymentRequest !== 'function') {
    throw new Error(
      isEn
        ? 'Google Play in-app checkout is available in the Android app.'
        : 'Google Play 인앱 결제는 안드로이드 앱에서 이용할 수 있습니다.'
    );
  }

  const service = await getPlayBillingService();
  if (!service) {
    throw new Error(
      isEn
        ? 'Play Billing is only active inside the Google Play Android app.'
        : 'Google Play 스토어에서 설치한 안드로이드 앱에서만 결제를 진행할 수 있습니다.'
    );
  }

  const verifyTokenOnServer = async (targetPurchaseToken, fallbackBearer, includeConsent = false) => {
    const verifyWithToken = async (bearer) =>
      fetch(`${apiBaseUrl}/api/billing/google-play/verify`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${bearer}`,
        },
        body: JSON.stringify(
          includeConsent
            ? {
                product_id: sku,
                purchase_token: targetPurchaseToken,
                price_amount_micros: priceAmountMicros,
                currency_code: currencyCode,
                terms_version: termsVersion,
              }
            : {
                product_id: sku,
                purchase_token: targetPurchaseToken,
              }
        ),
      });

    let activeToken = getAccessToken
      ? (await getAccessToken(false)) || fallbackBearer
      : fallbackBearer;
    let resp = await verifyWithToken(activeToken);
    if (resp.status === 401 && getAccessToken) {
      const retryToken = await getAccessToken(true);
      if (retryToken) {
        activeToken = retryToken;
        resp = await verifyWithToken(activeToken);
      }
    }
    const data = await resp.json().catch(() => ({}));
    return { resp, data };
  };

  // Clear any stuck unconsumed purchase for this SKU before opening Play checkout
  if (typeof service.listPurchases === 'function') {
    try {
      const pendingList = (await service.listPurchases()) || [];
      const stuckItem = Array.isArray(pendingList)
        ? pendingList.find(
            (item) =>
              String(item?.itemId || '').trim() === sku &&
              String(item?.purchaseToken || '').trim()
          )
        : null;
      if (stuckItem) {
        const pendingToken = String(stuckItem.purchaseToken).trim();
        const { resp: pResp, data: pData } = await verifyTokenOnServer(
          pendingToken,
          initialToken,
          false
        );
        if (pResp.ok && pData?.ok) {
          await consumePlayPurchase(service, pendingToken);
          if (!pData.already_credited && Number(pData.shells_added ?? 0) > 0) {
            return {
              ok: true,
              canceled: false,
              productId: pData.product_id || sku,
              orderId: pData.order_id || '',
              shellsAdded: Number(pData.shells_added ?? 0),
              tokensRemaining: Number(pData.tokens_remaining ?? 0),
              alreadyCredited: false,
            };
          }
        }
      }
    } catch {
      /* proceed to normal checkout */
    }
  }

  const request = new window.PaymentRequest(
    [{ supportedMethods: PLAY_BILLING_METHOD, data: { sku } }],
    {
      total: {
        label: sku,
        amount: { currency: currencyCode || 'KRW', value: '0' },
      },
    }
  );

  let paymentResponse;
  try {
    paymentResponse = await request.show();
  } catch (err) {
    if (err?.name === 'AbortError') {
      return { canceled: true };
    }
    const errMsg = String(err?.message || '');
    if (err?.name === 'SecurityError' || /gesture|activation/i.test(errMsg)) {
      throw new Error(
        isEn
          ? 'Previous purchase state has been cleared. Please tap Buy once more.'
          : '이전 결제 잔여 상태를 정리했습니다. 결제 버튼을 한 번 더 눌러 주세요.',
        { cause: err }
      );
    }
    if (/already\s*own|ITEM_ALREADY_OWNED|보유/i.test(errMsg)) {
      const rec = await recoverUnconsumedPlayPurchases({
        apiBaseUrl,
        accessToken: initialToken,
        getAccessToken,
      });
      if (rec.recoveredCount > 0 && rec.latestTokens !== null) {
        return {
          ok: true,
          canceled: false,
          productId: sku,
          orderId: '',
          shellsAdded: rec.totalShellsAdded,
          tokensRemaining: rec.latestTokens,
          alreadyCredited: false,
        };
      }
      throw new Error(
        isEn
          ? 'Cleared a previous completed item. Please tap Buy one more time.'
          : '이전 완료된 상품의 잔여 상태를 정리했습니다. 결제 버튼을 한 번 더 눌러 주세요.',
        { cause: err }
      );
    }
    throw new Error(
      errMsg ||
        (isEn ? 'Could not open Google Play checkout.' : 'Google Play 결제창을 열지 못했습니다.'),
      { cause: err }
    );
  }

  const purchaseToken = extractPurchaseToken(paymentResponse?.details);
  if (!purchaseToken) {
    try {
      await paymentResponse.complete('fail');
    } catch { /* ignore */ }
    throw new Error(
      isEn ? 'Missing Google Play purchase token.' : 'Google Play 결제 영수증 토큰을 받지 못했습니다.'
    );
  }

  try {
    const { resp, data } = await verifyTokenOnServer(purchaseToken, initialToken, true);
    if (!resp.ok || !data?.ok) {
      throw new Error(
        data?.detail ||
          (isEn ? 'Server receipt verification failed.' : '서버 결제 검증에 실패했습니다.')
      );
    }

    await paymentResponse.complete('success');
    await consumePlayPurchase(service, purchaseToken);

    return {
      ok: true,
      canceled: false,
      productId: data.product_id || sku,
      orderId: data.order_id || '',
      shellsAdded: Number(data.shells_added ?? 0),
      tokensRemaining: Number(data.tokens_remaining ?? 0),
      alreadyCredited: Boolean(data.already_credited),
    };
  } catch (err) {
    try {
      await paymentResponse.complete('fail');
    } catch { /* ignore */ }
    throw err;
  }
}

export async function recoverUnconsumedPlayPurchases({
  apiBaseUrl,
  accessToken = '',
  getAccessToken = null,
}) {
  let activeToken = accessToken || (getAccessToken ? await getAccessToken(false) : '');
  if (!activeToken) {
    return { recoveredCount: 0, totalShellsAdded: 0, latestTokens: null };
  }
  const service = await getPlayBillingService();
  if (!service || typeof service.listPurchases !== 'function') {
    return { recoveredCount: 0, totalShellsAdded: 0, latestTokens: null };
  }

  let purchases;
  try {
    purchases = (await service.listPurchases()) || [];
  } catch {
    return { recoveredCount: 0, totalShellsAdded: 0, latestTokens: null };
  }
  if (!Array.isArray(purchases) || purchases.length === 0) {
    return { recoveredCount: 0, totalShellsAdded: 0, latestTokens: null };
  }

  let recoveredCount = 0;
  let totalShellsAdded = 0;
  let latestTokens = null;

  for (const item of purchases) {
    const sku = String(item?.itemId || '').trim();
    const token = String(item?.purchaseToken || '').trim();
    if (!sku || !token) continue;
    try {
      const verifyPurchase = async (bearer) =>
        fetch(`${apiBaseUrl}/api/billing/google-play/verify`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${bearer}`,
          },
          body: JSON.stringify({ product_id: sku, purchase_token: token }),
        });

      let resp = await verifyPurchase(activeToken);
      if (resp.status === 401 && getAccessToken) {
        const retryToken = await getAccessToken(true);
        if (retryToken) {
          activeToken = retryToken;
          resp = await verifyPurchase(activeToken);
        }
      }
      if (!resp.ok) continue;
      const data = await resp.json().catch(() => null);
      if (data?.ok) {
        if (!data.already_credited && Number(data.shells_added ?? 0) > 0) {
          recoveredCount += 1;
          totalShellsAdded += Number(data.shells_added ?? 0);
        }
        if (data.tokens_remaining !== undefined && data.tokens_remaining !== null) {
          latestTokens = Number(data.tokens_remaining);
        }
        await consumePlayPurchase(service, token);
      }
    } catch {
      // Continue attempting remaining pending purchases
    }
  }

  return { recoveredCount, totalShellsAdded, latestTokens };
}

export async function fetchPurchaseHistory({ apiBaseUrl, accessToken = '', getAccessToken = null }) {
  let activeToken = accessToken || (getAccessToken ? await getAccessToken(false) : '');
  if (!activeToken) return [];
  let resp = await fetch(`${apiBaseUrl}/api/billing/history`, {
    headers: { Authorization: `Bearer ${activeToken}` },
  });
  if (resp.status === 401 && getAccessToken) {
    const retryToken = await getAccessToken(true);
    if (retryToken) {
      activeToken = retryToken;
      resp = await fetch(`${apiBaseUrl}/api/billing/history`, {
        headers: { Authorization: `Bearer ${activeToken}` },
      });
    }
  }
  if (!resp.ok) return [];
  const data = await resp.json().catch(() => null);
  return Array.isArray(data?.items) ? data.items : [];
}
