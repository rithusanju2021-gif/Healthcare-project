# Arogya AI — Clean Architecture & Deployment Checklist

**Approved Technology Stack ONLY:**
- **Frontend:** React + Vite (`frontend-vite/`)
- **Frontend Hosting:** Vercel (Root Directory: `frontend-vite`, Build: `npm run build`, Output: `dist`)
- **Backend Hosting:** Render (`backend-api/` FastAPI; legacy `backend/` Flask preserved while root `render.yaml` still targets `rootDir: backend`)
- **Database & Auth:** Supabase PostgreSQL (`backend-api/migrations/001_platform_upgrade.sql` + `002_auth_guests_admin.sql`)
- **Version Control & Auto-Deploy:** GitHub

## Repository Structure (After Cleanup)
```text
Healthcare-project/
├── frontend-vite/          # Single active React + Vite SPA (23 routes, 8 languages, Vercel-ready)
│   ├── public/             # hero-8-languages.jpg, logo.svg
│   ├── src/
│   │   ├── components/     # ErrorBoundary, LocationSelector, VoiceControls, HospitalCard, GoogleSignInButton, ...
│   │   ├── context/        # AuthContext, ChatContext, LanguageContext (global RTL for Arabic)
│   │   ├── hooks/          # useApiStatus, useGeolocation, useVoice
│   │   ├── layouts/        # PatientLayout, PortalLayout
│   │   ├── pages/          # 20 JSX page modules (Home, Chat, Hospitals, Auth, Profile, 13-section Admin, ...)
│   │   ├── routes/         # AppRoutes (lazy-loaded), ProtectedRoute
│   │   ├── services/       # api.js + authService, chatService, hospitalService, userService, adminService
│   │   ├── styles/         # theme.css
│   │   ├── translations/   # i18n.js (exact 8: en, ta, hi, te, kn, ml, ar, fr)
│   │   └── utils/          # format.js, locationPrefs.js
│   ├── vercel.json         # SPA fallback + security & geolocation/microphone headers
│   ├── vite.config.js
│   └── package.json
├── backend-api/            # Active FastAPI backend for React + Vite (17 routers, 34-table Supabase migrations)
│   ├── app/
│   ├── migrations/         # 001_platform_upgrade.sql, 002_auth_guests_admin.sql
│   ├── tests/              # 13 pytest checks passing
│   ├── render.yaml         # Render Blueprint for FastAPI (rootDir: backend-api)
│   └── requirements.txt
├── backend/                # Preserved legacy Flask backend (referenced by root render.yaml)
├── package.json            # Root convenience scripts delegating to frontend-vite/
├── render.yaml             # Existing root Render Blueprint (points to backend/)
├── .gitignore
└── README.md
```

## Supabase Migrations (Run in Order in Supabase SQL Editor)
1. `backend-api/migrations/001_platform_upgrade.sql`
2. `backend-api/migrations/002_auth_guests_admin.sql`

## Required Environment Variables
- **Vercel (`frontend-vite/` — public only, ZERO secrets):**
  - `VITE_API_URL=https://<your-render-service>.onrender.com`
  - Optional: `VITE_GOOGLE_CLIENT_ID`, `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY`
- **Render (`backend-api/`):**
  - `ENVIRONMENT=production`, `SECRET_KEY`, `DATABASE_URL`, `CORS_ORIGINS=https://<your-vercel-domain>.vercel.app`, `CORS_ORIGIN_REGEX=^https://.*\.vercel\.app$`
  - `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `SUPABASE_JWT_SECRET`, `SUPABASE_STORAGE_BUCKET=medical-reports`
  - Optional: `GROQ_API_KEY`, `GROQ_MODEL=openai/gpt-oss-120b`, `GOOGLE_MAPS_API_KEY`, `GOOGLE_CLIENT_ID`, `SMTP_HOST`, `SMTP_FROM_EMAIL`, `SMS_PROVIDER`
  - **Rotate any previously pasted `GROQ_API_KEY` before production launch.**

## Render Cutover Note
Root `render.yaml` currently specifies `rootDir: backend` (legacy Flask v1). When you are ready for Render to deploy the FastAPI v2 backend (`backend-api/`) from the root blueprint, change `rootDir: backend` → `backend-api` (or create your Render service directly from `backend-api/render.yaml`). Until then, `backend/` is kept intact so nothing breaks.
