-- =============================================================================
-- Arogya AI Platform Upgrade — Normalized PostgreSQL Migration & RLS Policies
-- Run safely in Supabase Dashboard -> SQL Editor (idempotent, non-destructive).
-- Preserves all existing tables and data from the Flask version.
-- =============================================================================

-- 1. Core Identity Extensions
CREATE TABLE IF NOT EXISTS public.patient_profiles (
  id                       SERIAL PRIMARY KEY,
  user_id                  INTEGER UNIQUE NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  age_group                VARCHAR(24) NOT NULL DEFAULT 'unspecified',
  date_of_birth            VARCHAR(20),
  sex                      VARCHAR(24) NOT NULL DEFAULT 'prefer_not_to_say',
  city                     VARCHAR(120) NOT NULL DEFAULT '',
  pincode                  VARCHAR(20) NOT NULL DEFAULT '',
  allergies_json           TEXT NOT NULL DEFAULT '[]',
  chronic_conditions_json  TEXT NOT NULL DEFAULT '[]',
  emergency_contact_name   VARCHAR(120) NOT NULL DEFAULT '',
  emergency_contact_phone  VARCHAR(24) NOT NULL DEFAULT '',
  created_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at               TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 2. Specialties, Hospitals, Doctors & Verification Workflow
CREATE TABLE IF NOT EXISTS public.specialties (
  id               SERIAL PRIMARY KEY,
  slug             VARCHAR(80) UNIQUE NOT NULL,
  name             VARCHAR(120) NOT NULL,
  description      TEXT NOT NULL DEFAULT '',
  handles          TEXT NOT NULL DEFAULT '',
  when_to_consult  TEXT NOT NULL DEFAULT '',
  enabled          BOOLEAN NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS public.hospital_profiles (
  id                     SERIAL PRIMARY KEY,
  owner_user_id          INTEGER UNIQUE NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  name                   VARCHAR(220) NOT NULL,
  registration_number    VARCHAR(120) NOT NULL DEFAULT '',
  facility_type          VARCHAR(24) NOT NULL DEFAULT 'private' CHECK (facility_type IN ('government','private')),
  address                TEXT NOT NULL DEFAULT '',
  city                   VARCHAR(120) NOT NULL DEFAULT '',
  state                  VARCHAR(120) NOT NULL DEFAULT '',
  pincode                VARCHAR(20) NOT NULL DEFAULT '',
  lat                    DOUBLE PRECISION,
  lon                    DOUBLE PRECISION,
  phone                  VARCHAR(40) NOT NULL DEFAULT '',
  email                  VARCHAR(255) NOT NULL DEFAULT '',
  operating_hours        VARCHAR(200) NOT NULL DEFAULT '',
  emergency_capable      BOOLEAN NOT NULL DEFAULT false,
  specialties_json       TEXT NOT NULL DEFAULT '[]',
  verification_doc_path  VARCHAR(400) NOT NULL DEFAULT '',
  verification_status    VARCHAR(24) NOT NULL DEFAULT 'pending' CHECK (verification_status IN ('pending','verified','rejected')),
  verified_at            TIMESTAMPTZ,
  deleted_at             TIMESTAMPTZ,
  created_at             TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at             TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_hospital_profiles_city_status ON public.hospital_profiles (city, verification_status);

CREATE TABLE IF NOT EXISTS public.hospitals_facilities (
  id             SERIAL PRIMARY KEY,
  hospital_id    INTEGER NOT NULL REFERENCES public.hospital_profiles(id) ON DELETE CASCADE,
  facility_name  VARCHAR(120) NOT NULL,
  available      BOOLEAN NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS public.doctor_profiles (
  id                   SERIAL PRIMARY KEY,
  user_id              INTEGER UNIQUE NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  full_name            VARCHAR(160) NOT NULL,
  photo_url            VARCHAR(400) NOT NULL DEFAULT '',
  qualifications       VARCHAR(240) NOT NULL DEFAULT '',
  license_number       VARCHAR(120) NOT NULL DEFAULT '',
  specialty_id         INTEGER REFERENCES public.specialties(id) ON DELETE SET NULL,
  experience_years     INTEGER NOT NULL DEFAULT 0,
  consultation_fee     DOUBLE PRECISION,
  consultation_mode    VARCHAR(32) NOT NULL DEFAULT 'in_person',
  bio                  TEXT NOT NULL DEFAULT '',
  verification_status  VARCHAR(24) NOT NULL DEFAULT 'pending' CHECK (verification_status IN ('pending','verified','rejected')),
  verified_at          TIMESTAMPTZ,
  deleted_at           TIMESTAMPTZ,
  created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.hospital_doctors (
  id           SERIAL PRIMARY KEY,
  hospital_id  INTEGER NOT NULL REFERENCES public.hospital_profiles(id) ON DELETE CASCADE,
  doctor_id    INTEGER NOT NULL REFERENCES public.doctor_profiles(id) ON DELETE CASCADE,
  department   VARCHAR(120) NOT NULL DEFAULT '',
  active       BOOLEAN NOT NULL DEFAULT true,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (hospital_id, doctor_id)
);

CREATE TABLE IF NOT EXISTS public.verification_requests (
  id                    SERIAL PRIMARY KEY,
  entity_type           VARCHAR(24) NOT NULL CHECK (entity_type IN ('hospital','doctor')),
  entity_id             INTEGER NOT NULL,
  submitted_by_user_id  INTEGER NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  document_path         VARCHAR(400) NOT NULL DEFAULT '',
  status                VARCHAR(24) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','rejected')),
  reviewer_user_id      INTEGER REFERENCES public.users(id) ON DELETE SET NULL,
  review_note           TEXT NOT NULL DEFAULT '',
  reviewed_at           TIMESTAMPTZ,
  created_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 3. Transactional Availability, Slots & Anti-Double-Booking Appointments
CREATE TABLE IF NOT EXISTS public.doctor_availability (
  id            SERIAL PRIMARY KEY,
  doctor_id     INTEGER NOT NULL REFERENCES public.doctor_profiles(id) ON DELETE CASCADE,
  hospital_id   INTEGER NOT NULL REFERENCES public.hospital_profiles(id) ON DELETE CASCADE,
  weekday       INTEGER NOT NULL CHECK (weekday BETWEEN 0 AND 6),
  start_time    VARCHAR(8) NOT NULL,
  end_time      VARCHAR(8) NOT NULL,
  slot_minutes  INTEGER NOT NULL DEFAULT 20,
  timezone      VARCHAR(64) NOT NULL DEFAULT 'Asia/Kolkata',
  active        BOOLEAN NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS public.appointment_slots (
  id           SERIAL PRIMARY KEY,
  doctor_id    INTEGER NOT NULL REFERENCES public.doctor_profiles(id) ON DELETE CASCADE,
  hospital_id  INTEGER NOT NULL REFERENCES public.hospital_profiles(id) ON DELETE CASCADE,
  starts_at    TIMESTAMPTZ NOT NULL,
  ends_at      TIMESTAMPTZ NOT NULL,
  status       VARCHAR(20) NOT NULL DEFAULT 'available' CHECK (status IN ('available','reserved','booked','blocked')),
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (doctor_id, hospital_id, starts_at)
);

CREATE TABLE IF NOT EXISTS public.appointments (
  id                    SERIAL PRIMARY KEY,
  booking_ref           VARCHAR(32) UNIQUE NOT NULL,
  slot_id               INTEGER NOT NULL REFERENCES public.appointment_slots(id) ON DELETE RESTRICT,
  patient_user_id       INTEGER NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  hospital_id           INTEGER NOT NULL REFERENCES public.hospital_profiles(id) ON DELETE CASCADE,
  doctor_id             INTEGER NOT NULL REFERENCES public.doctor_profiles(id) ON DELETE CASCADE,
  status                VARCHAR(24) NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','confirmed','rejected','cancelled','completed')),
  reason_for_visit      TEXT NOT NULL DEFAULT '',
  symptom_summary_json  TEXT NOT NULL DEFAULT '{}',
  consultation_notes    TEXT NOT NULL DEFAULT '',
  rescheduled_from_id   INTEGER REFERENCES public.appointments(id) ON DELETE SET NULL,
  status_reason         TEXT NOT NULL DEFAULT '',
  created_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Partial unique index: guarantees zero double-booking for active appointments on the same slot!
CREATE UNIQUE INDEX IF NOT EXISTS uq_active_appointment_per_slot
  ON public.appointments (slot_id)
  WHERE status IN ('pending', 'confirmed', 'completed');

-- 4. Medical Reports, Reminders, Notifications & Audit
CREATE TABLE IF NOT EXISTS public.medical_reports (
  id                    SERIAL PRIMARY KEY,
  patient_user_id       INTEGER NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  original_filename     VARCHAR(220) NOT NULL,
  storage_bucket        VARCHAR(80) NOT NULL DEFAULT 'medical-reports',
  storage_path          VARCHAR(400) NOT NULL,
  content_type          VARCHAR(100) NOT NULL,
  size_bytes            INTEGER NOT NULL DEFAULT 0,
  sha256_hash           VARCHAR(64) NOT NULL DEFAULT '',
  report_date           VARCHAR(32) NOT NULL DEFAULT '',
  raw_text              TEXT NOT NULL DEFAULT '',
  extracted_tests_json  TEXT NOT NULL DEFAULT '[]',
  explanation           TEXT NOT NULL DEFAULT '',
  ocr_engine            VARCHAR(40) NOT NULL DEFAULT 'none',
  deleted_at            TIMESTAMPTZ,
  created_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.health_reminders (
  id            SERIAL PRIMARY KEY,
  user_id       INTEGER NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  title         VARCHAR(160) NOT NULL,
  notes         TEXT NOT NULL DEFAULT '',
  scheduled_at  TIMESTAMPTZ NOT NULL,
  recurrence    VARCHAR(24) NOT NULL DEFAULT 'once',
  completed     BOOLEAN NOT NULL DEFAULT false,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.notifications (
  id          SERIAL PRIMARY KEY,
  user_id     INTEGER NOT NULL REFERENCES public.users(id) ON DELETE CASCADE,
  kind        VARCHAR(40) NOT NULL DEFAULT 'info',
  title       VARCHAR(160) NOT NULL,
  body        TEXT NOT NULL DEFAULT '',
  is_read     BOOLEAN NOT NULL DEFAULT false,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS public.audit_logs (
  id             SERIAL PRIMARY KEY,
  actor_user_id  INTEGER REFERENCES public.users(id) ON DELETE SET NULL,
  actor_role     VARCHAR(24) NOT NULL DEFAULT 'system',
  action         VARCHAR(80) NOT NULL,
  entity_type    VARCHAR(40) NOT NULL DEFAULT '',
  entity_id      VARCHAR(64) NOT NULL DEFAULT '',
  details_json   TEXT NOT NULL DEFAULT '{}',
  ip_address     VARCHAR(64) NOT NULL DEFAULT '',
  created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- 5. Enable RLS (deny-by-default for anon/authenticated on private records; backend uses service DB connection)
ALTER TABLE public.patient_profiles      ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.hospital_profiles     ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.doctor_profiles       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.hospital_doctors      ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.verification_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.doctor_availability   ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.appointment_slots     ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.appointments          ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.medical_reports       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.health_reminders      ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notifications         ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.audit_logs            ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.specialties           ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "public_read_specialties" ON public.specialties;
CREATE POLICY "public_read_specialties" ON public.specialties FOR SELECT USING (enabled = true);

-- Only verified hospitals & doctors are publicly readable via PostgREST
DROP POLICY IF EXISTS "public_read_verified_hospitals" ON public.hospital_profiles;
CREATE POLICY "public_read_verified_hospitals" ON public.hospital_profiles
  FOR SELECT USING (verification_status = 'verified' AND deleted_at IS NULL);

DROP POLICY IF EXISTS "public_read_verified_doctors" ON public.doctor_profiles;
CREATE POLICY "public_read_verified_doctors" ON public.doctor_profiles
  FOR SELECT USING (verification_status = 'verified' AND deleted_at IS NULL);

-- Private Supabase Storage bucket for Medical Reports (accessed ONLY via backend signed URLs!)
INSERT INTO storage.buckets (id, name, public)
VALUES ('medical-reports', 'medical-reports', false)
ON CONFLICT (id) DO NOTHING;
