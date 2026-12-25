-- =============================================================================
-- Arogya AI — Auth, Guest Sessions, Alternate Contacts & Admin Settings Migration
-- Run safely in Supabase Dashboard -> SQL Editor AFTER 001_platform_upgrade.sql.
-- Idempotent & non-destructive.
-- =============================================================================

CREATE TABLE IF NOT EXISTS public.user_contacts (
  id            SERIAL PRIMARY KEY,
  user_id       INTEGER NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  contact_type  VARCHAR(16) NOT NULL CHECK (contact_type IN ('email','phone')),
  value         VARCHAR(255) NOT NULL,
  is_primary    BOOLEAN NOT NULL DEFAULT false,
  is_verified   BOOLEAN NOT NULL DEFAULT false,
  verified_at   TIMESTAMPTZ,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_verified_contact_value
  ON public.user_contacts (contact_type, value) WHERE is_verified = true;

CREATE TABLE IF NOT EXISTS public.user_roles (
  id          SERIAL PRIMARY KEY,
  user_id     INTEGER NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  role        VARCHAR(24) NOT NULL CHECK (role IN ('guest','patient','hospital','doctor','super_admin')),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (user_id, role)
);

CREATE TABLE IF NOT EXISTS public.guest_sessions (
  id                       SERIAL PRIMARY KEY,
  guest_token_hash         VARCHAR(64) UNIQUE NOT NULL,
  browser_id_hash          VARCHAR(64) NOT NULL,
  messages_used            INTEGER NOT NULL DEFAULT 0,
  emergency_messages_used  INTEGER NOT NULL DEFAULT 0,
  session_pk               INTEGER REFERENCES public.symptom_sessions(id) ON DELETE SET NULL,
  converted_user_id        INTEGER REFERENCES public.users(id) ON DELETE SET NULL,
  expires_at               TIMESTAMPTZ NOT NULL,
  last_seen_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
  created_at               TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_guest_sessions_browser_dt ON public.guest_sessions (browser_id_hash, created_at DESC);

CREATE TABLE IF NOT EXISTS public.guest_usage (
  id                SERIAL PRIMARY KEY,
  guest_session_id  INTEGER NOT NULL REFERENCES public.guest_sessions(id) ON DELETE CASCADE,
  event_type        VARCHAR(32) NOT NULL,
  language          VARCHAR(10) NOT NULL DEFAULT 'en',
  created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.user_preferences (
  id                      SERIAL PRIMARY KEY,
  user_id                 INTEGER UNIQUE NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  preferred_language      VARCHAR(10) NOT NULL DEFAULT 'en',
  cookie_consent          BOOLEAN NOT NULL DEFAULT false,
  health_storage_consent  BOOLEAN NOT NULL DEFAULT true,
  notifications_enabled   BOOLEAN NOT NULL DEFAULT true,
  updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.authentication_audit_logs (
  id                 SERIAL PRIMARY KEY,
  user_id            INTEGER REFERENCES public.users(id) ON DELETE SET NULL,
  event_type         VARCHAR(48) NOT NULL,
  identifier_masked  VARCHAR(120) NOT NULL DEFAULT '',
  success            BOOLEAN NOT NULL DEFAULT true,
  reason             VARCHAR(200) NOT NULL DEFAULT '',
  ip_address         VARCHAR(64) NOT NULL DEFAULT '',
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.admin_settings (
  id           SERIAL PRIMARY KEY,
  key          VARCHAR(80) UNIQUE NOT NULL,
  value_json   TEXT NOT NULL DEFAULT '{}',
  description  VARCHAR(255) NOT NULL DEFAULT '',
  updated_by   INTEGER REFERENCES public.users(id) ON DELETE SET NULL,
  updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO public.admin_settings (key, value_json, description) VALUES
  ('guest_max_messages', '10', 'Maximum non-emergency chatbot messages per guest session'),
  ('guest_max_sessions_per_day', '3', 'Maximum new guest sessions per day per browser identifier'),
  ('guest_session_ttl_hours', '24', 'Temporary guest session expiry window in hours'),
  ('registered_daily_chat_limit', '200', 'Fair-use daily chatbot limit for registered users')
ON CONFLICT (key) DO NOTHING;

CREATE TABLE IF NOT EXISTS public.login_attempts (
  id               SERIAL PRIMARY KEY,
  identifier_hash  VARCHAR(64) NOT NULL,
  ip_address       VARCHAR(64) NOT NULL DEFAULT '',
  succeeded        BOOLEAN NOT NULL DEFAULT false,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.saved_hospitals (
  id              SERIAL PRIMARY KEY,
  user_id         INTEGER NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  hospital_name   VARCHAR(220) NOT NULL,
  facility_type   VARCHAR(24) NOT NULL DEFAULT 'unknown',
  address         TEXT NOT NULL DEFAULT '',
  phone           VARCHAR(64) NOT NULL DEFAULT '',
  directions_url  VARCHAR(400) NOT NULL DEFAULT '',
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.password_reset_records (
  id          SERIAL PRIMARY KEY,
  user_id     INTEGER NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  token_hash  VARCHAR(64) UNIQUE NOT NULL,
  used        BOOLEAN NOT NULL DEFAULT false,
  expires_at  TIMESTAMPTZ NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_password_reset_records_user ON public.password_reset_records (user_id);

-- Enable RLS on all new private tables (backend uses server-side DB connection)
ALTER TABLE public.user_contacts              ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_roles                 ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.guest_sessions             ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.guest_usage                ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_preferences           ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.authentication_audit_logs  ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.admin_settings             ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.login_attempts             ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.saved_hospitals            ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.password_reset_records     ENABLE ROW LEVEL SECURITY;
