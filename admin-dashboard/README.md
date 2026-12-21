# Arogya AI — Separate Admin Monitoring Dashboard

Dedicated administrator portal isolated from the user-facing chatbot frontend.

## Run Locally

Start the Flask backend first (`https://healthcare-project-9163.onrender.com/`), then serve this folder on port **8001**:

```powershell
cd admin-dashboard
python -m http.server 8001
```

Open: `http://127.0.0.1:8001/login.html`

## Create Your First Administrator Account

Run the interactive CLI helper inside `backend/` (uses `getpass` so passwords are never echoed or saved in shell history):

```powershell
cd backend
.venv\Scripts\Activate.ps1
python create_admin.py
```

## Features

- Dedicated admin login (`POST /api/admin/login`) using isolated `sessionStorage` token key (`phc_admin_token`)
- Real database metrics only (unavailable metrics display **N/A**, never fake zeros):
  - Registered users, verified phone users, active users (30d), total conversations
  - Daily, weekly, and monthly usage charts + user registration trends
  - All 6 languages breakdown (`English`, `Tamil`, `Hindi`, `Telugu`, `Malayalam`, `Kannada`)
  - Most searched / asked diseases & anonymized top questions
  - AI API success vs failure rates, latency, and local NLP fallback counts
  - User feedback ratings & distribution
- Privacy-aware moderation queue (metadata only; inspecting a transcript requires a written reason and logs who accessed it)
- Data retention preview & confirmed purge controls
- Immutable admin audit logs & knowledge base CRUD
