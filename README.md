# Arogya AI — Smart Public Health Chatbot & Hospital Connectivity Platform

> **Approved Production Stack:** **React + Vite** (`frontend-vite/`) · **Vercel** (Frontend) · **Render** (Backend API) · **Supabase** (PostgreSQL & Auth/Storage) · **GitHub** (Version Control & Auto-Deploy).

> **Medical Disclaimer:** Arogya AI is an educational public health awareness assistant, **not** a medical professional. It does **not** diagnose diseases, prescribe medicines, or recommend dosages. For emergencies in India, call **112** or **108** immediately; for mental health crises, call **Tele-MANAS 14416**.

---

## 1. Project Name
**Arogya AI — AI-Based Public Health Chatbot for Disease Awareness & Hospital Connectivity**

## 2. Project Overview
Arogya AI is a multilingual, non-diagnostic public health awareness web platform combining structured NLP symptom interpretation, an Entropy-Weighted Naive Bayes scoring engine, curated WHO/MoHFW disease knowledge, optional Groq LLM explanation phrasing, real-world nearby hospital discovery, voice Read Aloud / speech input, verified doctor appointment workflows, private medical report analysis, and a separate Super Admin monitoring dashboard.

## 3. Main Objectives
- Deliver clear, short-first health awareness across **8 languages** (`en`, `ta`, `hi`, `te`, `kn`, `ml`, `ar`, `fr`) with RTL layout for Arabic.
- Prioritize medical safety by short-circuiting emergencies (`112`/`108`/`14416`) **before** scoring or guest usage limits.
- Connect users to real nearby Government and Private hospitals using OpenStreetMap (or optional server-side Google Places) — never fabricated records.
- Provide secure, privacy-first authentication (Email, Mobile, optional Google OAuth, cookie-based guest access, and separate Super Admin login).
- Maintain clean, GitHub-connected deployments on **Vercel + Render + Supabase**.

## 4. Key Features
- **AI Health Assistant (`/chat`):** Modern SaaS split workspace, collapsible history sidebar, 8 healthcare quick-action cards, safe React-only Markdown rendering, expandable explanation accordions, typing indicator, Copy, Regenerate, Helpful/Not helpful feedback, message timestamps, auto-resizing `textarea` (`Enter` send, `Shift+Enter` newline).
- **Voice Assistant:** Sentence-chunked **Read Aloud / Pause / Resume / Stop / Replay** across all 8 locales plus editable microphone speech-to-text input.
- **Exact 8 Languages:** English (`en`), Tamil (`ta`), Hindi (`hi`), Telugu (`te`), Kannada (`kn`), Malayalam (`ml`), Arabic (`ar`, RTL, `ar-SA`), French (`fr`, `fr-FR`).
- **Nearby Hospital Finder (`/hospitals`):** Explicit 3-button location prompt (*Allow Location* / *Enter Location Manually* / *Not Now*), reverse geocoding, radius selector (`3–25 km`), 6 filters (*All*, *Multi-Speciality*, *Government*, *Private*, *Emergency*, *Specialty*), 120 m deduplication, honest ownership labels (*Government*, *Private*, *Other Nearby Hospitals*), loading skeletons, Details modal, Call/Directions/Website/Save actions, and non-GPS preference cookie/session storage.
- **Authentication & Accounts:**
  - **3-Option Registration (`/register`):** *Continue with Email*, *Continue with Mobile* (with country code), or *Continue with Google* (only displays fields for chosen method; password strength indicator; confirm password).
  - **Password-First Login (`/login`):** Email or Mobile + Password, **Remember Me** (`30-day` HttpOnly cookie), Show/Hide password, Forgot Password (`/forgot-password`), single-use reset token invalidating all sessions, brute-force lockout (5 failures → `429`), alternate email/phone contacts, active session revocation (`logout-all`), data export, and soft deletion.
  - **Guest Access:** HttpOnly `arogya_guest` & `arogya_bid` cookies (zero medical data in cookies), configurable server-side limits (`admin_settings`: `10` messages/session, `3` sessions/day, `24 h` TTL), **emergency bypass never blocked**, and explicit consent-gated transfer (`POST /api/guest/transfer`) after login.
- **Portals & Healthcare Tools:** Patient Dashboard (`/dashboard`), Diseases Library (`/diseases`), Doctors (`/doctors`), 5-step Appointment Booking (`/appointments`, atomic anti-double-booking `409`), Private Medical Reports (`/reports`, PDF/image validation & signed URLs), Health History (`/history` with `?q=` search), Hospital Portal (`/hospital`), Doctor Portal (`/doctor`), and **13-section Super Admin Portal** (`/admin/login`, `/admin` — Overview, Users, Guest Sessions, Hospitals, Doctors, Appointments, Chatbot Monitoring, NLP & ML Monitoring, Medical Knowledge Base, Language Management, Reports & Analytics, System Settings, Security Logs).

## 5. Technology Stack
| Layer | Technology | Purpose |
|---|---|---|
| Frontend | React 18, Vite 6, React Router 7, CSS3, `lucide-react` | SPA UI, routing, lazy loading, responsive theme, RTL |
| Frontend Hosting | **Vercel** | Auto-deploys `frontend-vite/` from GitHub with SPA fallback |
| Backend | Python 3.10/3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.x, Uvicorn | REST API, RBAC, cookies, NLP/NB scoring, hospitals, reports |
| Backend Hosting | **Render** | Auto-deploys `backend-api/` (or legacy `backend/`) from GitHub |
| Database & Storage | **Supabase PostgreSQL** (SQLite locally) + Supabase Storage | Relational persistence, RLS policies, private medical report bucket |
| NLP / Scoring / AI | 7-Module NLP + Entropy-Weighted Naive Bayes + optional **Groq** (`openai/gpt-oss-120b`) | Structured extraction, explainable ranking, plain-language replies |
| Maps & Hospitals | OpenStreetMap (Overpass + Nominatim) + optional server-side Google Places | Real hospital discovery, forward & reverse geocoding |
| Testing | `pytest`, `httpx` (`TestClient`), Vite production build | Automated API, safety, RBAC, cookie, and build checks |

## 6. Complete Project Architecture
```mermaid
flowchart LR
    U["User / Patient / Guest"] --> V["Vercel: React + Vite (frontend-vite)"]
    A["Super Admin / Partner"] --> V
    V -->|"HTTPS JSON + HttpOnly Cookies (VITE_API_URL)"| R["Render: FastAPI (backend-api)"]
    R --> S["Safety & Emergency Gate (112 / 108 / 14416)"]
    R --> NLP["7-Module NLP + Entropy-Weighted NB"]
    R --> LLM["Optional Groq API (openai/gpt-oss-120b)"]
    R --> OSM["OpenStreetMap / Optional Google Places"]
    R --> DB[("Supabase PostgreSQL + RLS + Private Storage")]
    GH["GitHub Repository"] -->|"Auto Build"| V
    GH -->|"Auto Deploy"| R
```

## 7. Folder Structure
```text
Healthcare-project/
├── frontend-vite/                 # Single active React + Vite SPA (Vercel root)
│   ├── public/
│   │   ├── hero-8-languages.jpg   # Homepage 8-language illustration
│   │   └── logo.svg
│   ├── src/
│   │   ├── components/            # CookieBanner, DoctorCard, EmergencyBanner, EmptyState,
│   │   │                          # ErrorBoundary, GoogleSignInButton, HospitalCard,
│   │   │                          # LanguageSelector, LocationSelector, VoiceControls
│   │   ├── context/               # AuthContext, ChatContext, LanguageContext
│   │   ├── hooks/                 # useApiStatus, useGeolocation, useVoice
│   │   ├── layouts/               # PatientLayout (RTL-aware), PortalLayout
│   │   ├── pages/                 # 20 JSX page modules
│   │   ├── routes/                # AppRoutes (lazy-loaded), ProtectedRoute
│   │   ├── services/              # api.js, authService, chatService, hospitalService, userService, adminService
│   │   ├── styles/theme.css
│   │   ├── translations/i18n.js   # Exact 8 languages
│   │   └── utils/                 # format.js, locationPrefs.js
│   ├── .env.example
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── vercel.json                # SPA rewrite + security & geolocation/microphone headers
│   └── vite.config.js
├── backend-api/                   # Active FastAPI backend (Render rootDir: backend-api)
│   ├── app/
│   │   ├── clinical/              # hospitals.py, language_detection.py, safety.py, symptom_analyzer.py
│   │   ├── data/                  # knowledge_repository.json
│   │   ├── modules/               # 7 research-paper modules
│   │   ├── routers/               # 17 FastAPI routers
│   │   ├── services/              # hybrid_engine.py, i18n.py, ml_service.py, report_analyzer.py, storage.py
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── main.py
│   │   ├── models.py
│   │   ├── security.py
│   │   └── seed.py
│   ├── migrations/
│   │   ├── 001_platform_upgrade.sql
│   │   └── 002_auth_guests_admin.sql
│   ├── tests/
│   │   ├── test_auth_guests_admin.py
│   │   └── test_platform_api.py
│   ├── .env.example
│   ├── create_super_admin.py
│   ├── render.yaml                # FastAPI Render blueprint
│   └── requirements.txt
├── backend/                       # Preserved legacy Flask v1 backend (linked by root render.yaml)
├── package.json                   # Convenience root scripts delegating to frontend-vite/
├── render.yaml                    # Legacy root Render blueprint (currently points to backend/)
├── PLATFORM_DEPLOYMENT_CHECKLIST.md
├── .gitignore
└── README.md
```

## 8. Frontend Architecture (`frontend-vite/`)
- **Entry & Safety:** `src/main.jsx` → `src/App.jsx` (`ErrorBoundary` → `BrowserRouter` → `LanguageProvider` → `AuthProvider` → `ChatProvider` → `AppRoutes`).
- **Centralized API Client:** `src/services/api.js` enforces `credentials: "include"` for HttpOnly cookies, uses `VITE_API_URL`, defaults to `http://127.0.0.1:8000` **only** in `import.meta.env.DEV`, and refuses silent localhost fallback in production builds.
- **Modular Services:** `authService.js`, `chatService.js`, `hospitalService.js`, `userService.js`, `adminService.js`.
- **Code Splitting:** `AppRoutes.jsx` lazy-loads secondary, partner, and admin routes with a skeleton `<Suspense>` fallback.

## 9. Backend Architecture (`backend-api/`)
- FastAPI application (`app/main.py`) with CORS (`CORS_ORIGINS` + `CORS_ORIGIN_REGEX`), security headers (`nosniff`, `DENY`, `strict-origin-when-cross-origin`), global `SQLAlchemyError` handler (`503`), and automatic `init_db_and_seed()` on startup.
- **7-Module Clinical Engine (`app/modules/`):** User Interaction, Semantic Symptom Interpretation, Symptom-Disease Mapping, Probabilistic Scoring (Entropy-Weighted Naive Bayes), Curated Knowledge Repository, Adaptive Response Generation, Safety & Disclaimer.
- **ML Module (`app/services/ml_service.py`):** Honestly reports `status: "awaiting_validated_dataset"` and `evaluation_metrics: null` until a validated clinical dataset is supplied.

## 10. Supabase Database Integration
- SQLAlchemy auto-upgrades `postgres://` / `postgresql://` URLs to `postgresql+psycopg://` with `sslmode=require` for Supabase (`app/config.py`).
- **Idempotent, Non-Destructive SQL Migrations (run in order in Supabase Dashboard → SQL Editor):**
  1. `backend-api/migrations/001_platform_upgrade.sql` — 13 core extension tables (`patient_profiles`, `specialties`, `hospital_profiles`, `hospitals_facilities`, `doctor_profiles`, `hospital_doctors`, `verification_requests`, `doctor_availability`, `appointment_slots`, `appointments` with `uq_active_appointment_per_slot`, `medical_reports`, `health_reminders`, `notifications`, `audit_logs`), RLS, and private `medical-reports` storage bucket.
  2. `backend-api/migrations/002_auth_guests_admin.sql` — 10 tables (`user_contacts` with partial unique index `uq_verified_contact_value`, `user_roles`, `guest_sessions`, `guest_usage`, `user_preferences`, `authentication_audit_logs`, `admin_settings`, `login_attempts`, `saved_hospitals`, `password_reset_records`) with RLS enabled on all 10 private tables and default limits seeded.

## 11. Authentication Workflow
- **Cookies:** `arogya_session` (`HttpOnly`, `SameSite=Lax` locally / `SameSite=None; Secure` in production, `24 h` default or `30 days` with Remember Me), `arogya_guest`, and `arogya_bid`. Zero sensitive tokens stored in `localStorage`.
- **Dual Auth:** `Authorization: Bearer` header supported for API clients/tests; `arogya_session` HttpOnly cookie used by React SPA. Optional Supabase JWKS/HS256 verification supported server-side.
- **Role Isolation:** `guest`, `patient`, `hospital`, `doctor`, `super_admin`. Public `/api/auth/register` strictly rejects `super_admin`. Separate `POST /api/admin/login` rejects non-admins (`403`).
- **Honest External Providers:** `POST /api/auth/otp/request`, alternate contact `verify-request`, and `POST /api/auth/oauth/google` return HTTP `503` until `SMTP_HOST`, `SMS_PROVIDER`, or `GOOGLE_CLIENT_ID` are configured — zero fake OTPs or fake logins.

## 12. API Integration Details
| Prefix / Router | Key Endpoints |
|---|---|
| `health.py` | `GET /api/health` |
| `languages.py` | `GET /api/languages`, `GET /api/languages/{code}/glossary` |
| `auth.py` | `POST /register`, `/login`, `/logout`, `/logout-all`, `/forgot-password`, `/reset-password`, `/otp/request`, `GET /oauth/google/status`, `POST /oauth/google`, `GET /me`, `GET /sessions`, `DELETE /sessions/{id}`, `GET/POST/DELETE /contacts`, `POST /contacts/{id}/verify-request`, `POST /contacts/{id}/set-primary`, `GET/PUT /preferences`, `GET /export`, `DELETE /account` |
| `guest.py` | `POST /api/guest/session`, `GET /status`, `GET /conversation`, `POST /transfer`, `DELETE /session` |
| `chat.py` | `POST /api/chat`, `POST /stream`, `GET /sessions?q=`, `GET/DELETE /sessions/{session_id}`, `POST /feedback` |
| `hospitals.py` | `GET /api/hospitals/nearby`, `/search`, `/reverse-geocode`, `/verified`, `/{id}/doctors`, `GET/PUT /portal/me`, `POST /portal/verification-request` |
| `doctors.py`, `specialties.py`, `availability.py`, `appointments.py` | Public verified listings, slot generation, atomic `POST /api/appointments` (`409` on double booking), cancel/reschedule/notes |
| `patients.py`, `reports.py`, `notifications.py` | Profile, reminders, `GET/POST/DELETE /saved-hospitals`, report upload (magic-byte check) & signed download URLs |
| `symptoms.py`, `assessment.py` | `POST /api/symptoms/extract`, `GET /catalog`, `POST /api/assessment/evaluate`, `GET /diseases` |
| `admin.py`, `analytics.py` | `POST /api/admin/login`, `GET /users?q=`, `PUT /users/{id}/status`, `PUT /users/{id}/role`, `GET/PUT /settings/{key}`, `GET /guests`, `/auth-logs`, `/chatbot-monitoring`, `/hospitals`, `/doctors`, `/appointments`, `/knowledge-base`, `/languages`, `PUT /languages/{code}`, `/verifications`, `POST /verifications/{id}/review`, `/audit-logs`, `/feedback`, `GET /api/analytics/overview` |

## 13. Installation Requirements
- **Node.js** 18+ (tested on Node `v24.16.0`, npm `11.13.0`)
- **Python** 3.10+ (3.11 recommended for Render)
- **Git** (for committing & pushing to GitHub)

## 14. Local Development Setup
```powershell
# 1. Backend virtualenv & dependencies
cd backend-api
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
Copy-Item .env.example .env

# 2. Frontend dependencies
cd ..\frontend-vite
npm install
Copy-Item .env.example .env
```

## 15. Environment Variable Configuration
**Frontend (`frontend-vite/.env` & Vercel — public values only):**
```env
VITE_API_URL=http://127.0.0.1:8000
VITE_GOOGLE_CLIENT_ID=
VITE_SUPABASE_URL=
VITE_SUPABASE_PUBLISHABLE_KEY=
```

**Backend (`backend-api/.env` & Render — keep secrets server-side only):**
```env
ENVIRONMENT=development
SECRET_KEY=<at-least-32-random-chars>
HOST=127.0.0.1
PORT=8000
DATABASE_URL=sqlite:///./data/arogya_platform.db
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
CORS_ORIGIN_REGEX=^https://.*\.vercel\.app$
SUPABASE_URL=
SUPABASE_PUBLISHABLE_KEY=
SUPABASE_SECRET_KEY=
SUPABASE_JWT_SECRET=
SUPABASE_STORAGE_BUCKET=medical-reports
AI_PROVIDER=auto
GROQ_API_KEY=
GROQ_MODEL=openai/gpt-oss-120b
GOOGLE_MAPS_API_KEY=
GOOGLE_CLIENT_ID=
HOSPITALS_TIMEOUT_SECONDS=14
SMS_PROVIDER=none
SMTP_HOST=
SMTP_PORT=587
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM_EMAIL=
```

## 16. How to Run the Frontend
From the repository root (or inside `frontend-vite/`):
```powershell
npm run dev
# Opens http://localhost:5173
```

## 17. How to Run the Backend
```powershell
cd backend-api
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
# API docs: http://127.0.0.1:8000/docs | Health: http://127.0.0.1:8000/api/health
```
Create the first Super Admin safely:
```powershell
cd backend-api
.\.venv\Scripts\python.exe create_super_admin.py
```

## 18. How to Connect Supabase & Free Test Phone OTP
1. Create or open your existing Supabase PostgreSQL project.
2. Open **SQL Editor** and run `backend-api/migrations/001_platform_upgrade.sql`, then `002_auth_guests_admin.sql`.
3. Copy your PostgreSQL connection string (`DATABASE_URL`), `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, and `SUPABASE_JWT_SECRET` into **Render → Environment** (never into Vercel).
4. Copy `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` into `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` (`frontend-vite/.env` & Vercel).
5. **Free Dev Test Phone OTPs (Supabase Built-In):**
   - Go to **Supabase Dashboard → Authentication → Sign In / Providers → Phone**.
   - Enable Phone (placeholder provider creds are accepted strictly when using test numbers).
   - Under **Test Phone Numbers and OTPs**, add pairs in international format **without `+` or spaces**, e.g. `919876543210=123456`, set **Test OTPs Valid Until**, and click **Save**.
   - Use `/verify` in the React app to test real `/auth/v1/otp` → `/auth/v1/verify` → `POST /api/auth/supabase/sync`. Test OTPs are **not** real SMS delivery and do not apply to Phone MFA.
6. **Production India SMS Reality (No True Permanent Free Tier):**
   - TRAI **DLT** registration (Principal Entity, 6-char Sender ID Header, exact OTP template) is mandatory for Indian production OTPs.
   - **MSG91** (~₹0.18–₹0.25/OTP + 18% GST, native INR; recommended via Supabase Send SMS Hook / Edge Function).
   - **Fast2SMS** (small KYC trial credits, pay-as-you-go slabs, basic SLA).
   - **Twilio** (native Supabase integration, USD billing — costlier for India-only traffic, still requires DLT).
7. Verify connectivity at `GET https://<render-url>/api/health` (`database: "connected"`, `database_dialect: "postgresql"`).

## 18b. Free Location, Hospital Discovery & Map Workflow
- **Source:** 100% free & open-source **OpenStreetMap** (**Overpass API** + **Nominatim** forward/structured reverse geocoding + **Leaflet** interactive map tiles) with **5-min Overpass / 30-min geocode in-memory TTL caching** and retry backoff to respect OSM rate limits.
- **Categories:** Hospitals, Government, PHC/CHC, Private, Clinics, Diagnostic Labs, Pharmacies, Emergency, Multi-Speciality, Specialty.
- **Distances:** Quick presets (`2 km`, `5 km`, `10 km`, `25 km`) + custom distance (`1–25 km`), sorted nearest-first with Haversine km.
- **Honest Data Notice:** OpenStreetMap is community-maintained and may not list every facility, specialty, or phone number. Confirm hours/availability directly before visiting. No bed availability or fake ratings are fabricated.
- **Specialty-Aware Chat:** Queries like *"I have a skin allergy. Find a nearby hospital."* identify **Dermatologist** (16 specialties including **Pulmonologist**), fetch real nearby facilities prioritizing any documented specialty tag, and request GPS only when needed.

## 19. Vercel Deployment Instructions
For your Vercel project (**`healthcare-project-arogya-ai-frontend`**, branch **`master`**):
1. Open **Vercel Dashboard → Project Settings → Build & Development Settings** (and **General → Root Directory**).
2. Set **Root Directory:** `frontend-vite` *(replaces the removed legacy `arogya-ai-frontend/frontend` path)*.
3. **Framework Preset:** `Vite`
4. **Install Command:** `npm install`
5. **Build Command:** `npm run build`
6. **Output Directory:** `dist`
7. Add **Environment Variables** in Vercel (public only — **never** add secrets or service-role keys):
   - `VITE_API_URL=https://<your-render-service>.onrender.com` *(required in production — no localhost fallback)*
   - `VITE_SUPABASE_URL=https://<your-project>.supabase.co` *(required for `/verify` Phone OTP)*
   - `VITE_SUPABASE_PUBLISHABLE_KEY=<your-supabase-anon-or-publishable-key>` *(required for `/verify` Phone OTP)*
8. `frontend-vite/vercel.json` automatically configures React Router SPA fallback (`/(.*) → /index.html`), security headers, and `Permissions-Policy: geolocation=(self), microphone=(self), camera=()`.
9. Trigger a **Redeploy** from the Vercel dashboard after saving Root Directory & Environment Variables.

## 20. Render Deployment Instructions
- Use **`backend-api/render.yaml`** (or update your existing Render service settings):
  - **Root Directory:** `backend-api`
  - **Build Command:** `pip install -r requirements.txt`
  - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
  - **Health Check Path:** `/api/health`
  - **Python Version:** `3.11.11` (pinned via `PYTHON_VERSION` in `backend-api/render.yaml`)
- Set `ENVIRONMENT=production`, `SECRET_KEY`, `DATABASE_URL`, `CORS_ORIGINS=https://<your-vercel-domain>.vercel.app`, and any optional provider keys.
- **Note:** Root `render.yaml` still targets `rootDir: backend` (preserved Flask v1) to protect any existing Render service linked to the root blueprint. Update root `render.yaml`'s `rootDir` to `backend-api` only when cutting over Render to FastAPI.

## 21. GitHub Integration & Automatic Deployment
- Pushing verified commits to your GitHub default branch triggers **Vercel** (frontend) and **Render** (backend) automatically — no extra GitHub Actions workflows required.
- `.gitignore` excludes `.env`, `**/.env`, `node_modules/`, `dist/`, `.venv/`, `__pycache__/`, `*.db`, `.pytest_cache/`, `data/private_reports/`, and `.netlify/`.

## 22. Production Configuration Checklist
- Rotate any previously shared `GROQ_API_KEY` before launch.
- Set exact HTTPS origin in `CORS_ORIGINS` on Render (required for `SameSite=None; Secure` HttpOnly cookies across Vercel ↔ Render).
- Confirm `VITE_API_URL` is set on Vercel (no `localhost` or `127.0.0.1`).
- Run `001` and `002` migrations in Supabase SQL Editor.

## 23. Troubleshooting
- **Cross-origin cookie not persisted in production:** Verify HTTPS on both Vercel and Render, `ENVIRONMENT=production` on Render, and exact Vercel origin in `CORS_ORIGINS`.
- **`Backend API URL (VITE_API_URL) is not configured`:** Add `VITE_API_URL` in Vercel Project Settings → Environment Variables and redeploy.
- **OTP / Google Sign-In returns `503`:** Expected honest behavior until `SMTP_HOST`, `SMS_PROVIDER`, or `GOOGLE_CLIENT_ID` are configured.
- **Browser `Read Aloud` uses default voice:** OS/browser may lack a dedicated voice pack for Tamil/Arabic/etc.; Arogya AI shows a non-blocking notice and continues playing cleanly.
- **Render free-tier cold start:** First request after idle may take 30–60 s; retry or hit `/api/health`.

## 24. Security Practices
- Bcrypt password hashing, SHA-256 hashed session/guest/reset tokens, HttpOnly cookies (zero `localStorage` tokens), `LoginAttempt` brute-force lockout (`429`), sliding-window rate limiting, single-use expiring reset tokens revoking all sessions, RBAC + RLS on all private tables, strict magic-byte upload checks + signed download URLs, server-side-only API keys, and zero private conversation text in general admin monitoring.

## 25. Future Improvements
- Train and calibrate an optional ML classifier once a licensed, validated clinical dataset is available (`ml_service.py` scaffold ready).
- Enable Redis-backed rate limiting when scaling Render to multiple worker instances.
- Connect Supabase Auth SMTP/SMS templates and Google OAuth Client ID for live OTP and one-click Google login.
- Add Playwright / automated visual browser checks in CI once remote browser runner is configured.

---

### Automated Verification Summary (Local)
- **Backend tests:** `cd backend-api && .\.venv\Scripts\python.exe -m pytest -v` → **13 passed, 0 failed**.
- **Frontend production build:** `npm run build` → **Succeeded (`dist/`, 1.96s)**.
- **Live local checks:** `/api/health` (`ok`), 8 languages (`en, ta, hi, te, kn, ml, ar, fr`), chatbot + Arabic emergency (`112`), OpenStreetMap hospital search (`600001` → 76 real hospitals), reverse geocoding (`Zone 5 Royapuram, Chennai, Tamil Nadu`), and all 19 SPA routes returning `200 OK`.
