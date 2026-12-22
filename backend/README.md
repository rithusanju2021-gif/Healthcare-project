# Arogya AI — Public Health Chatbot Backend

Secure, modular Flask REST API powering the **Arogya AI** public health awareness chatbot (`arogya-ai-frontend/frontend/`) and the **separate Admin Monitoring Dashboard** (`admin-dashboard/`).

> **Medical Disclaimer:** This chatbot provides general public health awareness information only. It does not replace professional medical consultation, diagnosis or treatment.

---

## Core Capabilities

- **Phone Number + OTP Authentication:** Mobile registration (`POST /api/auth/register`), SMS OTP delivery (`POST /api/auth/send-otp`), constant-time HMAC-hashed OTP verification (`POST /api/auth/verify-otp`) with expiry, max attempts, resend cooldown, and hourly cap. Optional email and optional password login supported. Legacy email+password routes (`/api/register`, `/api/login`) remain compatible.
- **Separate Admin Auth & RBAC:** Dedicated `POST /api/admin/login` creating `admin`-scoped tokens stored separately from ordinary user sessions. Ordinary users cannot log into `/api/admin/login`; admins cannot log into user routes. Permission-gated moderation (`permissions='all'` or `'moderation'`).
- **Admin Monitoring & Analytics:** Real database metrics (SQLite locally, Supabase PostgreSQL in production) for users, daily/weekly/monthly usage, 6-language counts, top searched diseases, anonymized top questions, Groq (`openai/gpt-oss-120b`), Gemini & OpenAI success/failure/latency, local NLP fallback count, feedback ratings, and immutable admin audit logs. Unavailable statistics return `null` (rendered as **N/A**), never dummy zeros.
- **Privacy-Aware Moderation & Retention:** Session list returns metadata only (no message text). Inspecting a conversation requires a written reason (`>= 5` chars) and permanently logs the admin identity, target session, timestamp, IP, and reason. Includes retention preview & confirmed purge controls.
- **Hybrid AI & 6-Language Support:** Scikit-learn TF-IDF + cosine similarity local NLP engine + **Groq (`openai/gpt-oss-120b`)**, MedlinePlus Web Service retrieval, Google Gemini & OpenAI alternatives with automatic fallback and SSE streaming. Full native support for English, Tamil, Hindi, Telugu, Malayalam, and Kannada.
- **Safety & Voice:** Emergency warning detection (`112`/`108`), self-harm helpline (`Tele-MANAS: 14416`), diagnosis/prescription refusal, output guardrails, and modular STT/TTS voice endpoints.

---

## Installation & Setup (Windows PowerShell)

```powershell
cd backend
py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

### Database Migration (Upgrading an Existing Database)

Run the idempotent migration script to preserve all existing users, diseases, translations, and chats while adding phone/OTP, feedback, analytics, telemetry, and audit tables:

```powershell
python -m app.migrate
```

`app.py` also invokes `ensure_schema_migrated(app)` safely at startup.

### Configure SMS Provider (in `backend/.env`)

Set `SMS_PROVIDER` to one of:

| Provider | Required `.env` Keys |
|---|---|
| `twilio` | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM_NUMBER` |
| `fast2sms` | `FAST2SMS_API_KEY` (optional `FAST2SMS_SENDER_ID`) |
| `msg91` | `MSG91_AUTH_KEY`, `MSG91_TEMPLATE_ID` |
| `webhook` | `SMS_WEBHOOK_URL` (optional `SMS_WEBHOOK_TOKEN`) |
| `none` | Disabled (returns HTTP `503`; OTPs are **never** leaked or logged) |

OTP tuning keys: `OTP_EXPIRY_SECONDS=300`, `OTP_MAX_ATTEMPTS=5`, `OTP_RESEND_COOLDOWN_SECONDS=60`, `OTP_MAX_SENDS_PER_HOUR=5`, `OTP_PEPPER=...`, `DEFAULT_COUNTRY_CODE=+91`.

### Create the First Admin Account Securely

```powershell
python create_admin.py
```

The CLI uses `getpass` (hidden input) and writes a bcrypt-hashed password plus an `admins` profile row. Never hardcode admin passwords or allow self-registration with `role="admin"`.

---

## Running All 3 Services Together Locally

1. **Flask Backend (`http://127.0.0.1:5000`):**
   ```powershell
   cd backend
   .venv\Scripts\Activate.ps1
   python app.py
   ```
2. **User Portal (`http://127.0.0.1:8000`):**
   ```powershell
   cd arogya-ai-frontend\frontend
   python -m http.server 8000
   ```
3. **Separate Admin Monitoring Portal (`http://127.0.0.1:8001/login.html`):**
   ```powershell
   cd admin-dashboard
   python -m http.server 8001
   ```

---

## API Reference

### Authentication (User)
- `POST /api/auth/register` — `{name, phone_number, email?, password?, language?}` -> sends OTP, keeps account inactive until verified
- `POST /api/auth/send-otp` — `{phone_number, purpose: "registration"|"login"}`
- `POST /api/auth/verify-otp` — `{phone_number, otp, purpose}` -> activates account / returns Bearer token
- `POST /api/auth/login` — `{phone_number, otp}` OR `{phone_number, password}` OR `{email, password}`
- `POST /api/auth/logout` — revokes active token server-side
- `GET/PUT /api/profile` — authenticated user profile
- Legacy aliases: `POST /api/register`, `POST /api/login`, `POST /api/logout`, `POST /api/forgot-password`, `POST /api/reset-password`

### Chatbot, Feedback, Diseases, History, Voice
- `GET /api/health` — DB, AI provider, and SMS provider readiness (no secrets)
- `POST /api/chat` — `{message, language, session_id}` -> returns `reply`, `message_id`, `sources`, `emergency`, `engine`
- `POST /api/feedback` — `{rating (1-5), comment?, session_id?, message_id?, language?}`
- `GET /api/diseases?lang=<code>`, `GET /api/diseases/search?q=<q>&lang=<code>`, `GET /api/disease/<id_or_slug>?lang=<code>`
- `GET /api/history`, `POST /api/history/new`, `GET /api/history/<session_id>`, `DELETE /api/history/<session_id>`
- `POST /api/voice` (STT), `POST /api/voice/speak` (TTS)

### Separate Admin & Monitoring APIs (`admin`-scoped token required)
- `POST /api/admin/login`, `POST /api/admin/logout`, `GET /api/admin/me`
- `GET /api/admin/dashboard`, `GET /api/admin/stats` (`statistics`)
- `GET /api/admin/analytics` — daily/weekly/monthly usage, registrations, 6-language stats
- `GET /api/admin/disease-statistics` — top diseases, source breakdown, unmatched searches
- `GET /api/admin/chat-statistics` — anonymized top questions & usage summaries
- `GET /api/admin/ai-performance?days=<n>` — Groq, Gemini & OpenAI success/failure/latency & local NLP fallback
- `GET /api/admin/feedback` — average rating, 1–5 star distribution, recent comments
- `GET /api/admin/users` — masked user list (logged to audit trail)
- `GET /api/admin/moderation/conversations` — metadata only (`moderation` permission)
- `POST /api/admin/moderation/conversations/<session_id>/review` — requires `reason` (`>=5` chars), logged
- `DELETE /api/admin/moderation/conversations/<session_id>` — requires `reason`, logged
- `POST /api/admin/retention/preview`, `POST /api/admin/retention/purge` (`confirm: true` + `reason`)
- `GET /api/admin/audit-logs?action=<filter>`
- Knowledge base CRUD: `GET/POST/PUT/DELETE /api/admin/{diseases|faqs|health-info|sources|languages}`

---

## Testing

```powershell
cd backend
.venv\Scripts\Activate.ps1
pytest -v
```

Includes full coverage of phone/OTP security, admin/user scope separation, permission checks, analytics, AI telemetry, feedback, moderation audit logs, retention purges, and in-place SQLite schema migration.
