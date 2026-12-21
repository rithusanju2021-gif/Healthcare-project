# Arogya AI — Public Health Chatbot (frontend)

Plain HTML5 + CSS3 + JavaScript (ES6+). No framework, no build step. Icons: Font Awesome (CDN). Light theme only.

## Run the frontend

Serve the folder over HTTP (opening files directly can break voice input and storage):

```bash
cd frontend
python -m http.server 8000
# open http://127.0.0.1:8000/index.html
```

## Connect it to your Flask backend

1. Set the backend address in **`js/api.js`** (the only place it appears):
   ```js
   const API_BASE_URL = "https://healthcare-project-9163.onrender.com/";
   const CONTACT_EMAIL = "your-real-email@example.com";   // shown in footer / About
   ```
2. Enable CORS in Flask so the browser may call it from port 8000:
   ```python
   from flask_cors import CORS      # pip install flask-cors
   CORS(app, origins=["http://127.0.0.1:8000", "http://localhost:8000"])
   ```
3. Start Flask (`python app.py`). The footer and chat toolbar show **Server connected** when `GET /api/health` succeeds.

### API contract the frontend expects

| Endpoint | Request | Success response |
|---|---|---|
| `GET /api/health` | none | `{"success": true}` |
| `POST /api/chat` | `{message, language, session_id}` | `{success, reply, language, sources: [], emergency?: bool}` |
| `GET /api/diseases?lang=ta` | none | `{success, diseases: [{id, name, category, description, symptoms: [], prevention: []}]}` |
| `GET /api/disease/{id}?lang=ta` | none | `{success, disease: {…same fields…, overview?, when_to_seek_help?: [], sources?: []}}` |
| `POST /api/login` | `{email, password}` | `{success, token, user: {name, email, role, language}}` |
| `POST /api/register` | `{name, email, password, language}` | `{success}` |
| `POST /api/forgot-password` *(optional)* | `{email}` | `{success, message}` |
| `GET /api/history` | Bearer token | `{success, history: [{id, title, preview?, updated_at, messages?: [{role, text, time}]}]}` |
| `DELETE /api/history/{id}` | Bearer token | `{success}` |
| `GET /api/admin/stats` | Bearer token (admin) | `{total_users, total_conversations, total_diseases?, total_faqs?}` |
| `GET/POST /api/admin/<res>`, `PUT/DELETE /api/admin/<res>/{id}` | Bearer token (admin) | list: `{success, items: [...]}` |

`<res>` is one of `diseases`, `faqs`, `health-info`, `sources`, `languages`. Errors: return a non-2xx status or `{"success": false, "message": "..."}`; the message is shown to the user. `401` sends the user to the login page. **The backend must enforce the admin role** — the admin page only hides itself from non-admins.

## Behaviour worth knowing

- **No fake answers.** If `/api/chat` fails, the chat shows a connection error with *Try again*. On the Diseases page, if the API is unreachable, a built-in English reference list is shown under a visible warning banner (it is not presented as backend data).
- **Languages.** Interface labels come from `js/language.js`. Chatbot replies are produced by the backend in the `language` code you send (`en, ta, hi, te, ml, kn`).
- **Voice.** Web Speech API (best in Chrome/Edge). Unsupported browsers get a message and can type instead.
- **Emergency notice.** Shown immediately when a message contains phrases like "chest pain" or "difficulty breathing" (several languages), or when the backend returns `"emergency": true`.
- **Sessions.** Token is kept in `localStorage` when "Remember me" is ticked, otherwise in `sessionStorage`. Conversations shown in the chat sidebar are stored on the device; the History page reads the server.

## Structure

```
frontend/
  index.html chatbot.html diseases.html prevention.html login.html
  register.html history.html about.html admin.html
  css/   style.css responsive.css chatbot.css dashboard.css
  js/    api.js language.js main.js voice.js chatbot.js auth.js
         diseases.js history.js admin.js
  assets/images/hero-illustration.svg   assets/icons/logo.svg
```
Header and footer are injected by `main.js`, so navigation is edited in one place. `history.js` was added to the requested file list because the History page needs its own logic.
