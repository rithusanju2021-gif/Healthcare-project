-- =============================================================================
-- Arogya AI — Supabase Auth Profiles Migration, Triggers & Row Level Security
-- Run safely in Supabase Dashboard -> SQL Editor (idempotent & non-destructive).
--
-- Preserves ALL existing public.users (integer IDs), admins, chat_sessions,
-- chat_messages, user_feedback, and public health catalog data.
-- Links Supabase Auth users (auth.users UUID) cleanly to existing records.
-- =============================================================================

-- 1. Non-destructively link public.users to Supabase auth.users(id)
ALTER TABLE IF EXISTS public.users
  ADD COLUMN IF NOT EXISTS supabase_uid VARCHAR(36);

CREATE UNIQUE INDEX IF NOT EXISTS ix_users_supabase_uid
  ON public.users (supabase_uid)
  WHERE supabase_uid IS NOT NULL;

-- 2. Create public.profiles linked 1-to-1 with auth.users(id)
CREATE TABLE IF NOT EXISTS public.profiles (
  id                 UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
  legacy_user_id     INTEGER UNIQUE REFERENCES public.users(id) ON DELETE SET NULL,
  full_name          TEXT NOT NULL DEFAULT '',
  email              TEXT,
  phone              TEXT,
  preferred_language VARCHAR(10) NOT NULL DEFAULT 'en'
                     CHECK (preferred_language IN ('en', 'ta', 'hi', 'te', 'ml', 'kn')),
  role               VARCHAR(20) NOT NULL DEFAULT 'user'
                     CHECK (role IN ('user', 'admin')),
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Indexes & uniqueness constraints (allow NULL email for phone-only or NULL phone for email-only)
CREATE UNIQUE INDEX IF NOT EXISTS ix_profiles_email_lower
  ON public.profiles (lower(email))
  WHERE email IS NOT NULL AND email <> '';

CREATE UNIQUE INDEX IF NOT EXISTS ix_profiles_phone
  ON public.profiles (phone)
  WHERE phone IS NOT NULL AND phone <> '';

CREATE INDEX IF NOT EXISTS ix_profiles_role ON public.profiles (role);
CREATE INDEX IF NOT EXISTS ix_profiles_legacy_user_id ON public.profiles (legacy_user_id);

-- 3. Secure admin lookup helper (SECURITY DEFINER avoids RLS recursion)
CREATE OR REPLACE FUNCTION public.is_admin()
RETURNS BOOLEAN
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
  SELECT EXISTS (
    SELECT 1
    FROM public.profiles
    WHERE id = auth.uid()
      AND role = 'admin'
  );
$$;

REVOKE ALL ON FUNCTION public.is_admin() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.is_admin() TO authenticated;

-- 4. Secure trigger: auto-create profile on Supabase Auth signup
--    - NEVER overwrites existing profile records (ON CONFLICT DO NOTHING)
--    - NEVER resets existing user/admin roles
--    - NEVER trusts client-supplied metadata.role (always defaults to 'user')
CREATE OR REPLACE FUNCTION public.handle_new_auth_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_email     TEXT;
  v_phone     TEXT;
  v_name      TEXT;
  v_lang      VARCHAR(10);
  v_legacy_id INTEGER;
  v_role      VARCHAR(20) := 'user';
BEGIN
  v_email := NULLIF(lower(trim(COALESCE(NEW.email, ''))), '');
  v_phone := NULLIF(trim(COALESCE(NEW.phone, '')), '');
  v_name  := trim(COALESCE(
    NEW.raw_user_meta_data ->> 'full_name',
    NEW.raw_user_meta_data ->> 'name',
    ''
  ));
  v_lang  := lower(trim(COALESCE(NEW.raw_user_meta_data ->> 'preferred_language', 'en')));
  IF v_lang NOT IN ('en', 'ta', 'hi', 'te', 'ml', 'kn') THEN
    v_lang := 'en';
  END IF;

  -- Link to existing legacy public.users row ONLY via verified email or verified phone
  IF NEW.email_confirmed_at IS NOT NULL AND v_email IS NOT NULL THEN
    SELECT u.id, u.role
      INTO v_legacy_id, v_role
    FROM public.users u
    WHERE lower(u.email) = v_email
    LIMIT 1;
  END IF;

  IF v_legacy_id IS NULL AND NEW.phone_confirmed_at IS NOT NULL AND v_phone IS NOT NULL THEN
    SELECT u.id, u.role
      INTO v_legacy_id, v_role
    FROM public.users u
    WHERE u.phone_number = v_phone
    LIMIT 1;
  END IF;

  IF v_role NOT IN ('user', 'admin') OR v_legacy_id IS NULL THEN
    v_role := 'user';
  END IF;

  -- Safely populate profiles without overwriting existing records
  INSERT INTO public.profiles (
    id, legacy_user_id, full_name, email, phone, preferred_language, role, created_at, updated_at
  )
  VALUES (
    NEW.id, v_legacy_id, v_name, v_email, v_phone, v_lang, v_role, now(), now()
  )
  ON CONFLICT (id) DO NOTHING;

  -- Backfill supabase_uid on existing matched public.users row only if currently NULL
  IF v_legacy_id IS NOT NULL THEN
    UPDATE public.users
    SET supabase_uid = NEW.id::text
    WHERE id = v_legacy_id
      AND supabase_uid IS NULL;
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
  AFTER INSERT ON auth.users
  FOR EACH ROW
  EXECUTE FUNCTION public.handle_new_auth_user();

-- 5. Secure trigger: block client role/id/legacy_user_id tampering & bump updated_at
CREATE OR REPLACE FUNCTION public.protect_profile_role_and_timestamps()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = public
AS $$
BEGIN
  -- Disallow role/id/legacy_user_id changes by end-user PostgREST roles
  IF current_user IN ('anon', 'authenticated') THEN
    IF NEW.role IS DISTINCT FROM OLD.role THEN
      RAISE EXCEPTION 'Modifying profile role is not permitted.';
    END IF;
    IF NEW.id IS DISTINCT FROM OLD.id THEN
      RAISE EXCEPTION 'Modifying profile id is not permitted.';
    END IF;
    IF NEW.legacy_user_id IS DISTINCT FROM OLD.legacy_user_id THEN
      RAISE EXCEPTION 'Modifying legacy_user_id is not permitted.';
    END IF;
  END IF;

  NEW.updated_at := now();
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_profiles_protect_role ON public.profiles;
CREATE TRIGGER trg_profiles_protect_role
  BEFORE UPDATE ON public.profiles
  FOR EACH ROW
  EXECUTE FUNCTION public.protect_profile_role_and_timestamps();

-- 6. Safe idempotent backfill for any pre-existing auth.users rows
INSERT INTO public.profiles (id, legacy_user_id, full_name, email, phone, preferred_language, role)
SELECT
  au.id,
  u.id,
  COALESCE(NULLIF(trim(au.raw_user_meta_data ->> 'full_name'), ''), u.name, ''),
  NULLIF(lower(trim(COALESCE(au.email, ''))), ''),
  NULLIF(trim(COALESCE(au.phone, '')), ''),
  CASE
    WHEN lower(COALESCE(au.raw_user_meta_data ->> 'preferred_language', u.preferred_language, 'en'))
         IN ('en', 'ta', 'hi', 'te', 'ml', 'kn')
    THEN lower(COALESCE(au.raw_user_meta_data ->> 'preferred_language', u.preferred_language, 'en'))
    ELSE 'en'
  END,
  CASE WHEN u.role = 'admin' THEN 'admin' ELSE 'user' END
FROM auth.users au
LEFT JOIN public.users u
  ON (au.email_confirmed_at IS NOT NULL AND u.email IS NOT NULL AND lower(u.email) = lower(au.email))
  OR (au.phone_confirmed_at IS NOT NULL AND u.phone_number IS NOT NULL AND u.phone_number = au.phone)
ON CONFLICT (id) DO NOTHING;

-- 7. Row Level Security (RLS) on profiles, users, conversations, and messages
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;

-- Column-level privileges: end-users may update ONLY safe profile fields
REVOKE ALL ON TABLE public.profiles FROM anon, authenticated;
GRANT SELECT ON TABLE public.profiles TO authenticated;
GRANT UPDATE (full_name, preferred_language, phone) ON TABLE public.profiles TO authenticated;

DROP POLICY IF EXISTS profiles_select_own_or_admin ON public.profiles;
CREATE POLICY profiles_select_own_or_admin
  ON public.profiles
  FOR SELECT
  TO authenticated
  USING (auth.uid() = id OR public.is_admin());

DROP POLICY IF EXISTS profiles_update_own_safe ON public.profiles;
CREATE POLICY profiles_update_own_safe
  ON public.profiles
  FOR UPDATE
  TO authenticated
  USING (auth.uid() = id)
  WITH CHECK (
    auth.uid() = id
    AND role = (SELECT p.role FROM public.profiles p WHERE p.id = auth.uid())
  );

-- Lock down public.users so users can only SELECT their own linked row
ALTER TABLE IF EXISTS public.users ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.users FROM anon, authenticated;
GRANT SELECT ON TABLE public.users TO authenticated;

DROP POLICY IF EXISTS users_select_own ON public.users;
CREATE POLICY users_select_own
  ON public.users
  FOR SELECT
  TO authenticated
  USING (supabase_uid = auth.uid()::text);

-- Strict owner-only RLS for chat_sessions (no cross-user reads/writes)
ALTER TABLE IF EXISTS public.chat_sessions ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.chat_sessions FROM anon, authenticated;
GRANT SELECT, INSERT, DELETE ON TABLE public.chat_sessions TO authenticated;

DROP POLICY IF EXISTS chat_sessions_owner_select ON public.chat_sessions;
CREATE POLICY chat_sessions_owner_select
  ON public.chat_sessions
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.profiles p
      WHERE p.id = auth.uid() AND p.legacy_user_id = chat_sessions.user_id
    )
  );

DROP POLICY IF EXISTS chat_sessions_owner_insert ON public.chat_sessions;
CREATE POLICY chat_sessions_owner_insert
  ON public.chat_sessions
  FOR INSERT
  TO authenticated
  WITH CHECK (
    EXISTS (
      SELECT 1 FROM public.profiles p
      WHERE p.id = auth.uid() AND p.legacy_user_id = chat_sessions.user_id
    )
  );

DROP POLICY IF EXISTS chat_sessions_owner_delete ON public.chat_sessions;
CREATE POLICY chat_sessions_owner_delete
  ON public.chat_sessions
  FOR DELETE
  TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.profiles p
      WHERE p.id = auth.uid() AND p.legacy_user_id = chat_sessions.user_id
    )
  );

-- Strict owner-only RLS for chat_messages (no cross-user reads/writes)
ALTER TABLE IF EXISTS public.chat_messages ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON TABLE public.chat_messages FROM anon, authenticated;
GRANT SELECT, INSERT, DELETE ON TABLE public.chat_messages TO authenticated;

DROP POLICY IF EXISTS chat_messages_owner_select ON public.chat_messages;
CREATE POLICY chat_messages_owner_select
  ON public.chat_messages
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1
      FROM public.chat_sessions cs
      JOIN public.profiles p ON p.legacy_user_id = cs.user_id
      WHERE cs.id = chat_messages.session_pk AND p.id = auth.uid()
    )
  );

DROP POLICY IF EXISTS chat_messages_owner_insert ON public.chat_messages;
CREATE POLICY chat_messages_owner_insert
  ON public.chat_messages
  FOR INSERT
  TO authenticated
  WITH CHECK (
    EXISTS (
      SELECT 1
      FROM public.chat_sessions cs
      JOIN public.profiles p ON p.legacy_user_id = cs.user_id
      WHERE cs.id = chat_messages.session_pk AND p.id = auth.uid()
    )
  );

DROP POLICY IF EXISTS chat_messages_owner_delete ON public.chat_messages;
CREATE POLICY chat_messages_owner_delete
  ON public.chat_messages
  FOR DELETE
  TO authenticated
  USING (
    EXISTS (
      SELECT 1
      FROM public.chat_sessions cs
      JOIN public.profiles p ON p.legacy_user_id = cs.user_id
      WHERE cs.id = chat_messages.session_pk AND p.id = auth.uid()
    )
  );
