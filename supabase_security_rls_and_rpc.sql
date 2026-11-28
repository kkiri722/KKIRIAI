-- =====================================================================
-- KKIRI AI Supabase 보안 강화 SQL (Supabase SQL Editor에서 1회 실행)
-- =====================================================================
-- 1) 모든 사용자 테이블에 RLS(Row Level Security) 활성화
ALTER TABLE public.user_wallets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.attendance_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.analysis_history ENABLE ROW LEVEL SECURITY;

-- 2) 본인 데이터만 조회/입력 가능하도록 정책 설정
DROP POLICY IF EXISTS "wallets_select_own" ON public.user_wallets;
CREATE POLICY "wallets_select_own"
  ON public.user_wallets FOR SELECT
  USING (auth.uid() = user_id);

-- 중요: 클라이언트에서 tokens 값을 임의로 수정(치트)하지 못하도록 직접 UPDATE 정책 제거
DROP POLICY IF EXISTS "wallets_update_own" ON public.user_wallets;
DROP POLICY IF EXISTS "Enable update for users based on user_id" ON public.user_wallets;

DROP POLICY IF EXISTS "attendance_select_own" ON public.attendance_logs;
CREATE POLICY "attendance_select_own"
  ON public.attendance_logs FOR SELECT
  USING (auth.uid() = user_id);

DROP POLICY IF EXISTS "history_all_own" ON public.analysis_history;
CREATE POLICY "history_all_own"
  ON public.analysis_history FOR ALL
  USING (auth.uid() = user_id)
  WITH CHECK (auth.uid() = user_id);

-- 3) 서버(DB) 측에서 안전하게 하루 1회 🐚 조개 +1을 지급하는 SECURITY DEFINER 함수
--    (날짜는 클라이언트 입력을 믿지 않고 서버 KST 시간 기준으로 고정)
CREATE OR REPLACE FUNCTION public.claim_daily_shell_reward(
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
  v_today TEXT := TO_CHAR((NOW() AT TIME ZONE 'Asia/Seoul'), 'YYYY-MM-DD');
  v_ym TEXT := TO_CHAR((NOW() AT TIME ZONE 'Asia/Seoul'), 'YYYY-MM');
  v_already BOOLEAN := FALSE;
  v_is_new BOOLEAN := FALSE;
  v_tokens INTEGER := 0;
  v_awarded BOOLEAN := FALSE;
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'Not authenticated';
  END IF;

  SELECT NOT EXISTS (
    SELECT 1 FROM public.user_wallets WHERE user_id = v_uid
  ) INTO v_is_new;

  INSERT INTO public.user_wallets (user_id, email, display_name, provider, tokens)
  VALUES (v_uid, p_email, COALESCE(p_display_name, 'Producer'), COALESCE(p_provider, 'email'), 2)
  ON CONFLICT (user_id) DO NOTHING;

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
  ELSE
    SELECT COALESCE(tokens, 0) INTO v_tokens
    FROM public.user_wallets
    WHERE user_id = v_uid;
  END IF;

  -- 관리자 계정(436dus@gmail.com) 로그인 시 최소 100개 조개 보장
  IF v_email = '436dus@gmail.com' AND COALESCE(v_tokens, 0) < 100 THEN
    UPDATE public.user_wallets
    SET tokens = 100
    WHERE user_id = v_uid
    RETURNING tokens INTO v_tokens;
  END IF;

  RETURN jsonb_build_object('awarded', v_awarded, 'welcome_bonus', v_is_new, 'tokens', COALESCE(v_tokens, 0));
END;
$$;

REVOKE ALL ON FUNCTION public.claim_daily_shell_reward(TEXT, TEXT, TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.claim_daily_shell_reward(TEXT, TEXT, TEXT) TO authenticated;

-- 4) AI 앨범 커버 · 앨범 다중 분석 등 조개 차감 시 안전하게 🐚 조개 차감하는 함수
CREATE OR REPLACE FUNCTION public.consume_shells(p_cost INTEGER DEFAULT 3)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_uid UUID := auth.uid();
  v_tokens INTEGER := 0;
BEGIN
  IF v_uid IS NULL THEN
    RAISE EXCEPTION 'Not authenticated';
  END IF;
  IF p_cost IS NULL OR p_cost <= 0 THEN
    RAISE EXCEPTION 'Invalid cost';
  END IF;

  SELECT COALESCE(tokens, 0) INTO v_tokens
  FROM public.user_wallets
  WHERE user_id = v_uid
  FOR UPDATE;

  IF v_tokens < p_cost THEN
    RETURN jsonb_build_object('ok', FALSE, 'tokens', v_tokens, 'message', '조개가 부족합니다.');
  END IF;

  UPDATE public.user_wallets
  SET tokens = v_tokens - p_cost
  WHERE user_id = v_uid
  RETURNING tokens INTO v_tokens;

  RETURN jsonb_build_object('ok', TRUE, 'tokens', v_tokens);
END;
$$;

REVOKE ALL ON FUNCTION public.consume_shells(INTEGER) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.consume_shells(INTEGER) TO authenticated;

-- 5) 이미 가입된 관리자 계정(436dus@gmail.com) 즉시 100개 충전
UPDATE public.user_wallets
SET tokens = GREATEST(COALESCE(tokens, 0), 100)
WHERE LOWER(email) = '436dus@gmail.com';
