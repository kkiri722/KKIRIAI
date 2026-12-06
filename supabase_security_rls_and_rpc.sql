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

-- 3) 구형 로그인 일일 보상 RPC(claim_daily_shell_reward) 폐기 및 제거
--    (현재는 supabase_billing_schema.sql의 sync_studio_wallet + reward_daily_analysis_shell 사용)
DROP FUNCTION IF EXISTS public.claim_daily_shell_reward(TEXT, TEXT, TEXT);
DROP FUNCTION IF EXISTS public.claim_daily_shell_reward();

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
