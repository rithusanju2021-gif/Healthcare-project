-- =============================================================================
-- Arogya AI — Clinical Assistant Upgrade Migration & RLS (Supabase PostgreSQL)
-- Run in Supabase Dashboard -> SQL Editor AFTER:
--   1. supabase_rls_and_indexes.sql
--   2. supabase_auth_profiles_migration.sql
--
-- Non-destructive & idempotent: NEVER drops existing tables or deletes data.
-- Bridges cleanly to existing tables without creating duplicate data stores.
-- =============================================================================

-- 1. Expand preferred_language CHECK constraint on profiles to support 8 languages
ALTER TABLE IF EXISTS public.profiles
  DROP CONSTRAINT IF EXISTS profiles_preferred_language_check;

ALTER TABLE IF EXISTS public.profiles
  ADD CONSTRAINT profiles_preferred_language_check
  CHECK (preferred_language IN ('en', 'ta', 'hi', 'te', 'ml', 'kn', 'bn', 'mr'));

-- 2. Structured symptom records per consultation
CREATE TABLE IF NOT EXISTS public.symptom_records (
  id                       SERIAL PRIMARY KEY,
  session_pk               INTEGER UNIQUE NOT NULL REFERENCES public.chat_sessions(id) ON DELETE CASCADE,
  user_id                  INTEGER REFERENCES public.users(id) ON DELETE CASCADE,
  primary_symptoms_json    TEXT NOT NULL DEFAULT '[]',
  secondary_symptoms_json  TEXT NOT NULL DEFAULT '[]',
  negated_symptoms_json    TEXT NOT NULL DEFAULT '[]',
  duration_text            VARCHAR(80) NOT NULL DEFAULT '',
  duration_days            INTEGER,
  severity                 VARCHAR(24) NOT NULL DEFAULT 'unspecified',
  age_group                VARCHAR(24) NOT NULL DEFAULT 'unspecified',
  medical_history_json     TEXT NOT NULL DEFAULT '[]',
  risk_factors_json        TEXT NOT NULL DEFAULT '[]',
  followups_asked_json     TEXT NOT NULL DEFAULT '[]',
  measured_temp            VARCHAR(32) NOT NULL DEFAULT '',
  consultation_stage       VARCHAR(32) NOT NULL DEFAULT 'gathering',
  urgency_level            VARCHAR(24) NOT NULL DEFAULT 'routine',
  language                 VARCHAR(10) NOT NULL DEFAULT 'en',
  created_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at               TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_symptom_records_user_id ON public.symptom_records (user_id);
CREATE INDEX IF NOT EXISTS ix_symptom_records_urgency ON public.symptom_records (urgency_level);

-- 3. Preliminary non-diagnostic possible conditions
CREATE TABLE IF NOT EXISTS public.possible_conditions (
  id                       SERIAL PRIMARY KEY,
  session_pk               INTEGER NOT NULL REFERENCES public.chat_sessions(id) ON DELETE CASCADE,
  user_id                  INTEGER REFERENCES public.users(id) ON DELETE CASCADE,
  condition_slug           VARCHAR(80) NOT NULL,
  condition_name           VARCHAR(150) NOT NULL,
  score                    DOUBLE PRECISION NOT NULL DEFAULT 0,
  matching_symptoms_json   TEXT NOT NULL DEFAULT '[]',
  missing_symptoms_json    TEXT NOT NULL DEFAULT '[]',
  rationale                TEXT NOT NULL DEFAULT '',
  urgency_level            VARCHAR(24) NOT NULL DEFAULT 'routine',
  created_at               TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_possible_conditions_session ON public.possible_conditions (session_pk);
CREATE INDEX IF NOT EXISTS ix_possible_conditions_slug_dt ON public.possible_conditions (condition_slug, created_at DESC);

-- 4. Specialist recommendations
CREATE TABLE IF NOT EXISTS public.doctor_recommendations (
  id              SERIAL PRIMARY KEY,
  session_pk      INTEGER NOT NULL REFERENCES public.chat_sessions(id) ON DELETE CASCADE,
  user_id         INTEGER REFERENCES public.users(id) ON DELETE CASCADE,
  specialist      VARCHAR(120) NOT NULL,
  reason          TEXT NOT NULL DEFAULT '',
  when_to_consult VARCHAR(255) NOT NULL DEFAULT '',
  urgency_level   VARCHAR(24) NOT NULL DEFAULT 'routine',
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_doctor_recs_session ON public.doctor_recommendations (session_pk);
CREATE INDEX IF NOT EXISTS ix_doctor_recs_specialist ON public.doctor_recommendations (specialist);

-- 5. Suggested tests for discussion with a doctor
CREATE TABLE IF NOT EXISTS public.recommended_tests (
  id                  SERIAL PRIMARY KEY,
  session_pk          INTEGER NOT NULL REFERENCES public.chat_sessions(id) ON DELETE CASCADE,
  user_id             INTEGER REFERENCES public.users(id) ON DELETE CASCADE,
  test_name           VARCHAR(160) NOT NULL,
  what_it_checks      TEXT NOT NULL DEFAULT '',
  why_considered      TEXT NOT NULL DEFAULT '',
  recommended_by      VARCHAR(120) NOT NULL DEFAULT 'General Physician',
  requires_evaluation BOOLEAN NOT NULL DEFAULT TRUE,
  created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_recommended_tests_session ON public.recommended_tests (session_pk);

-- 6. Real verified hospital cache (populated strictly from OpenStreetMap / Google Places)
CREATE TABLE IF NOT EXISTS public.hospital_records (
  id                SERIAL PRIMARY KEY,
  external_id       VARCHAR(120) UNIQUE NOT NULL,
  name              VARCHAR(220) NOT NULL,
  facility_type     VARCHAR(24) NOT NULL DEFAULT 'unknown',
  address           TEXT NOT NULL DEFAULT '',
  city              VARCHAR(120) NOT NULL DEFAULT '',
  pincode           VARCHAR(20) NOT NULL DEFAULT '',
  lat               DOUBLE PRECISION NOT NULL,
  lon               DOUBLE PRECISION NOT NULL,
  phone             VARCHAR(64) NOT NULL DEFAULT '',
  emergency_capable BOOLEAN,
  specialties       TEXT NOT NULL DEFAULT '',
  source_name       VARCHAR(80) NOT NULL DEFAULT 'OpenStreetMap',
  source_url        VARCHAR(400) NOT NULL DEFAULT '',
  verified_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_hospital_records_type_city ON public.hospital_records (facility_type, city);
CREATE INDEX IF NOT EXISTS ix_hospital_records_pincode ON public.hospital_records (pincode);

-- 7. Privacy-minimized emergency alerts table
CREATE TABLE IF NOT EXISTS public.emergency_alerts (
  id               SERIAL PRIMARY KEY,
  session_pk       INTEGER REFERENCES public.chat_sessions(id) ON DELETE SET NULL,
  user_id          INTEGER REFERENCES public.users(id) ON DELETE SET NULL,
  alert_type       VARCHAR(32) NOT NULL,
  matched_category VARCHAR(80) NOT NULL DEFAULT 'red_flag',
  language         VARCHAR(10) NOT NULL DEFAULT 'en',
  urgency_level    VARCHAR(24) NOT NULL DEFAULT 'emergency',
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_emergency_alerts_type_dt ON public.emergency_alerts (alert_type, created_at DESC);

-- 8. Row Level Security on all new tables
ALTER TABLE public.symptom_records        ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.possible_conditions    ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.doctor_recommendations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.recommended_tests      ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.emergency_alerts       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.hospital_records       ENABLE ROW LEVEL SECURITY;

-- Private clinical tables: owner-only SELECT, no direct client mutation
DO $$
DECLARE
  tbl text;
BEGIN
  FOREACH tbl IN ARRAY ARRAY[
    'symptom_records', 'possible_conditions', 'doctor_recommendations', 'recommended_tests'
  ]
  LOOP
    EXECUTE format('REVOKE ALL ON TABLE public.%I FROM anon, authenticated', tbl);
    EXECUTE format('GRANT SELECT ON TABLE public.%I TO authenticated', tbl);
    EXECUTE format('DROP POLICY IF EXISTS %I_owner_select ON public.%I', tbl, tbl);
    EXECUTE format(
      'CREATE POLICY %I_owner_select ON public.%I FOR SELECT TO authenticated USING (EXISTS (SELECT 1 FROM public.profiles p WHERE p.id = auth.uid() AND p.legacy_user_id = %I.user_id))',
      tbl, tbl, tbl
    );
  END LOOP;
END $$;

-- Emergency alerts: deny-by-default for PostgREST (accessed strictly via audited Render Flask backend)
REVOKE ALL ON TABLE public.emergency_alerts FROM anon, authenticated;

-- Verified hospital cache: public read-only
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLE public.hospital_records FROM anon, authenticated;
DROP POLICY IF EXISTS hospital_records_public_read ON public.hospital_records;
CREATE POLICY hospital_records_public_read
  ON public.hospital_records
  FOR SELECT
  TO anon, authenticated
  USING (true);

-- 9. Seed Bengali & Marathi into existing languages table (idempotent)
INSERT INTO public.languages (code, name, native_name, speech_code, enabled, created_at)
VALUES
  ('bn', 'Bengali', 'বাংলা', 'bn-IN', TRUE, now()),
  ('mr', 'Marathi', 'मराठी', 'mr-IN', TRUE, now())
ON CONFLICT (code) DO NOTHING;

-- 10. Non-duplicating SQL views matching requested logical table names (security_invoker preserves RLS!)
CREATE OR REPLACE VIEW public.user_consultations WITH (security_invoker = true) AS SELECT * FROM public.chat_sessions;
CREATE OR REPLACE VIEW public.conversation_messages WITH (security_invoker = true) AS SELECT * FROM public.chat_messages;
CREATE OR REPLACE VIEW public.supported_languages WITH (security_invoker = true) AS SELECT * FROM public.languages;
CREATE OR REPLACE VIEW public.feedback WITH (security_invoker = true) AS SELECT * FROM public.user_feedback;
