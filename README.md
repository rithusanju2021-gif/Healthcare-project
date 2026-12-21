# AI-Based Public Health Chatbot for Disease Awareness (Arogya AI)

A full-stack, multilingual public health awareness web application built with **Python (Flask)**, **SQLite + SQLAlchemy**, **Scikit-learn TF-IDF NLP**, **hybrid Google Gemini / OpenAI integration**, **phone-number OTP authentication**, and a **separate Admin Monitoring Dashboard**.

> **Medical Disclaimer:** This chatbot provides general public health awareness information only. It does not replace professional medical consultation, diagnosis or treatment.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Main Features](#2-main-features)
3. [System Architecture](#3-system-architecture)
4. [Technology Stack](#4-technology-stack)
5. [Project Folder Structure](#5-project-folder-structure)
6. [Installation and Setup](#6-installation-and-setup)
7. [Environment Variables](#7-environment-variables)
8. [Authentication System](#8-authentication-system)
9. [API Documentation](#9-api-documentation)
10. [Database Design](#10-database-design)
11. [AI and NLP Working](#11-ai-and-nlp-working)
12. [Health Safety and Privacy](#12-health-safety-and-privacy)
13. [Testing](#13-testing)
14. [Screenshots](#14-screenshots)
15. [Future Enhancements](#15-future-enhancements)
16. [Project Information](#16-project-information)

---

## 1. Project Overview

**Arogya AI** is an **AI-Based Public Health Chatbot for Disease Awareness** designed to help citizens access reliable, easy-to-understand public health information about common infectious and non-communicable diseases in their preferred language.

- **Why it is useful:** In many communities, timely awareness of disease symptoms, prevention steps, and emergency warning signs reduces delays in seeking care and helps curb preventable illnesses (such as mosquito-borne, water-borne, respiratory, and lifestyle diseases).
- **Hybrid AI approach:** Every question is first processed by a local Python NLP engine (`Scikit-learn` TF-IDF + cosine similarity + keyword/alias matching) against a verified SQLite database seeded from **WHO** and **India's Ministry of Health and Family Welfare (MoHFW / NCVBDC / NTEP)**. When more flexible language generation is needed and an API key is configured, Google Gemini or OpenAI generates a response strictly grounded in the retrieved database context. If external AI APIs are unavailable or unconfigured, the system automatically falls back to the local NLP engine.
- **Multilingual public health awareness:** Supports **6 languages** — English (`en`), Tamil (`ta`), Hindi (`hi`), Telugu (`te`), Malayalam (`ml`), and Kannada (`kn`) — with static UI translations, native-script language detection, pre-seeded translated disease records and FAQs, and optional live translation via Gemini, OpenAI, or LibreTranslate.
- **Non-diagnostic scope & limitations:** Arogya AI is strictly an awareness tool. It does **not** diagnose illnesses, prescribe medications, suggest dosages, or replace licensed medical professionals. Emergency symptoms trigger immediate helpline instructions (**112** national emergency, **108** ambulance, and **14416** Tele-MANAS for mental health crises in India).

---

## 2. Main Features

### User Features (`arogya-ai-frontend/frontend/`)

- **User Registration & Login:** Supports mobile-number registration with OTP verification (optional email and optional password), mobile + OTP login, mobile + password login, and legacy email + password login.
- **Six-Language Support:** Full interface and disease-awareness support in **English**, **Tamil**, **Hindi**, **Telugu**, **Malayalam**, and **Kannada**, with automatic Unicode script detection on chat inputs.
- **Hybrid AI Chatbot:** Natural-language Q&A backed by verified SQLite records, conversation context history, source citations, and emergency warning notices.
- **Local NLP Fallback:** Works offline without Gemini/OpenAI API keys using preprocessing, tokenization, keyword matching, TF-IDF, and cosine similarity.
- **Disease Information Directory:** Searchable, category-filterable directory of 10 seeded diseases (**Dengue, Malaria, Diabetes, Hypertension, Tuberculosis, Typhoid, Influenza, Cholera, Chickenpox, Chikungunya**) with detail modals and a clearly labelled English offline reference banner if the backend is unreachable.
- **Prevention & About Pages:** Dedicated prevention tips (`prevention.html`) and project overview/limitations/contact (`about.html`).
- **Warning Signs & Emergency Guidance:** Multi-language detection of urgent warning signs (both client-side and server-side) displaying immediate emergency instructions before or alongside answers.
- **Chat History:** Private, authenticated conversation storage (`history.html`) allowing users to view and delete only their own chats, plus a device-local sidebar list in `chatbot.html`.
- **Voice Input & Text-to-Speech:** Browser-based Web Speech API microphone input and read-aloud output in `chatbot.html` (`js/voice.js`), plus modular backend STT (`POST /api/voice`) and TTS (`POST /api/voice/speak`) endpoints.
- **User Feedback & Ratings:** Inline 1–5 star rating buttons on chatbot responses saved via `POST /api/feedback`.

### Admin Features (Separate Portal: `admin-dashboard/`)

Accessible only through a **dedicated admin login page** (`login.html`) backed by role-based access control (`role="admin"`, `admins` profile row, and `auth_scope="admin"` session tokens):

- **Overview & Key Counts:** Total registered users, phone-verified users, active users (last 30 days), total conversations, daily/weekly/monthly question counts, and emergency alerts.
- **Usage & Language Analytics:** Interactive Chart.js graphs and tables for 14-day daily usage, 8-week weekly usage, 6-month monthly usage, user registration trends, and counts across all 6 languages.
- **Disease Insights:** Most frequently searched/asked diseases (across search, detail views, and chat), catalog breakdown by category, and unmatched queries.
- **Conversation Statistics:** Aggregated conversation counts, average messages per conversation, emergency detections, and anonymized frequently asked questions (separated from individual user identities).
- **AI API Performance & Fallback Monitoring:** Gemini and OpenAI attempt counts, success/failure rates, average latency (ms), failure breakdown by error type, direct local NLP responses, and automatic NLP fallback counts. Unavailable metrics are returned as `null` and displayed as **N/A** (never dummy zeros).
- **User Feedback Monitoring:** Total feedback submissions, average rating, 1–5 star distribution chart, and recent feedback comments.
- **User Management View:** Masked user directory (`phone_masked`) displaying verification status, role, language, conversation count, and last active timestamp (viewing logs an audit event).
- **Knowledge Base Management (CRUD):** Add, edit, and delete **diseases**, **FAQs**, **health information entries**, **trusted sources**, and **supported languages** (NLP index automatically refreshes on mutation).
- **Privacy-Aware Conversation Moderation & Retention:** Session queue exposes metadata only (no message text). Inspecting or deleting a conversation requires the `moderation` permission and a written reason (minimum 5 characters), permanently logged in `admin_activity_logs`. Includes retention preview and explicitly confirmed purge controls.
- **Admin Activity Audit Logs:** Immutable log of admin logins, failed logins, user list access, content updates, conversation reviews, deletions, and retention purges.

---

## 3. System Architecture

### User Chatbot Workflow

```mermaid
flowchart LR
    U["User"] --> FE["User Frontend (HTML/CSS/JS :8000)"]
    FE -->|"REST JSON + Bearer Token"| API["Flask REST API (:5000)"]
    API --> AUTH["Auth & Safety Layer (OTP / Bcrypt / Safety Checks)"]
    AUTH --> LANG["Language Detection & Translation"]
    LANG --> NLP["Local NLP Engine (TF-IDF + Cosine Similarity)"]
    NLP --> DB[("SQLite Database (SQLAlchemy ORM)")]
    NLP -->|"Sufficient Confidence"| RESP["Safety Guard & Disclaimer"]
    NLP -->|"Needs Flexible Reasoning"| LLM["AI API (Gemini / OpenAI)"]
    LLM -->|"On Failure / Unconfigured"| NLP
    LLM --> RESP
    RESP -->|"Persist History & Telemetry"| DB
    RESP --> FE
```

### Separate Admin Monitoring Workflow

```mermaid
flowchart LR
    A["Administrator"] --> AFE["Admin Portal (admin-dashboard :8001)"]
    AFE -->|"POST /api/admin/login"| AAUTH["Admin Auth & RBAC (auth_scope='admin')"]
    AAUTH --> API["Monitoring, Moderation & CRUD APIs"]
    API --> AUDIT["Admin Activity Logger"]
    API --> DB[("SQLite Database (Analytics / Telemetry / Audit)")]
    AUDIT --> DB
    API --> AFE
```

- **User portal** (`arogya-ai-frontend/frontend/`) runs on port `8000` and uses `phc_token` storage.
- **Admin portal** (`admin-dashboard/`) runs separately on port `8001` and uses isolated `sessionStorage` (`phc_admin_token`).
- Administrators cannot sign in through user login endpoints (`403`), and ordinary users cannot sign in through `/api/admin/login` (`401`).

---

## 4. Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| User Frontend | HTML5, CSS3, JavaScript (ES6+), Font Awesome (CDN) | Responsive light-theme user portal with 6-language UI (`language.js`), fetch wrapper (`api.js`), and no build step |
| Admin Dashboard | HTML5, CSS3, JavaScript (ES6+), Chart.js 4.4 (CDN), Font Awesome (CDN) | Isolated monitoring dashboard with charts, tables, moderation modal, and graceful table fallback if CDN is offline |
| Backend Framework | Python 3.11+ (verified on 3.13.14), Flask 3.1+, Flask-CORS, Flask-Limiter | Modular REST API with CORS restrictions and per-endpoint rate limiting |
| Security & Auth | Flask-Bcrypt, HMAC-SHA256, `secrets`, opaque DB-backed tokens | Bcrypt password hashing, secure OTP hashing, session revocation, RBAC, HTTP security headers |
| Database & ORM | SQLite, SQLAlchemy 2.x, Flask-SQLAlchemy | Relational storage with foreign keys (`PRAGMA foreign_keys=ON`), indexes, and idempotent in-place migrations |
| Local NLP Engine | Scikit-learn (`TfidfVectorizer`, `cosine_similarity`), NumPy | Offline word + char-ngram TF-IDF retrieval, keyword/alias matching, and intent detection |
| External AI APIs | Google Gemini (`google-genai`), OpenAI (`openai`) | Optional context-grounded natural-language generation with automatic fallback to local NLP |
| Translation | Stored SQLite translations + optional Gemini / OpenAI / LibreTranslate | Native multilingual content for 6 Indian languages without falsely claiming English text is translated |
| SMS / OTP Delivery | Configurable REST integration (`twilio`, `fast2sms`, `msg91`, `webhook`) | Mobile number OTP verification configured via `.env` |
| Voice Processing | Browser Web Speech API + backend `SpeechRecognition` / `gTTS` / OpenAI Whisper & TTS | Client-side mic/read-aloud plus modular server-side STT/TTS endpoints |
| Config & WSGI | `python-dotenv`, Waitress | `.env` loading and Windows-compatible production WSGI server (`gunicorn` recommended on Linux/macOS) |
| Testing | Pytest, pytest-cov | Automated API, security, NLP, OTP, migration, and analytics test suite |

---

## 5. Project Folder Structure

```text
Healthcare-project/
├── README.md                              # Complete project documentation (this file)
│
├── arogya-ai-frontend/
│   └── frontend/                          # User-facing web application (port 8000)
│       ├── index.html                     # Landing page
│       ├── chatbot.html                   # AI chatbot workspace (mic, read-aloud, ratings)
│       ├── diseases.html                  # Searchable disease directory + detail modal
│       ├── prevention.html                # General prevention tips page
│       ├── login.html                     # Mobile OTP / Mobile Password / Email login
│       ├── register.html                  # Mobile registration + OTP verification step
│       ├── history.html                   # Authenticated user chat history
│       ├── about.html                     # About, limitations, and contact info
│       ├── admin.html                     # Redirect notice to separate admin portal (:8001)
│       ├── README.md                      # Original frontend notes
│       ├── assets/
│       │   ├── icons/logo.svg
│       │   └── images/hero-illustration.svg
│       ├── css/
│       │   ├── style.css                  # Design tokens, shared layout & components
│       │   ├── chatbot.css                # Chat workspace styling
│       │   ├── dashboard.css              # Legacy dashboard layout styles
│       │   └── responsive.css             # Responsive breakpoint overrides
│       └── js/
│           ├── api.js                     # Centralized Fetch wrapper & API_BASE_URL
│           ├── language.js                # 6-language UI translation strings & state
│           ├── main.js                    # Shared header/footer, modals, toasts, API status
│           ├── voice.js                   # Web Speech API STT & TTS helper
│           ├── chatbot.js                 # Chat UI, emergency banner, copy, listen, 1–5★ rating
│           ├── auth.js                    # Phone OTP, Phone+PW, Email login & registration
│           ├── diseases.js                # Directory fetch, filters, modal & offline reference
│           ├── history.js                 # Server history list, open, and delete
│           └── admin.js                   # Legacy admin client script (superseded by admin-dashboard/)
│
├── admin-dashboard/                       # Separate Admin Monitoring Portal (port 8001)
│   ├── login.html                         # Dedicated administrator login page
│   ├── index.html                         # Monitoring dashboard, charts, moderation & CRUD
│   ├── README.md                          # Admin portal quick-start guide
│   ├── css/admin.css                      # Admin dashboard styles
│   └── js/
│       ├── admin-api.js                   # Isolated admin API client (phc_admin_token)
│       ├── admin-auth.js                  # Admin login logic
│       └── admin-dashboard.js             # Charts, analytics tables, moderation, audit & KB CRUD
│
└── backend/                               # Flask REST API & AI/NLP backend (port 5000)
    ├── app.py                             # Local development server entry point
    ├── config.py                          # Environment-based configuration classes
    ├── create_admin.py                    # Interactive CLI to create/update an admin securely
    ├── requirements.txt                   # Python dependencies
    ├── .env.example                       # Configuration template (no real secrets)
    ├── README.md                          # Backend-specific setup reference
    ├── database/
    │   └── public_health.db               # SQLite database (auto-created, migrated & seeded)
    ├── app/
    │   ├── __init__.py                    # Flask app factory, CORS, security headers, errors
    │   ├── extensions.py                  # db, bcrypt, cors, limiter, SQLite FK pragma
    │   ├── auth_utils.py                  # Validation, phone normalization, session & RBAC decorators
    │   ├── models.py                      # All 22 SQLAlchemy ORM tables & helpers
    │   ├── migrate.py                     # Idempotent in-place SQLite schema migration script
    │   ├── seed.py                        # Idempotent DB seeder (10 diseases, sources, FAQs)
    │   ├── seed_data_translations.py      # Native TA/HI/TE/ML/KN translations for all 10 diseases
    │   ├── routes/
    │   │   ├── health.py                  # GET /api/health
    │   │   ├── auth.py                    # Phone OTP, login, register, profile, password reset
    │   │   ├── chat.py                    # POST /api/chat
    │   │   ├── diseases.py                # Public search/list/detail & admin CRUD
    │   │   ├── history.py                 # Private user chat session endpoints
    │   │   ├── feedback.py                # POST /api/feedback
    │   │   ├── voice.py                   # POST /api/voice & /api/voice/speak
    │   │   └── admin.py                   # Separate admin login, analytics, moderation, logs, CRUD
    │   └── services/
    │       ├── chatbot.py                 # Hybrid NLP + AI orchestrator & telemetry writer
    │       ├── nlp_engine.py              # TF-IDF, cosine similarity, keywords, intents
    │       ├── ai_provider.py             # Gemini & OpenAI clients with attempt telemetry
    │       ├── language_detection.py      # Indic Unicode script & romanized detection
    │       ├── translation.py             # Gemini / OpenAI / LibreTranslate translation service
    │       ├── safety.py                  # Emergency, self-harm, diagnosis/prescription guards
    │       ├── sms.py                     # Twilio / Fast2SMS / MSG91 / Webhook SMS delivery
    │       ├── otp.py                     # CSPRNG OTP, HMAC hash, expiry, cooldown, lockouts
    │       ├── audit.py                   # Admin audit logs, disease logs, AI telemetry, rollups
    │       └── voice.py                   # STT (Whisper/Gemini/SpeechRecognition) & TTS (OpenAI/gTTS)
    └── tests/
        ├── conftest.py                    # Isolated in-memory SQLite fixtures
        ├── test_auth.py                   # Auth, hashing, logout revocation, CORS, forgot-pw
        ├── test_chat.py                   # NLP, 6 languages, safety, LLM fallback, history, voice
        ├── test_diseases.py               # Listing, search, multilingual detail, admin CRUD
        ├── test_admin.py                  # RBAC, stats, masked users, KB CRUD
        └── test_upgrade.py                # Phone OTP, admin isolation, analytics, moderation, migration
```

---

## 6. Installation and Setup

Commands below use **Windows PowerShell** (tested on Python 3.13.14). On macOS/Linux, replace `.venv\Scripts\Activate.ps1` with `source .venv/bin/activate` and `Copy-Item` with `cp`.

### 1. Clone or Download the Project
Place/clone the repository locally and open a terminal inside `Healthcare-project/`.

### 2. Verify Python (3.11+)
```powershell
python --version
# or on Windows with multiple installs:
py -3.13 --version
```

### 3. Create and Activate a Virtual Environment
```powershell
cd backend
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
```

### 4. Install Requirements
```powershell
pip install -r requirements.txt
```

### 5. Configure Environment Variables
```powershell
Copy-Item .env.example .env
```
Open `backend/.env` and set a strong random `SECRET_KEY`.

### 6. Initialize / Migrate & Seed the Database
```powershell
python -m app.migrate
python -m app.seed
```
- `app.migrate` safely upgrades any existing SQLite schema in place without losing rows.
- `app.seed` idempotently populates the 6 languages, 13 trusted sources, 10 diseases with symptoms/prevention/warning signs, 50 native translations, 9 multilingual FAQs, and 3 health guides.

### 7. Configure AI API Credentials (Optional)
In `backend/.env`, add `GEMINI_API_KEY` and/or `OPENAI_API_KEY` and leave `AI_PROVIDER=auto`. Leave them blank to run purely on the local Python NLP engine.

### 8. Configure SMS Provider Credentials for OTP (Required for Live Phone OTP)
In `backend/.env`, choose `SMS_PROVIDER` (`twilio`, `fast2sms`, `msg91`, or `webhook`) and fill in the matching credentials shown in [Environment Variables](#7-environment-variables). When `SMS_PROVIDER=none`, OTP endpoints fail cleanly with HTTP `503` without leaking codes.

### 9. Create the First Admin Account Securely
```powershell
python create_admin.py
```
Uses `getpass` (hidden password prompt) and creates or promotes an administrator with a bcrypt-hashed password and an `admins` permissions row (default `all`, or scoped such as `analytics`).

### 10. Start the Flask Backend (`http://127.0.0.1:5000`)
```powershell
cd backend
.venv\Scripts\Activate.ps1
python app.py
```

### 11. Run the User Frontend (`http://127.0.0.1:8000`) & Admin Portal (`http://127.0.0.1:8001`)
Open two additional terminals from the project root:

```powershell
# Terminal 2 — User Chatbot Portal
cd arogya-ai-frontend\frontend
python -m http.server 8000
```

```powershell
# Terminal 3 — Separate Admin Monitoring Dashboard
cd admin-dashboard
python -m http.server 8001
```

### 12. Open in Browser
- **User Portal:** `http://127.0.0.1:8000/index.html`
- **Admin Login & Monitoring Dashboard:** `http://127.0.0.1:8001/login.html`

> **Production Note:** Set `FLASK_ENV=production`, a strong `>=32`-char `SECRET_KEY`, `COOKIE_SECURE=true`, HTTPS `CORS_ORIGINS` (no `*`), and serve via `waitress-serve --host=0.0.0.0 --port=5000 app:app` (Windows) or Gunicorn behind an HTTPS reverse proxy (Linux/macOS). Update `API_BASE_URL` in `arogya-ai-frontend/frontend/js/api.js` and `ADMIN_API_BASE_URL` in `admin-dashboard/js/admin-api.js`.

---

## 7. Environment Variables

Template from `backend/.env.example` (placeholders only — never commit real keys or `.env`):

```env
# Flask & Server
FLASK_ENV=development
SECRET_KEY=replace-with-a-long-random-secret-key
HOST=127.0.0.1
PORT=5000

# SQLite Database
DATABASE_URL=sqlite:///database/public_health.db

# CORS (user portal :8000 + admin portal :8001)
CORS_ORIGINS=http://127.0.0.1:8000,http://localhost:8000,http://127.0.0.1:8001,http://localhost:8001,http://127.0.0.1:5500,http://localhost:5500

# Session & Cookies
TOKEN_EXPIRY_HOURS=24
COOKIE_SECURE=false
COOKIE_SAMESITE=Lax

# Rate Limiting
RATE_LIMIT_DEFAULT=120 per minute
RATE_LIMIT_AUTH=15 per minute
RATE_LIMIT_OTP_SEND=5 per minute
RATE_LIMIT_CHAT=30 per minute
RATE_LIMIT_VOICE=15 per minute
RATELIMIT_STORAGE_URI=memory://

# OTP Configuration
OTP_EXPIRY_SECONDS=300
OTP_MAX_ATTEMPTS=5
OTP_RESEND_COOLDOWN_SECONDS=60
OTP_MAX_SENDS_PER_HOUR=5
OTP_PEPPER=
DEFAULT_COUNTRY_CODE=+91

# SMS Provider: twilio | fast2sms | msg91 | webhook | none
SMS_PROVIDER=none
SMS_TIMEOUT_SECONDS=15
TWILIO_ACCOUNT_SID=
TWILIO_AUTH_TOKEN=
TWILIO_FROM_NUMBER=
FAST2SMS_API_KEY=
FAST2SMS_SENDER_ID=TXTIND
MSG91_AUTH_KEY=
MSG91_TEMPLATE_ID=
SMS_WEBHOOK_URL=
SMS_WEBHOOK_TOKEN=

# Default Retention Window (days)
DEFAULT_RETENTION_DAYS=90

# Hybrid AI Engine: auto | gemini | openai | local
AI_PROVIDER=auto
NLP_CONFIDENCE_THRESHOLD=0.58
NLP_CONTEXT_MIN_SCORE=0.14
MAX_HISTORY_TURNS=6
AI_TIMEOUT_SECONDS=20
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.5-flash
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4o-mini

# Translation: auto | gemini | openai | libretranslate | none
TRANSLATION_PROVIDER=auto
LIBRETRANSLATE_URL=
LIBRETRANSLATE_API_KEY=

# Voice
VOICE_STT_PROVIDER=auto
VOICE_TTS_PROVIDER=auto
MAX_AUDIO_UPLOAD_MB=10

# Optional Seed Admin Defaults (override or use create_admin.py)
SEED_ADMIN_NAME=Public Health Admin
SEED_ADMIN_EMAIL=admin@arogya.local
SEED_ADMIN_PASSWORD=

# Optional SMTP for Password Reset Emails
SMTP_HOST=
SMTP_PORT=587
SMTP_USERNAME=
SMTP_PASSWORD=
SMTP_FROM_EMAIL=
FRONTEND_RESET_URL=http://127.0.0.1:8000/login.html
```

---

## 8. Authentication System

- **User Registration (`POST /api/auth/register`):** Validates full name, mobile number (normalized to E.164, default `+91`), optional email, optional password (minimum 8 characters, at least one letter and one number), and preferred language. Always assigns `role="user"` and leaves the account inactive (`is_active=False`, `is_phone_verified=False`) until OTP verification completes. Legacy email-only registration (`POST /api/register`) remains supported.
- **OTP Generation & Expiration:** Uses Python's `secrets.randbelow` for a 6-digit code, hashes it with **HMAC-SHA256** bound to `phone_number:purpose:otp` (keyed by `OTP_PEPPER` or `SECRET_KEY`), delivers it via the configured SMS provider, and never returns or logs plaintext OTPs. Default expiry is **5 minutes** (`300s`).
- **OTP Verification & Brute-Force Protection:** Uses `hmac.compare_digest` for constant-time checking, enforces a maximum attempt limit (default `5`), invalidates consumed/expired/locked OTPs, enforces a resend cooldown (default `60s`), caps sends per hour (default `5`), and applies Flask-Limiter rate limits.
- **User Login (`POST /api/auth/login` / `POST /api/login`):** Supports **Phone + OTP**, **Phone + Password**, and **Email + Password**. Blocks administrator accounts (`403`) from signing in through user endpoints.
- **Password Hashing:** All user and admin passwords are hashed with **Flask-Bcrypt** (`$2b$...`). Plain-text passwords are never stored or returned.
- **Admin Authentication & RBAC:** Separate `POST /api/admin/login` verifies `role="admin"`, an active `admins` record, and bcrypt password hash, issuing a token tagged `auth_scope="admin"`. Admin routes check both role and `auth_scope` (plus granular permissions such as `moderation` on conversation inspection, deletion, and retention purge).
- **Session / Token Handling & Logout:** Issues opaque random tokens (`secrets.token_urlsafe(32)`) whose SHA-256 hashes are stored in `user_sessions` (sent via `Authorization: Bearer <token>` and HttpOnly cookie). Logout (`POST /api/auth/logout`, `POST /api/logout`, `POST /api/admin/logout`) marks the session `revoked=True` server-side.

---

## 9. API Documentation

Base URL (local): `http://127.0.0.1:5000`

### Health, Chatbot, Feedback & Voice

| Method | Endpoint | Purpose | Auth Required |
|---|---|---|---|
| `GET` | `/api/health` | Server, DB, AI provider, and SMS provider readiness (no secrets) | No |
| `POST` | `/api/chat` | Hybrid NLP + AI health awareness chatbot | Optional (owner-checked if session is private) |
| `POST` | `/api/feedback` | Submit 1–5 star rating and optional comment | Optional |
| `POST` | `/api/voice` | Speech-to-text (`multipart/form-data` `audio` or JSON `audio_base64`) | No |
| `POST` | `/api/voice/speak` | Text-to-speech (`audio/mpeg` or JSON `format: "json"`) | No |

### Authentication & Profile

| Method | Endpoint | Purpose | Auth Required |
|---|---|---|---|
| `POST` | `/api/auth/register` | Register with mobile number (+ optional email/password) and send OTP | No |
| `POST` | `/api/auth/send-otp` | Send/resend OTP for `registration` or `login` | No |
| `POST` | `/api/auth/verify-otp` | Verify OTP, activate account, and issue user Bearer token | No |
| `POST` | `/api/auth/login` | Login with Phone+OTP, Phone+Password, or Email+Password | No |
| `POST` | `/api/auth/logout` | Revoke active user session token | Optional |
| `POST` | `/api/register` | Legacy email+password registration (delegates if phone-only) | No |
| `POST` | `/api/login` | Legacy alias of `/api/auth/login` | No |
| `POST` | `/api/logout` | Legacy alias of `/api/auth/logout` | Optional |
| `GET` / `PUT` | `/api/profile` (alias `/api/auth/profile`) | View or update authenticated user's name/language | User token |
| `POST` | `/api/forgot-password` | Non-enumerating password reset request (sends mail if SMTP set) | No |
| `POST` | `/api/reset-password` | Complete reset with one-time token and revoke active sessions | No |

### Diseases & Chat History

| Method | Endpoint | Purpose | Auth Required |
|---|---|---|---|
| `GET` | `/api/diseases` | List diseases (supports `?lang=`, `?q=`, `?category=`) | No |
| `GET` | `/api/diseases/search?q=<term>` | Search across English & translated diseases (logged for analytics) | No |
| `GET` | `/api/disease/<id_or_slug>` (alias `/api/diseases/<id_or_slug>`) | Get full localized disease record | No |
| `POST` | `/api/diseases` | Create a disease | Admin token |
| `PUT` | `/api/diseases/<id_or_slug>` | Update a disease | Admin token |
| `DELETE` | `/api/diseases/<id_or_slug>` | Delete a disease | Admin token |
| `GET` | `/api/history` | List authenticated user's own chat sessions | User token |
| `POST` | `/api/history/new` | Create a new private chat session | User token |
| `GET` | `/api/history/<session_identifier>` | Retrieve one private session (owner only) | User token |
| `DELETE` | `/api/history/<session_identifier>` | Delete one private session (owner only) | User token |

### Separate Admin Authentication, Analytics, Moderation & CRUD

| Method | Endpoint | Purpose | Auth Required |
|---|---|---|---|
| `POST` | `/api/admin/login` | Dedicated admin login (issues `auth_scope="admin"` token) | No (admin creds) |
| `POST` | `/api/admin/logout` | Revoke admin session and write audit entry | Admin token |
| `GET` | `/api/admin/me` | Current administrator profile and permissions | Admin token |
| `GET` | `/api/admin/dashboard` | Summary KPIs, masked recent users, availability flags | Admin token |
| `GET` | `/api/admin/stats` (alias `/api/admin/statistics`) | Aggregated numeric statistics | Admin token |
| `GET` | `/api/admin/analytics` | Daily/weekly/monthly usage, registrations, 6-language counts | Admin token |
| `GET` | `/api/admin/disease-statistics` | Top searched/asked diseases, unmatched queries, categories | Admin token |
| `GET` | `/api/admin/chat-statistics` | Anonymized top questions, counts, emergency detections | Admin token |
| `GET` | `/api/admin/ai-performance` | Gemini/OpenAI success/failure/latency & NLP fallback (`?days=`) | Admin token |
| `GET` | `/api/admin/feedback` | Average rating, 1–5 star distribution, recent feedback | Admin token |
| `GET` | `/api/admin/users` | Masked user list (logged to audit trail) | Admin token |
| `GET` | `/api/admin/moderation/conversations` | Metadata-only queue (`?emergency=true`) | Admin (`moderation`) |
| `POST` | `/api/admin/moderation/conversations/<session_id>/review` | View transcript with mandatory `reason` (≥5 chars), logged | Admin (`moderation`) |
| `DELETE` | `/api/admin/moderation/conversations/<session_id>` | Delete conversation with mandatory `reason`, logged | Admin (`moderation`) |
| `POST` | `/api/admin/retention/preview` | Count conversations older than `retention_days` | Admin (`moderation`) |
| `POST` | `/api/admin/retention/purge` | Delete expired conversations (`confirm: true` + `reason`), logged | Admin (`moderation`) |
| `GET` | `/api/admin/audit-logs` | View admin activity trail (`?action=`) | Admin token |
| `GET/POST/PUT/DELETE` | `/api/admin/diseases` (`/<id_or_slug>`) | Manage disease records | Admin token |
| `GET/POST/PUT/DELETE` | `/api/admin/faqs` (`/<faq_id>`) | Manage multilingual FAQs | Admin token |
| `GET/POST/PUT/DELETE` | `/api/admin/health-info` (`/<info_id>`) | Manage general health info guides | Admin token |
| `GET/POST/PUT/DELETE` | `/api/admin/sources` (`/<source_id>`) | Manage trusted `http(s)` reference sources | Admin token |
| `GET/POST/PUT/DELETE` | `/api/admin/languages` (`/<lang_id>`) | Manage supported language entries | Admin token |

### Example Requests & Responses

**Chat (`POST /api/chat`)**
```json
// Request
{
  "message": "What are the symptoms of dengue?",
  "language": "en",
  "session_id": "session_123"
}

// Response shape
{
  "success": true,
  "reply": "**Common Symptoms of Dengue**\n- Sudden high fever\n...\n\n*This chatbot provides general public health awareness information only. It does not replace professional medical consultation, diagnosis or treatment.*",
  "message_id": 2,
  "language": "en",
  "detected_language": "en",
  "language_confidence": 1.0,
  "translated": true,
  "sources": [{ "title": "WHO — Dengue and Severe Dengue", "name": "WHO — Dengue and Severe Dengue", "url": "https://www.who.int/news-room/fact-sheets/detail/dengue-and-severe-dengue" }],
  "session_id": "session_123",
  "emergency": false,
  "safety_flags": [],
  "engine": "nlp",
  "disclaimer": "This chatbot provides general public health awareness information only. It does not replace professional medical consultation, diagnosis or treatment."
}
```

**Phone Registration (`POST /api/auth/register`)**
```json
// Request
{
  "name": "Karthik R",
  "phone_number": "9876543210",
  "password": "Password9",
  "language": "ta"
}

// Response shape (HTTP 201 when SMS provider delivers; HTTP 503 when SMS_PROVIDER=none)
{
  "success": true,
  "message": "Verification OTP sent to +91******3210. Verify to activate your account.",
  "requires_verification": true,
  "otp_sent": true,
  "phone_number": "+919876543210",
  "phone_masked": "+91******3210",
  "expires_in_seconds": 300,
  "resend_cooldown_seconds": 60
}
```

---

## 10. Database Design

SQLite database (`backend/database/public_health.db`) managed with SQLAlchemy ORM and SQLite foreign keys enabled (`PRAGMA foreign_keys=ON`). Contains **22 tables**:

| Group | Table | Key Purpose & Relationships |
|---|---|---|
| Auth & Identity | `users` | Accounts (`email` and `password_hash` nullable for phone-only users, unique `phone_number`, `is_phone_verified`, `role`, `preferred_language`, `is_active`, `last_active_at`) |
| | `admins` | 1-to-1 extension of `users` storing `title`, comma-separated `permissions`, and `last_login_at` |
| | `user_sessions` | Opaque session token hashes (`token_hash`), `auth_scope` (`user` / `admin`), expiry, and revocation flag |
| | `otp_verifications` | HMAC-SHA256 `otp_hash`, `purpose`, `attempts`, `max_attempts`, `consumed`, `expires_at`, `sms_provider` |
| | `password_reset_tokens` | One-time hashed reset tokens with expiry and `used` flag |
| Health Knowledge | `languages` | Supported languages (`en`, `ta`, `hi`, `te`, `ml`, `kn`) with native names and BCP-47 speech codes |
| | `sources` | Verified references (WHO, MoHFW, NCVBDC, NTEP) |
| | `diseases` | 10 core diseases (`slug`, `name`, `category`, `description`, `overview`, `causes`) |
| | `disease_translations` | Unique `(disease_id, language_code)` native translations for Tamil, Hindi, Telugu, Malayalam, Kannada |
| | `symptoms` | Ordered disease symptoms (`disease_id` FK) |
| | `prevention` | Ordered prevention steps (`disease_id` FK) |
| | `warning_signs` | Ordered red-flag warning signs (`disease_id` FK, `is_emergency`) |
| | `disease_sources` | Many-to-many join table linking `diseases` ↔ `sources` |
| | `faqs` | Multilingual FAQs optionally linked to `diseases` and `sources` |
| | `health_info` | General public health guides (e.g., hand hygiene, safe water, Indian emergency numbers) |
| Conversations | `chat_sessions` | Conversation metadata (`session_id`, nullable `user_id` FK, `title`, `language`, `retained_until`) |
| | `chat_messages` | Messages (`session_pk` FK, `role`, `content`, `language`, `detected_language`, `engine`, `emergency`, `safety_flags_json`, `sources_json`) |
| Monitoring & Audit | `user_feedback` | 1–5 star ratings and comments linked optionally to `users` and `chat_messages` |
| | `admin_activity_logs` | Immutable audit records (`admin_user_id`, `admin_email`, `action`, `target_type`, `target_id`, `reason`, `details_json`, `ip_address`) |
| | `disease_search_logs` | Tracks disease searches, detail views, and chat disease matches (`source`: `search` / `detail` / `chat`) |
| | `ai_telemetry_logs` | External AI API attempts/outcomes (`success` / `failure` / `fallback`), latency (ms), and error type |
| | `usage_daily_stats` | Per-date rollups for messages, sessions, new/active users, AI outcomes, NLP fallbacks, and ratings |

---

## 11. AI and NLP Working

The chatbot executes a 10-step hybrid pipeline in `backend/app/services/chatbot.py`:

1. **Input Language Detection:** Unicode script ranges detect Tamil, Hindi (Devanagari), Telugu, Malayalam, and Kannada; lightweight romanized hints handle transliterated phrases, falling back to English (`language_detection.py`).
2. **Session Ownership Check:** Verifies the caller owns any existing private `chat_session` before reading or writing messages.
3. **Pre-Generation Safety Checks:** Scans input across all 6 languages for acute emergencies (`112`/`108`), self-harm (`Tele-MANAS: 14416`), diagnosis requests, and medicine/dosage requests (`safety.py`). Self-harm messages return immediate crisis support.
4. **Cross-Lingual Query Translation (Optional):** When input is non-English and a translation provider is configured, translates the question to English to broaden retrieval coverage.
5. **Local Python NLP Retrieval (`nlp_engine.py`):** Preprocesses text while preserving Indic Unicode blocks (`\u0900-\u0D7F`), detects query intent (`symptoms`, `prevention`, `causes`, `warning_signs`), matches disease aliases/keywords, and ranks diseases/FAQs/health guides using a weighted blend of **word-ngram (1–2) TF-IDF + char-ngram (3–5) TF-IDF cosine similarity** (`0.65 * word + 0.35 * char`).
6. **Hybrid Routing:** Returns the verified local NLP answer when confidence meets `NLP_CONFIDENCE_THRESHOLD` (or for greetings). When lower confidence, follow-up context, or explicit `AI_PROVIDER=gemini|openai` applies, invokes Gemini or OpenAI with retrieved database context and recent chat turns.
7. **Automatic Local NLP Fallback:** If external AI APIs are unconfigured, time out, or raise errors, the engine seamlessly falls back to the local NLP response and records a `fallback` entry in `ai_telemetry_logs`.
8. **Post-Generation Safety Validation:** Filters unsafe LLM output (e.g., direct diagnoses or `mg`/`ml` dosage instructions) and replaces it with safe refusal notices.
9. **Honest Response Language Handling:** Serves native pre-seeded translations directly for diseases/FAQs. If a reply language differs from the requested language and no live translation provider succeeds, it appends an explicit note stating the answer is in English rather than mislabelling it as translated.
10. **Persistence & Telemetry:** Saves both messages to SQLite, records the localized medical disclaimer, logs AI/NLP telemetry, and logs matched disease topics for analytics.

---

## 12. Health Safety and Privacy

- **Awareness Only:** Every response includes the disclaimer: *"This chatbot provides general public health awareness information only. It does not replace professional medical consultation, diagnosis or treatment."*
- **No Diagnosis or Prescriptions:** Explicitly refuses diagnosis requests, medicine recommendations, and dosage instructions on both input and post-generation checks.
- **Emergency Detection:** Acute red-flag symptoms (e.g., chest pain, trouble breathing, unconsciousness, bleeding, stroke, snake bite, poisoning, severe allergic reaction) trigger urgent instructions to call **112** / **108** or visit the nearest hospital.
- **Server-Side Secrets Only:** Gemini, OpenAI, SMS, and SMTP credentials live exclusively in `backend/.env` and are never exposed in frontend JavaScript or API responses.
- **Private User Data:** Chat history endpoints enforce strict ownership checks so users (and anonymous callers) can never read, append to, or delete another user's private session.
- **Masked Contacts & Audited Admin Access:** Admin user listings mask phone numbers by default (`+91******3210`). Accessing individual conversation transcripts requires the `moderation` permission and a written justification, permanently logged in `admin_activity_logs`.
- **Additional Protections:** Bcrypt password hashing, HMAC-hashed OTPs, parameterized ORM queries, `http(s)` URL validation for sources (blocks `javascript:`), restricted CORS origins, Flask-Limiter rate limits, and security response headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, HSTS in production).

---

## 13. Testing

Run the automated Pytest suite from inside `backend/`:

```powershell
cd backend
.venv\Scripts\Activate.ps1
pytest -v
```

### Verified Test Coverage

Last executed command: `backend\.venv\Scripts\python.exe -m pytest tests -v --tb=short` — **26 passed, 0 failed** (38.61s):

| Test File | What Is Verified |
|---|---|
| `tests/test_auth.py` | Health + CORS header, bcrypt hashing, role-escalation block, validation errors, login/profile/logout token revocation, non-enumerating forgot-password |
| `tests/test_chat.py` | Local NLP Q&A & WHO sources, invalid input rejection, non-fabrication on unknown queries, all 6 languages auto-detection + native replies, emergency/self-harm detection, diagnosis/prescription refusal, Gemini/OpenAI integration & NLP fallback (mocked), unsafe output guardrail, private history isolation, voice validation & STT/TTS (mocked) |
| `tests/test_diseases.py` | All 10 seeded diseases, multilingual lookup by ID/slug, English & Tamil search, admin-only create/update/delete + live NLP index refresh |
| `tests/test_admin.py` | Auth/RBAC enforcement on all admin endpoints, real stats & masked users, CRUD for sources (`javascript:` blocked), FAQs, health info, and languages |
| `tests/test_upgrade.py` | Phone registration & OTP lifecycle (no OTP leak, inactive until verified, attempt lockout, expiry, resend cooldown, login via OTP/password), separate admin vs user login isolation, `moderation` permission checks, audit logs, retention preview/purge, `null` (N/A) analytics on empty DB, feedback ratings, and in-place SQLite migration preserving existing rows |

> **Note on External Services:** Live Gemini, OpenAI, SMS provider, and STT/TTS API calls are tested with mocks when running offline without external API keys. Local SQLite persistence, NLP retrieval, security controls, and Waitress HTTP smoke checks (CORS on ports `8000` & `8001`, admin login separation, monitoring endpoints, logout revocation, and `503` when `SMS_PROVIDER=none`) were verified directly against `backend/database/public_health.db`.

---

## 14. Screenshots

Add genuine screenshots captured from your running local application inside a `docs/screenshots/` folder and link them below:

| Screen | Placeholder |
|---|---|
| Home Page | `<!-- ![Home Page](docs/screenshots/home.png) -->` |
| User Registration (Phone + OTP) | `<!-- ![User Registration](docs/screenshots/register.png) -->` |
| Phone OTP Login | `<!-- ![Phone OTP Login](docs/screenshots/login-otp.png) -->` |
| Chatbot Interface | `<!-- ![Chatbot Interface](docs/screenshots/chatbot.png) -->` |
| Disease Directory | `<!-- ![Disease Directory](docs/screenshots/diseases.png) -->` |
| Prevention Page | `<!-- ![Prevention Page](docs/screenshots/prevention.png) -->` |
| User Chat History | `<!-- ![User Chat History](docs/screenshots/history.png) -->` |
| Admin Login Portal | `<!-- ![Admin Login](docs/screenshots/admin-login.png) -->` |
| Admin Dashboard Overview | `<!-- ![Admin Dashboard](docs/screenshots/admin-dashboard.png) -->` |
| Admin Analytics Charts | `<!-- ![Admin Analytics Charts](docs/screenshots/admin-analytics.png) -->` |

---

## 15. Future Enhancements

- Expand language coverage beyond the current 6 languages to additional Indian languages (e.g., Marathi, Bengali, Gujarati, Odia, Punjabi).
- Add offline/on-device speech-to-text and natural Indic neural text-to-speech voices.
- Grow the verified knowledge base with seasonal advisories, maternal/child health, and immunization schedules from official health portals.
- Add exportable CSV/PDF reports and scheduled trend alerts in the Admin Monitoring Dashboard.
- Package the user portal as a Progressive Web App (PWA) or mobile application for low-bandwidth access.
- Further enhance screen-reader navigation, high-contrast themes, and keyboard shortcuts.
- Move from SQLite + in-memory rate limiting to PostgreSQL + Redis for multi-worker cloud deployments.

---

## 16. Project Information

- **Project Title:** AI-Based Public Health Chatbot for Disease Awareness (**Arogya AI**)
- **Classification:** Engineering Mini Project (Academic)
- **Description:** Full-stack multilingual public health awareness chatbot combining local TF-IDF NLP, optional Gemini/OpenAI APIs, safety guardrails, phone OTP authentication, and a separate role-protected Admin Monitoring Dashboard.
- **Core Stack:** HTML, CSS, JavaScript, Chart.js, Python, Flask, SQLite, SQLAlchemy, Scikit-learn, Google Gemini API, OpenAI API, Pytest.
- **Quick Start Summary (PowerShell):**
  1. Backend (`:5000`): `cd backend; .venv\Scripts\Activate.ps1; python app.py`
  2. User Portal (`:8000`): `cd arogya-ai-frontend\frontend; python -m http.server 8000`
  3. Admin Portal (`:8001`): `cd admin-dashboard; python -m http.server 8001`
  4. First Admin: `python create_admin.py` (inside `backend/`)
  5. Tests: `pytest -v` (inside `backend/`)
- **License:** No `LICENSE` file is currently included in this repository. It is provided as an academic engineering mini project; add an explicit license file (for example, MIT) before distributing or publishing publicly.
