# Arogya AI — Deployment Checklist (GitHub + Vercel + Render + Supabase)

This repository preserves three clean, non-overlapping frontend variants so zero working code is lost:
- **`frontend-vite/` (Recommended — React.js + Vite SPA):** 23 routes (incl. `/forgot-password` & `/admin/login`), React Router v7, CSS3 reusing original Medical Blue / Cyan design tokens, 8-language Context (`en, ta, hi, te, ml, kn, bn, mr`), HttpOnly cookie auth (zero `localStorage` tokens!), server-side cookie guest session limits with emergency bypass, consent-gated guest-to-account chat transfer, Cookie notice banner, and **13-section Super Admin Dashboard**, with Vercel SPA fallback (`vercel.json`).
- **`frontend/` (Next.js 15 + TypeScript + Tailwind CSS):** Alternative SSR/SSG frontend (16 routes built cleanly).
- **`arogya-ai-frontend/frontend/` & `admin-dashboard/`:** Original static HTML/CSS/JS v1 portals (preserved intact).

Backend options:
- **`backend-api/` (Primary — Python FastAPI):** 17 modular routers (incl. `guest.py`), normalized 34-table Supabase PostgreSQL migrations (`001_platform_upgrade.sql` + `002_auth_guests_admin.sql`), minimal mobile-OR-email registration, alternate contact verification guards, brute-force lockout, non-enumerating password reset, session revocation, saved hospitals, conversation search, separate `/api/admin/login`, configurable `admin_settings`, anti-double-booking, PDF/OCR private report analyzer, honest ML scaffold, and **HttpOnly `arogya_session` + `arogya_guest` cookies**.
- **`backend/` (Legacy — Python Flask 3.1):** Preserved intact (71/71 tests passing).

## Supabase Database Migrations (Run in Order)
Execute in **Supabase Dashboard → SQL Editor**:
1. `backend-api/migrations/001_platform_upgrade.sql` — 24 core tables, FKs, anti-double-booking constraints, RLS.
2. `backend-api/migrations/002_auth_guests_admin.sql` — `user_contacts` (with partial unique index `uq_verified_contact_value`), `user_roles`, `guest_sessions`, `guest_usage`, `user_preferences`, `authentication_audit_logs`, `admin_settings` (default limits), `login_attempts`, `saved_hospitals`, `password_reset_records`, and RLS enabled on all 9 private tables.

## Documented Backend Auth / Guest / Admin Architecture
- **Minimal Registration (`POST /api/auth/register`):** Requires full name, **email OR mobile number** (never forces both), password (≥8 chars), preferred language (exact 8), and explicit privacy consent. Public registration can never create `super_admin`.
- **Guest Cookie Sessions (`backend-api/app/routers/guest.py`):** Stores ONLY opaque random tokens in `HttpOnly`, `SameSite`, `Secure` (prod) cookies (`arogya_guest`, `arogya_bid`) — zero medical data in cookies, zero invasive fingerprinting.
- **Configurable Server-Side Limits (`admin_settings`):** `guest_max_messages=10`, `guest_max_sessions_per_day=3`, `guest_session_ttl_hours=24`, `registered_daily_chat_limit=200`. Editable live in Super Admin → System Settings.
- **Emergency Bypass:** Emergency (`112`/`108`) and self-harm (`Tele-MANAS 14416`) checks execute **before** usage limits and are NEVER blocked.
- **Consent-Gated Transfer (`POST /api/guest/transfer`):** Never auto-transfers guest chats into an account; requires `consent_transfer: true`.
- **Separate Super Admin Login (`POST /api/admin/login`):** Strictly rejects non-`super_admin` accounts (`403`), logs masked `authentication_audit_logs`, and exposes zero private conversation text in general monitoring.
- **Honest External Providers:** OTP request / alternate-contact verify-request return HTTP `503` when `SMTP_HOST` / `SMS_PROVIDER` are not configured — zero fake OTPs generated.

## 1. GitHub Automatic Deployment Workflow
- Push changes in `frontend-vite/` → Vercel auto-builds (`npm run build`, output `dist/`, Root Directory `frontend-vite`).
- Push changes in `backend-api/` → Render auto-deploys (`backend-api/render.yaml`, Root Directory `backend-api`, start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`).
- Install Git (not currently on `PATH` on this machine) and verify `.gitignore` excludes `.env`, `*.db`, `node_modules/`, `dist/`, `.next/`, `.venv/`, and `data/private_reports/`.

## 2. Environment Variables
- **Vercel (`frontend-vite/`):** `VITE_API_URL=https://<your-render-service>.onrender.com`, optional `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY`. **Never** add secrets or service-role keys.
- **Render (`backend-api/`):** `ENVIRONMENT=production`, `SECRET_KEY`, `DATABASE_URL`, `CORS_ORIGINS=https://<your-vercel-domain>.vercel.app`, `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `SUPABASE_JWT_SECRET`, `GROQ_API_KEY`, optional `GOOGLE_MAPS_API_KEY`, `SMTP_HOST`, `SMTP_FROM_EMAIL`, `SMS_PROVIDER`.
- **Security reminder:** Rotate any previously pasted `GROQ_API_KEY` before production launch.
