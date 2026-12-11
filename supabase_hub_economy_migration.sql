-- =====================================================================
-- KKIRI AI <-> KKIRI the plug 통합 일일 패스 · 미션 조개 스키마 및 기존 유저 이관
-- 100% 멱등(Idempotent) SQL: 이미 total_kkiri 마이그레이션(001/002)을 실행한 DB에서도
-- 안전하게 재실행되며, 기존 user_wallets 보유 조개를 hub_mission_wallets(최대 20 Cap)로 이관합니다.
-- =====================================================================

-- 1) 일일 패스 테이블 (자정 KST 기준 리셋)
CREATE TABLE IF NOT EXISTS public.hub_daily_passes (
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  pass_date DATE NOT NULL DEFAULT (timezone('Asia/Seoul', now()))::date,
  single_used INTEGER NOT NULL DEFAULT 0,
  master_used INTEGER NOT NULL DEFAULT 0,
  master_bonus INTEGER NOT NULL DEFAULT 0,
  deep_coach_used INTEGER NOT NULL DEFAULT 0,
  title_used INTEGER NOT NULL DEFAULT 0,
  cover_used INTEGER NOT NULL DEFAULT 0,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (user_id, pass_date)
);

ALTER TABLE public.hub_daily_passes
  ADD COLUMN IF NOT EXISTS single_used INTEGER NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS master_used INTEGER NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS master_bonus INTEGER NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS deep_coach_used INTEGER NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS title_used INTEGER NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS cover_used INTEGER NOT NULL DEFAULT 0;

ALTER TABLE public.hub_daily_passes ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "hub_daily_passes_select_own" ON public.hub_daily_passes;
CREATE POLICY "hub_daily_passes_select_own"
  ON public.hub_daily_passes FOR SELECT
  USING (auth.uid() = user_id);

-- 2) 미션 조개 지갑 (최대 보유 20개 하드 캡 · 지급일 기준 30일 순차 소멸)
CREATE TABLE IF NOT EXISTS public.hub_mission_wallets (
  user_id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  tokens INTEGER NOT NULL DEFAULT 0 CHECK (tokens >= 0 AND tokens <= 20),
  last_activity_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE public.hub_mission_wallets
  DROP CONSTRAINT IF EXISTS hub_mission_wallets_tokens_check;
ALTER TABLE public.hub_mission_wallets
  ADD CONSTRAINT hub_mission_wallets_tokens_check CHECK (tokens >= 0 AND tokens <= 20);

ALTER TABLE public.hub_mission_wallets ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "hub_mission_wallets_select_own" ON public.hub_mission_wallets;
CREATE POLICY "hub_mission_wallets_select_own"
  ON public.hub_mission_wallets FOR SELECT
  USING (auth.uid() = user_id);

-- 3) 미션 조개 FIFO 로트 원장
CREATE TABLE IF NOT EXISTS public.hub_mission_shell_lots (
  id BIGSERIAL PRIMARY KEY,
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  amount INTEGER NOT NULL CHECK (amount > 0),
  remaining INTEGER NOT NULL CHECK (remaining >= 0),
  source TEXT NOT NULL,
  earned_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  expires_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_hub_shell_lots_user_exp
  ON public.hub_mission_shell_lots (user_id, expires_at);

ALTER TABLE public.hub_mission_shell_lots ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "hub_mission_shell_lots_own_select" ON public.hub_mission_shell_lots;
CREATE POLICY "hub_mission_shell_lots_own_select"
  ON public.hub_mission_shell_lots FOR SELECT
  USING (auth.uid() = user_id);

-- 4) 연속 출석 스트릭 테이블
CREATE TABLE IF NOT EXISTS public.hub_attendance_streaks (
  user_id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  current_streak INTEGER NOT NULL DEFAULT 0,
  longest_streak INTEGER NOT NULL DEFAULT 0,
  last_attend_date DATE,
  freeze_count INTEGER NOT NULL DEFAULT 0,
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE public.hub_attendance_streaks ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "hub_attendance_streaks_select_own" ON public.hub_attendance_streaks;
CREATE POLICY "hub_attendance_streaks_select_own"
  ON public.hub_attendance_streaks FOR SELECT
  USING (auth.uid() = user_id);

-- 5) 오늘의 미션 달성 원장
CREATE TABLE IF NOT EXISTS public.hub_daily_missions (
  user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
  mission_date DATE NOT NULL DEFAULT (timezone('Asia/Seoul', now()))::date,
  mission_key TEXT NOT NULL,
  reward_shells INTEGER NOT NULL DEFAULT 0,
  reward_master_bonus INTEGER NOT NULL DEFAULT 0,
  completed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  PRIMARY KEY (user_id, mission_date, mission_key)
);

CREATE INDEX IF NOT EXISTS idx_hub_daily_missions_user_date
  ON public.hub_daily_missions (user_id, mission_date);

ALTER TABLE public.hub_daily_missions ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "hub_daily_missions_select_own" ON public.hub_daily_missions;
CREATE POLICY "hub_daily_missions_select_own"
  ON public.hub_daily_missions FOR SELECT
  USING (auth.uid() = user_id);

-- 6) 기존 KKIRI AI 유저(user_wallets) -> hub_mission_wallets 1회 안전 이관 (최대 20개 Cap · 30일 만료)
-- 이미 legacy_wallet_migration 로트를 받은 유저는 건드리지 않으며,
-- 이미 hub_mission_wallets가 있는 유저라도 이관 전이라면 20개 Cap 내 잔여 한도만큼 1회 합산 이관합니다.
DO $$
DECLARE
  rec RECORD;
  v_cur INTEGER;
  v_grant INTEGER;
BEGIN
  IF to_regclass('public.user_wallets') IS NULL THEN
    RETURN;
  END IF;

  FOR rec IN
    SELECT uw.user_id, GREATEST(0, COALESCE(uw.tokens, 0))::INTEGER AS legacy_tokens
    FROM public.user_wallets uw
    WHERE NOT EXISTS (
      SELECT 1 FROM public.hub_mission_shell_lots hl
      WHERE hl.user_id = uw.user_id AND hl.source = 'legacy_wallet_migration'
    )
  LOOP
    INSERT INTO public.hub_mission_wallets (user_id, tokens, last_activity_at, updated_at)
    VALUES (rec.user_id, 0, NOW(), NOW())
    ON CONFLICT (user_id) DO NOTHING;

    SELECT tokens INTO v_cur FROM public.hub_mission_wallets WHERE user_id = rec.user_id;
    v_grant := LEAST(GREATEST(0, 20 - COALESCE(v_cur, 0)), rec.legacy_tokens);

    IF v_grant > 0 THEN
      UPDATE public.hub_mission_wallets
      SET tokens = LEAST(20, COALESCE(v_cur, 0) + v_grant),
          updated_at = NOW()
      WHERE user_id = rec.user_id;

      INSERT INTO public.hub_mission_shell_lots (user_id, amount, remaining, source, earned_at, expires_at)
      VALUES (rec.user_id, v_grant, v_grant, 'legacy_wallet_migration', NOW(), NOW() + INTERVAL '30 days');
    END IF;
  END LOOP;
END $$;
