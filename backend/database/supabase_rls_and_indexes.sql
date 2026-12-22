-- =============================================================================
-- Arogya AI — Supabase PostgreSQL Row Level Security (RLS) & Performance Indexes
-- Run this safely in Supabase Dashboard -> SQL Editor.
-- Idempotent & non-destructive: NEVER drops tables or deletes existing data.
--
-- Architecture note:
--   All privileged reads/writes go exclusively through the Render Flask backend
--   using the server-side DATABASE_URL connection (postgres role bypasses RLS).
--   Enabling RLS with NO policies for `anon` / `authenticated` locks down
--   Supabase's public PostgREST API so private user/chat/OTP/admin tables can
--   NEVER be exposed even if someone discovers the project URL or anon key.
-- =============================================================================

-- 1. Enable RLS on all PRIVATE tables (deny-by-default for PostgREST anon/authenticated)
ALTER TABLE IF EXISTS public.users                  ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.admins                 ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.user_sessions          ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.otp_verifications      ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.password_reset_tokens  ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.chat_sessions          ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.chat_messages          ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.user_feedback          ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.admin_activity_logs    ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.disease_search_logs    ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.ai_telemetry_logs      ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.usage_daily_stats      ENABLE ROW LEVEL SECURITY;

-- Explicitly revoke direct PostgREST privileges on sensitive tables from anon & authenticated
DO $$
DECLARE
  tbl text;
BEGIN
  FOREACH tbl IN ARRAY ARRAY[
    'users', 'admins', 'user_sessions', 'otp_verifications',
    'password_reset_tokens', 'chat_sessions', 'chat_messages',
    'user_feedback', 'admin_activity_logs', 'disease_search_logs',
    'ai_telemetry_logs', 'usage_daily_stats'
  ]
  LOOP
    IF EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = tbl) THEN
      EXECUTE format('REVOKE ALL ON TABLE public.%I FROM anon, authenticated', tbl);
    END IF;
  END LOOP;
END $$;

-- 2. Enable RLS on PUBLIC health knowledge catalog tables (read-only policies)
ALTER TABLE IF EXISTS public.languages              ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.sources                ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.diseases               ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.disease_translations   ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.symptoms               ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.prevention             ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.warning_signs          ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.disease_sources        ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.faqs                   ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS public.health_info            ENABLE ROW LEVEL SECURITY;

-- Read-only policies for public awareness tables (no INSERT/UPDATE/DELETE for anon/authenticated)
DO $$
DECLARE
  tbl text;
BEGIN
  FOREACH tbl IN ARRAY ARRAY[
    'languages', 'sources', 'diseases', 'disease_translations',
    'symptoms', 'prevention', 'warning_signs', 'disease_sources',
    'faqs', 'health_info'
  ]
  LOOP
    IF EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = tbl) THEN
      EXECUTE format('DROP POLICY IF EXISTS public_read_%I ON public.%I', tbl, tbl);
      EXECUTE format('CREATE POLICY public_read_%I ON public.%I FOR SELECT TO anon, authenticated USING (true)', tbl, tbl);
      EXECUTE format('REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLE public.%I FROM anon, authenticated', tbl);
    END IF;
  END LOOP;
END $$;

-- 3. Composite performance indexes (non-destructive)
CREATE INDEX IF NOT EXISTS ix_chat_sessions_user_updated     ON public.chat_sessions (user_id, updated_at DESC);
CREATE INDEX IF NOT EXISTS ix_chat_messages_session_created  ON public.chat_messages (session_pk, created_at);
CREATE INDEX IF NOT EXISTS ix_chat_messages_role_created     ON public.chat_messages (role, created_at);
CREATE INDEX IF NOT EXISTS ix_ai_telemetry_provider_status   ON public.ai_telemetry_logs (provider_attempted, status, created_at);
CREATE INDEX IF NOT EXISTS ix_disease_search_name_created    ON public.disease_search_logs (disease_name, created_at);
CREATE INDEX IF NOT EXISTS ix_admin_logs_action_created      ON public.admin_activity_logs (action, created_at DESC);
CREATE INDEX IF NOT EXISTS ix_user_sessions_user_revoked     ON public.user_sessions (user_id, revoked);
