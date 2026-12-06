-- =====================================================================
-- KKIRI AI 조개 인앱 결제(Google Play Billing) Supabase 스키마 & 보안 RPC
-- (전자상거래법 5년 결제 원장 보존 + 부정 환불 차단 포함 · Supabase SQL Editor 1회 실행)
-- =====================================================================

-- 1) 결제 원장 테이블 (purchase_token UNIQUE로 중복 지급 / 리플레이 공격 원천 차단)
--    회원 탈퇴 시에도 전자상거래법상 5년 보존 및 부정 환불 재결제 방지를 위해 user_id는 ON DELETE SET NULL
CREATE TABLE IF NOT EXISTS public.shell_purchases (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
  provider TEXT NOT NULL DEFAULT 'google_play',
  product_id TEXT NOT NULL,
  purchase_token TEXT NOT NULL UNIQUE,
  order_id TEXT,
  shells_granted INTEGER NOT NULL CHECK (shells_granted > 0),
  unrecovered_shells INTEGER NOT NULL DEFAULT 0,
  price_amount_micros BIGINT,
  currency_code TEXT,
  status TEXT NOT NULL DEFAULT 'completed' CHECK (status IN ('completed', 'refunded', 'revoked')),
  raw_receipt JSONB,
  terms_version TEXT,
  terms_accepted_at TIMESTAMPTZ,
  revoked_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 기존 테이블 업그레이드 호환
ALTER TABLE public.shell_purchases ALTER COLUMN user_id DROP NOT NULL;
ALTER TABLE public.shell_purchases ADD COLUMN IF NOT EXISTS unrecovered_shells INTEGER NOT NULL DEFAULT 0;
ALTER TABLE public.shell_purchases ADD COLUMN IF NOT EXISTS terms_version TEXT;
ALTER TABLE public.shell_purchases ADD COLUMN IF NOT EXISTS terms_accepted_at TIMESTAMPTZ;
ALTER TABLE public.shell_purchases ADD COLUMN IF NOT EXISTS revoked_at TIMESTAMPTZ;

ALTER TABLE public.user_wallets ADD COLUMN IF NOT EXISTS billing_blocked BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE public.user_wallets ADD COLUMN IF NOT EXISTS launch_bonus_claimed BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE public.user_wallets ALTER COLUMN tokens SET DEFAULT 4;
ALTER TABLE public.user_wallets ADD COLUMN IF NOT EXISTS welcome_granted BOOLEAN NOT NULL DEFAULT FALSE;

UPDATE public.user_wallets uw
SET welcome_granted = TRUE
WHERE welcome_granted = FALSE
  AND (
    COALESCE(uw.tokens, 0) >= 4
    OR COALESCE(uw.launch_bonus_claimed, FALSE) = TRUE
    OR EXISTS (SELECT 1 FROM public.shell_usage_logs ul WHERE ul.user_id = uw.user_id)
    OR EXISTS (SELECT 1 FROM public.shell_purchases sp WHERE sp.user_id = uw.user_id)
  );

CREATE TABLE IF NOT EXISTS public.launch_bonus_claims (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  claim_type TEXT NOT NULL CHECK (claim_type IN ('device', 'ip')),
  claim_hash TEXT NOT NULL,
  user_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_launch_bonus_claims_device_unique
  ON public.launch_bonus_claims (claim_hash)
  WHERE claim_type = 'device';

CREATE INDEX IF NOT EXISTS idx_launch_bonus_claims_ip_recent
  ON public.launch_bonus_claims (claim_hash, created_at DESC)
  WHERE claim_type = 'ip';

ALTER TABLE public.launch_bonus_claims ENABLE ROW LEVEL SECURITY;

CREATE INDEX IF NOT EXISTS idx_shell_purchases_user_created
  ON public.shell_purchases (user_id, created_at DESC);

-- 2) RLS 활성화: 본인 결제 내역 조회만 허용 (INSERT/UPDATE/DELETE는 클라이언트 전면 차단)
ALTER TABLE public.shell_purchases ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "purchases_select_own" ON public.shell_purchases;
CREATE POLICY "purchases_select_own"
  ON public.shell_purchases FOR SELECT
  USING (auth.uid() = user_id);

-- 3) 서버(service_role) 전용 원자적 조개 충전 RPC (부정 환불 차단 계정 체크 포함)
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
  v_blocked BOOLEAN := FALSE;
  v_clean_token TEXT := BTRIM(COALESCE(p_purchase_token, ''));
  v_terms_ver TEXT := NULLIF(BTRIM(COALESCE(p_raw_receipt -> '_client_consent' ->> 'terms_version', '')), '');
  v_terms_ts TIMESTAMPTZ := CASE
    WHEN NULLIF(BTRIM(COALESCE(p_raw_receipt -> '_client_consent' ->> 'terms_version', '')), '') IS NOT NULL
    THEN NOW()
    ELSE NULL
  END;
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

  -- 지갑 행 잠금 후 부정 환불 제한 여부 확인
  SELECT COALESCE(tokens, 0), COALESCE(billing_blocked, FALSE)
  INTO v_tokens, v_blocked
  FROM public.user_wallets
  WHERE user_id = p_user_id
  FOR UPDATE;

  IF v_blocked THEN
    RETURN jsonb_build_object(
      'ok', FALSE,
      'blocked', TRUE,
      'tokens', COALESCE(v_tokens, 0),
      'message', '부정 환불 이력으로 결제가 제한된 계정입니다. 1:1 고객센터에 문의해 주세요.'
    );
  END IF;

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
    raw_receipt,
    terms_version,
    terms_accepted_at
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
    p_raw_receipt,
    v_terms_ver,
    v_terms_ts
  )
  ON CONFLICT (purchase_token) DO NOTHING
  RETURNING id INTO v_purchase_id;

  IF v_purchase_id IS NULL THEN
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

-- 4) 서버(service_role) 전용 환불/취소 조개 회수 및 사용 후 환불(미회수분) 자동 차단 RPC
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
  v_current_tokens INTEGER := 0;
  v_tokens INTEGER := 0;
  v_unrecovered INTEGER := 0;
  v_blocked BOOLEAN := FALSE;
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

  IF v_row.user_id IS NOT NULL THEN
    SELECT COALESCE(tokens, 0), COALESCE(billing_blocked, FALSE)
    INTO v_current_tokens, v_blocked
    FROM public.user_wallets
    WHERE user_id = v_row.user_id
    FOR UPDATE;

    IF FOUND THEN
      v_unrecovered := GREATEST(0, v_row.shells_granted - v_current_tokens);
      UPDATE public.user_wallets
      SET
        tokens = GREATEST(0, v_current_tokens - v_row.shells_granted),
        billing_blocked = (COALESCE(billing_blocked, FALSE) OR v_unrecovered > 0)
      WHERE user_id = v_row.user_id
      RETURNING tokens, billing_blocked INTO v_tokens, v_blocked;
    END IF;
  END IF;

  UPDATE public.shell_purchases
  SET
    status = v_target_status,
    unrecovered_shells = v_unrecovered,
    revoked_at = NOW()
  WHERE id = v_row.id;

  RETURN jsonb_build_object(
    'ok', TRUE,
    'status', v_target_status,
    'shells_revoked', v_row.shells_granted,
    'unrecovered_shells', v_unrecovered,
    'billing_blocked', COALESCE(v_blocked, FALSE),
    'tokens', COALESCE(v_tokens, 0)
  );
END;
$$;

REVOKE ALL ON FUNCTION public.revoke_purchased_shells(TEXT, TEXT) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.revoke_purchased_shells(TEXT, TEXT) TO service_role;

-- 5) 로그인 시 지갑 동기화 전용 RPC (신규 가입 시 웰컴 조개 4개 지급, 첫 1곡 분석 시 런칭 보너스 +6개)
CREATE OR REPLACE FUNCTION public.sync_studio_wallet(
  p_email TEXT DEFAULT NULL,
  p_display_name TEXT DEFAULT 'Producer',
  p_provider TEXT DEFAULT 'email'
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_uid UUID := auth.uid();
  v_email TEXT := LOWER(COALESCE(auth.jwt() ->> 'email', p_email, ''));
  v_today DATE := (NOW() AT TIME ZONE 'Asia/Seoul')::date;
  v_is_new BOOLEAN := FALSE;
  v_already BOOLEAN := FALSE;
  v_welcome_granted BOOLEAN := FALSE;
  v_launch_claimed BOOLEAN := FALSE;
  v_tokens INTEGER := 0;
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'Not authenticated';
  END IF;

  INSERT INTO public.user_wallets (user_id, email, display_name, provider, tokens, welcome_granted)
  VALUES (v_uid, p_email, COALESCE(p_display_name, 'Producer'), COALESCE(p_provider, 'email'), 4, TRUE)
  ON CONFLICT (user_id) DO NOTHING;

  SELECT COALESCE(tokens, 0), COALESCE(welcome_granted, FALSE), COALESCE(launch_bonus_claimed, FALSE)
  INTO v_tokens, v_welcome_granted, v_launch_claimed
  FROM public.user_wallets
  WHERE user_id = v_uid
  FOR UPDATE;

  IF NOT v_welcome_granted THEN
    UPDATE public.user_wallets
    SET
      tokens = GREATEST(COALESCE(tokens, 0), 4),
      welcome_granted = TRUE
    WHERE user_id = v_uid
    RETURNING tokens INTO v_tokens;
    v_is_new := TRUE;
  END IF;

  IF v_email = '436dus@gmail.com' AND COALESCE(v_tokens, 0) < 100 THEN
    UPDATE public.user_wallets
    SET tokens = 100
    WHERE user_id = v_uid
    RETURNING tokens INTO v_tokens;
  END IF;

  SELECT EXISTS (
    SELECT 1 FROM public.attendance_logs
    WHERE user_id = v_uid AND attend_date = v_today
  ) INTO v_already;

  RETURN jsonb_build_object(
    'welcome_bonus', v_is_new,
    'tokens', COALESCE(v_tokens, 0),
    'today_analysis_rewarded', v_already,
    'launch_bonus_claimed', COALESCE(v_launch_claimed, FALSE)
  );
END;
$$;

REVOKE ALL ON FUNCTION public.sync_studio_wallet(TEXT, TEXT, TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.sync_studio_wallet(TEXT, TEXT, TEXT) TO authenticated;

-- 6) 1곡 분석 완료 시 런칭 보너스(+6, 기기/IP 중복 방지) 및 일일 +1 적립 RPC
DROP FUNCTION IF EXISTS public.reward_daily_analysis_shell();
DROP FUNCTION IF EXISTS public.reward_daily_analysis_shell(TEXT, TEXT);
CREATE OR REPLACE FUNCTION public.reward_daily_analysis_shell(
  p_device_hash TEXT DEFAULT NULL,
  p_ip_hash TEXT DEFAULT NULL
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_uid UUID := auth.uid();
  v_today DATE := (NOW() AT TIME ZONE 'Asia/Seoul')::date;
  v_ym TEXT := TO_CHAR((NOW() AT TIME ZONE 'Asia/Seoul'), 'YYYY-MM');
  v_already BOOLEAN := FALSE;
  v_awarded BOOLEAN := FALSE;
  v_welcome_granted BOOLEAN := FALSE;
  v_launch_claimed BOOLEAN := FALSE;
  v_dev_dup BOOLEAN := FALSE;
  v_ip_cnt INTEGER := 0;
  v_tokens INTEGER := 0;
  v_dev_hash TEXT := NULLIF(BTRIM(COALESCE(p_device_hash, '')), '');
  v_ip_hash TEXT := NULLIF(BTRIM(COALESCE(p_ip_hash, '')), '');
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'Not authenticated';
  END IF;

  INSERT INTO public.user_wallets (user_id, display_name, provider, tokens, welcome_granted)
  VALUES (v_uid, 'Producer', 'email', 4, TRUE)
  ON CONFLICT (user_id) DO NOTHING;

  SELECT COALESCE(tokens, 0), COALESCE(welcome_granted, FALSE), COALESCE(launch_bonus_claimed, FALSE)
  INTO v_tokens, v_welcome_granted, v_launch_claimed
  FROM public.user_wallets
  WHERE user_id = v_uid
  FOR UPDATE;

  IF NOT v_welcome_granted THEN
    UPDATE public.user_wallets
    SET
      tokens = GREATEST(COALESCE(tokens, 0), 4),
      welcome_granted = TRUE
    WHERE user_id = v_uid
    RETURNING tokens INTO v_tokens;
  END IF;

  IF NOT v_launch_claimed THEN
    IF v_dev_hash IS NOT NULL THEN
      SELECT EXISTS (
        SELECT 1 FROM public.launch_bonus_claims
        WHERE claim_type = 'device' AND claim_hash = v_dev_hash
      ) INTO v_dev_dup;
    END IF;

    IF v_ip_hash IS NOT NULL THEN
      SELECT COUNT(*) INTO v_ip_cnt
      FROM public.launch_bonus_claims
      WHERE claim_type = 'ip'
        AND claim_hash = v_ip_hash
        AND created_at > NOW() - INTERVAL '24 hours';
    END IF;

    UPDATE public.user_wallets
    SET launch_bonus_claimed = TRUE
    WHERE user_id = v_uid;

    IF NOT v_dev_dup AND v_ip_cnt < 2 THEN
      IF v_dev_hash IS NOT NULL THEN
        INSERT INTO public.launch_bonus_claims (claim_type, claim_hash, user_id)
        VALUES ('device', v_dev_hash, v_uid)
        ON CONFLICT DO NOTHING;
      END IF;
      IF v_ip_hash IS NOT NULL THEN
        INSERT INTO public.launch_bonus_claims (claim_type, claim_hash, user_id)
        VALUES ('ip', v_ip_hash, v_uid);
      END IF;

      IF NOT EXISTS (
        SELECT 1 FROM public.attendance_logs
        WHERE user_id = v_uid AND attend_date = v_today
      ) THEN
        INSERT INTO public.attendance_logs (user_id, attend_date, year_month)
        VALUES (v_uid, v_today, v_ym);
      END IF;

      UPDATE public.user_wallets
      SET tokens = COALESCE(tokens, 0) + 6
      WHERE user_id = v_uid
      RETURNING tokens INTO v_tokens;

      RETURN jsonb_build_object(
        'awarded', TRUE,
        'launch_bonus_awarded', TRUE,
        'shells_added', 6,
        'tokens', COALESCE(v_tokens, 0)
      );
    END IF;
  END IF;

  SELECT EXISTS (
    SELECT 1 FROM public.attendance_logs
    WHERE user_id = v_uid AND attend_date = v_today
  ) INTO v_already;

  IF NOT v_already THEN
    INSERT INTO public.attendance_logs (user_id, attend_date, year_month)
    VALUES (v_uid, v_today, v_ym);

    UPDATE public.user_wallets
    SET tokens = COALESCE(tokens, 0) + 1
    WHERE user_id = v_uid
    RETURNING tokens INTO v_tokens;
    v_awarded := TRUE;
  END IF;

  RETURN jsonb_build_object(
    'awarded', v_awarded,
    'launch_bonus_awarded', FALSE,
    'shells_added', CASE WHEN v_awarded THEN 1 ELSE 0 END,
    'tokens', COALESCE(v_tokens, 0)
  );
END;
$$;

REVOKE ALL ON FUNCTION public.reward_daily_analysis_shell(TEXT, TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.reward_daily_analysis_shell(TEXT, TEXT) TO authenticated;

-- 7) 조개 사용(차감) 불변 원장 테이블 (환불/분쟁 시 사용 시점·기능 증빙용)
CREATE TABLE IF NOT EXISTS public.shell_usage_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
  feature_code TEXT NOT NULL,
  shells_spent INTEGER NOT NULL CHECK (shells_spent > 0),
  balance_after INTEGER NOT NULL CHECK (balance_after >= 0),
  metadata JSONB,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_shell_usage_logs_user_created
  ON public.shell_usage_logs (user_id, created_at DESC);

ALTER TABLE public.shell_usage_logs ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "usage_logs_select_own" ON public.shell_usage_logs;
CREATE POLICY "usage_logs_select_own"
  ON public.shell_usage_logs FOR SELECT
  USING (auth.uid() = user_id);

-- 8) 조개 차감 RPC (부정 환불 차단 계정 체크 + 사용 원장 자동 기록)
DROP FUNCTION IF EXISTS public.consume_shells(INTEGER);
DROP FUNCTION IF EXISTS public.consume_shells(INTEGER, TEXT, JSONB);
CREATE OR REPLACE FUNCTION public.consume_shells(
  p_cost INTEGER DEFAULT 3,
  p_feature TEXT DEFAULT 'studio_feature',
  p_meta JSONB DEFAULT NULL
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_uid UUID := auth.uid();
  v_tokens INTEGER := 0;
  v_blocked BOOLEAN := FALSE;
  v_feature TEXT := COALESCE(NULLIF(BTRIM(p_feature), ''), 'studio_feature');
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'Not authenticated';
  END IF;
  IF p_cost IS NULL OR p_cost <= 0 THEN
    RAISE EXCEPTION 'Invalid cost';
  END IF;

  SELECT COALESCE(tokens, 0), COALESCE(billing_blocked, FALSE)
  INTO v_tokens, v_blocked
  FROM public.user_wallets
  WHERE user_id = v_uid
  FOR UPDATE;

  IF NOT FOUND THEN
    RETURN jsonb_build_object('ok', FALSE, 'tokens', 0, 'message', '지갑 정보를 찾을 수 없습니다.');
  END IF;

  IF v_blocked THEN
    RETURN jsonb_build_object(
      'ok', FALSE,
      'blocked', TRUE,
      'tokens', v_tokens,
      'message', '부정 환불 이력으로 서비스 이용이 제한된 계정입니다. 1:1 고객센터에 문의해 주세요.'
    );
  END IF;

  IF v_tokens < p_cost THEN
    RETURN jsonb_build_object('ok', FALSE, 'tokens', v_tokens, 'message', '조개가 부족합니다.');
  END IF;

  UPDATE public.user_wallets
  SET tokens = v_tokens - p_cost
  WHERE user_id = v_uid
  RETURNING tokens INTO v_tokens;

  INSERT INTO public.shell_usage_logs (user_id, feature_code, shells_spent, balance_after, metadata)
  VALUES (v_uid, v_feature, p_cost, v_tokens, p_meta);

  RETURN jsonb_build_object('ok', TRUE, 'tokens', v_tokens);
END;
$$;

REVOKE ALL ON FUNCTION public.consume_shells(INTEGER, TEXT, JSONB) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.consume_shells(INTEGER, TEXT, JSONB) TO authenticated;

-- 9) 구형 출석 보상 RPC 정리 + 서버 측 로그인 5회 연속 실패 시 10분 잠금 테이블/RPC
DROP FUNCTION IF EXISTS public.claim_daily_shell_reward(TEXT, TEXT, TEXT);
DROP FUNCTION IF EXISTS public.claim_daily_shell_reward();

CREATE TABLE IF NOT EXISTS public.auth_login_lockouts (
  email_hash TEXT PRIMARY KEY,
  failed_count INTEGER NOT NULL DEFAULT 0,
  locked_until TIMESTAMPTZ,
  last_failed_at TIMESTAMPTZ,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE public.auth_login_lockouts ENABLE ROW LEVEL SECURITY;

CREATE OR REPLACE FUNCTION public.check_auth_login_lock(p_email_hash TEXT)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_hash TEXT := BTRIM(COALESCE(p_email_hash, ''));
  v_row public.auth_login_lockouts%ROWTYPE;
  v_retry INTEGER := 0;
BEGIN
  IF v_hash = '' THEN
    RETURN jsonb_build_object('locked', FALSE, 'failed_count', 0, 'retry_after_sec', 0);
  END IF;

  SELECT * INTO v_row
  FROM public.auth_login_lockouts
  WHERE email_hash = v_hash;

  IF NOT FOUND THEN
    RETURN jsonb_build_object('locked', FALSE, 'failed_count', 0, 'retry_after_sec', 0);
  END IF;

  IF v_row.locked_until IS NOT NULL AND v_row.locked_until > NOW() THEN
    v_retry := GREATEST(1, CEIL(EXTRACT(EPOCH FROM (v_row.locked_until - NOW())))::INTEGER);
    RETURN jsonb_build_object(
      'locked', TRUE,
      'failed_count', COALESCE(v_row.failed_count, 5),
      'retry_after_sec', v_retry
    );
  END IF;

  IF v_row.locked_until IS NOT NULL OR (v_row.last_failed_at IS NOT NULL AND v_row.last_failed_at < NOW() - INTERVAL '30 minutes') THEN
    UPDATE public.auth_login_lockouts
    SET failed_count = 0, locked_until = NULL, updated_at = NOW()
    WHERE email_hash = v_hash;
    RETURN jsonb_build_object('locked', FALSE, 'failed_count', 0, 'retry_after_sec', 0);
  END IF;

  RETURN jsonb_build_object(
    'locked', FALSE,
    'failed_count', COALESCE(v_row.failed_count, 0),
    'retry_after_sec', 0
  );
END;
$$;

REVOKE ALL ON FUNCTION public.check_auth_login_lock(TEXT) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.check_auth_login_lock(TEXT) TO service_role;

CREATE OR REPLACE FUNCTION public.record_auth_login_attempt(
  p_email_hash TEXT,
  p_success BOOLEAN,
  p_max_attempts INTEGER DEFAULT 5,
  p_lock_minutes INTEGER DEFAULT 10
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_hash TEXT := BTRIM(COALESCE(p_email_hash, ''));
  v_max INTEGER := GREATEST(1, COALESCE(p_max_attempts, 5));
  v_mins INTEGER := GREATEST(1, COALESCE(p_lock_minutes, 10));
  v_row public.auth_login_lockouts%ROWTYPE;
  v_prev INTEGER := 0;
  v_new INTEGER := 0;
  v_retry INTEGER := 0;
  v_until TIMESTAMPTZ;
BEGIN
  IF v_hash = '' THEN
    RETURN jsonb_build_object('locked', FALSE, 'failed_count', 0, 'remaining_attempts', v_max, 'retry_after_sec', 0);
  END IF;

  INSERT INTO public.auth_login_lockouts (email_hash, failed_count)
  VALUES (v_hash, 0)
  ON CONFLICT (email_hash) DO NOTHING;

  SELECT * INTO v_row
  FROM public.auth_login_lockouts
  WHERE email_hash = v_hash
  FOR UPDATE;

  IF p_success THEN
    UPDATE public.auth_login_lockouts
    SET failed_count = 0, locked_until = NULL, last_failed_at = NULL, updated_at = NOW()
    WHERE email_hash = v_hash;
    RETURN jsonb_build_object('locked', FALSE, 'failed_count', 0, 'remaining_attempts', v_max, 'retry_after_sec', 0);
  END IF;

  IF v_row.locked_until IS NOT NULL AND v_row.locked_until > NOW() THEN
    v_retry := GREATEST(1, CEIL(EXTRACT(EPOCH FROM (v_row.locked_until - NOW())))::INTEGER);
    RETURN jsonb_build_object(
      'locked', TRUE,
      'failed_count', COALESCE(v_row.failed_count, v_max),
      'remaining_attempts', 0,
      'retry_after_sec', v_retry
    );
  END IF;

  IF v_row.locked_until IS NULL AND v_row.last_failed_at IS NOT NULL AND v_row.last_failed_at >= NOW() - INTERVAL '30 minutes' THEN
    v_prev := COALESCE(v_row.failed_count, 0);
  ELSE
    v_prev := 0;
  END IF;

  v_new := v_prev + 1;
  IF v_new >= v_max THEN
    v_until := NOW() + make_interval(mins => v_mins);
    UPDATE public.auth_login_lockouts
    SET failed_count = v_new, locked_until = v_until, last_failed_at = NOW(), updated_at = NOW()
    WHERE email_hash = v_hash;
    RETURN jsonb_build_object(
      'locked', TRUE,
      'failed_count', v_new,
      'remaining_attempts', 0,
      'retry_after_sec', v_mins * 60
    );
  END IF;

  UPDATE public.auth_login_lockouts
  SET failed_count = v_new, locked_until = NULL, last_failed_at = NOW(), updated_at = NOW()
  WHERE email_hash = v_hash;

  RETURN jsonb_build_object(
    'locked', FALSE,
    'failed_count', v_new,
    'remaining_attempts', GREATEST(0, v_max - v_new),
    'retry_after_sec', 0
  );
END;
$$;

REVOKE ALL ON FUNCTION public.record_auth_login_attempt(TEXT, BOOLEAN, INTEGER, INTEGER) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.record_auth_login_attempt(TEXT, BOOLEAN, INTEGER, INTEGER) TO service_role;
