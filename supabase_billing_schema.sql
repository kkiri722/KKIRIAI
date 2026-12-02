-- =====================================================================
-- KKIRI AI 조개 인앱 결제(Google Play Billing) Supabase 스키마 & 보안 RPC
-- (Supabase SQL Editor에서 1회 실행)
-- =====================================================================

-- 1) 결제 원장 테이블 (purchase_token UNIQUE로 중복 지급 / 리플레이 공격 원천 차단)
CREATE TABLE IF NOT EXISTS public.shell_purchases (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  provider TEXT NOT NULL DEFAULT 'google_play',
  product_id TEXT NOT NULL,
  purchase_token TEXT NOT NULL UNIQUE,
  order_id TEXT,
  shells_granted INTEGER NOT NULL CHECK (shells_granted > 0),
  price_amount_micros BIGINT,
  currency_code TEXT,
  status TEXT NOT NULL DEFAULT 'completed' CHECK (status IN ('completed', 'refunded', 'revoked')),
  raw_receipt JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_shell_purchases_user_created
  ON public.shell_purchases (user_id, created_at DESC);

-- 2) RLS 활성화: 본인 결제 내역 조회만 허용 (INSERT/UPDATE/DELETE는 클라이언트 전면 차단)
ALTER TABLE public.shell_purchases ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "purchases_select_own" ON public.shell_purchases;
CREATE POLICY "purchases_select_own"
  ON public.shell_purchases FOR SELECT
  USING (auth.uid() = user_id);

-- 3) 서버(service_role) 전용 원자적 조개 충전 RPC
CREATE OR REPLACE FUNCTION public.credit_purchased_shells(
  p_user_id UUID,
  p_provider TEXT,
  p_product_id TEXT,
  p_purchase_token TEXT,
  p_order_id TEXT,
  p_shells INTEGER,
  p_price_amount_micros BIGINT DEFAULT NULL,
  p_currency_code TEXT DEFAULT NULL,
  p_raw_receipt JSONB DEFAULT NULL
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_purchase_id UUID;
  v_tokens INTEGER := 0;
  v_clean_token TEXT := BTRIM(COALESCE(p_purchase_token, ''));
BEGIN
  IF p_user_id IS NULL THEN
    RAISE EXCEPTION 'p_user_id is required';
  END IF;
  IF p_shells IS NULL OR p_shells <= 0 THEN
    RAISE EXCEPTION 'p_shells must be positive';
  END IF;
  IF v_clean_token = '' THEN
    RAISE EXCEPTION 'p_purchase_token is required';
  END IF;

  -- 지갑이 아직 없는 신규 유저도 안전하게 생성
  INSERT INTO public.user_wallets (user_id, display_name, provider, tokens)
  VALUES (p_user_id, 'Producer', COALESCE(NULLIF(BTRIM(p_provider), ''), 'google_play'), 0)
  ON CONFLICT (user_id) DO NOTHING;

  -- 동일 purchase_token 중복 지급 방지 (원자적 멱등 처리)
  INSERT INTO public.shell_purchases (
    user_id,
    provider,
    product_id,
    purchase_token,
    order_id,
    shells_granted,
    price_amount_micros,
    currency_code,
    status,
    raw_receipt
  )
  VALUES (
    p_user_id,
    COALESCE(NULLIF(BTRIM(p_provider), ''), 'google_play'),
    p_product_id,
    v_clean_token,
    NULLIF(BTRIM(COALESCE(p_order_id, '')), ''),
    p_shells,
    p_price_amount_micros,
    NULLIF(BTRIM(COALESCE(p_currency_code, '')), ''),
    'completed',
    p_raw_receipt
  )
  ON CONFLICT (purchase_token) DO NOTHING
  RETURNING id INTO v_purchase_id;

  IF v_purchase_id IS NULL THEN
    SELECT COALESCE(tokens, 0) INTO v_tokens
    FROM public.user_wallets
    WHERE user_id = p_user_id;

    RETURN jsonb_build_object(
      'ok', TRUE,
      'already_credited', TRUE,
      'shells_added', 0,
      'tokens', COALESCE(v_tokens, 0)
    );
  END IF;

  UPDATE public.user_wallets
  SET tokens = COALESCE(tokens, 0) + p_shells
  WHERE user_id = p_user_id
  RETURNING tokens INTO v_tokens;

  RETURN jsonb_build_object(
    'ok', TRUE,
    'already_credited', FALSE,
    'shells_added', p_shells,
    'tokens', COALESCE(v_tokens, 0)
  );
END;
$$;

REVOKE ALL ON FUNCTION public.credit_purchased_shells(
  UUID, TEXT, TEXT, TEXT, TEXT, INTEGER, BIGINT, TEXT, JSONB
) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.credit_purchased_shells(
  UUID, TEXT, TEXT, TEXT, TEXT, INTEGER, BIGINT, TEXT, JSONB
) TO service_role;

-- 4) 서버(service_role) 전용 환불/취소 조개 회수 RPC
CREATE OR REPLACE FUNCTION public.revoke_purchased_shells(
  p_purchase_token TEXT,
  p_status TEXT DEFAULT 'revoked'
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_row public.shell_purchases%ROWTYPE;
  v_tokens INTEGER := 0;
  v_clean_token TEXT := BTRIM(COALESCE(p_purchase_token, ''));
  v_target_status TEXT := CASE WHEN p_status IN ('refunded', 'revoked') THEN p_status ELSE 'revoked' END;
BEGIN
  IF v_clean_token = '' THEN
    RAISE EXCEPTION 'p_purchase_token is required';
  END IF;

  SELECT *
  INTO v_row
  FROM public.shell_purchases
  WHERE purchase_token = v_clean_token
    AND status = 'completed'
  FOR UPDATE;

  IF NOT FOUND THEN
    RETURN jsonb_build_object('ok', FALSE, 'message', 'No completed purchase found for token');
  END IF;

  UPDATE public.shell_purchases
  SET status = v_target_status
  WHERE id = v_row.id;

  UPDATE public.user_wallets
  SET tokens = GREATEST(0, COALESCE(tokens, 0) - v_row.shells_granted)
  WHERE user_id = v_row.user_id
  RETURNING tokens INTO v_tokens;

  RETURN jsonb_build_object(
    'ok', TRUE,
    'status', v_target_status,
    'shells_revoked', v_row.shells_granted,
    'tokens', COALESCE(v_tokens, 0)
  );
END;
$$;

REVOKE ALL ON FUNCTION public.revoke_purchased_shells(TEXT, TEXT) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.revoke_purchased_shells(TEXT, TEXT) TO service_role;
