/* ==========================================================================
   api.js — centralized API configuration and Fetch wrapper.
   Every network call in the app goes through this file.
   No API keys live in the frontend; the backend holds all secrets.
   ========================================================================== */
const PROD_API_URL = "https://healthcare-project-9163.onrender.com";
const API_BASE_URL = (
  window.AROGYA_API_URL ||
  (["127.0.0.1", "localhost"].includes(location.hostname) ? "http://127.0.0.1:5000" : PROD_API_URL)
).replace(/\/+$/, "");

const CONTACT_EMAIL = "contact@your-domain.example"; // replace with your real support email

const Api = (() => {
  const TOKEN_KEY = "phc_token";
  const REFRESH_KEY = "phc_refresh_token";
  const USER_KEY = "phc_user";
  const REMEMBER_KEY = "phc_remember";

  /* ---------- Session handling (localStorage = "remember me", sessionStorage otherwise) ---------- */
  const getToken = () => localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY);
  const getRefreshToken = () => localStorage.getItem(REFRESH_KEY) || sessionStorage.getItem(REFRESH_KEY);
  const isRemembered = () => localStorage.getItem(REMEMBER_KEY) === "1" || !!localStorage.getItem(TOKEN_KEY);

  function getUser() {
    try { return JSON.parse(localStorage.getItem(USER_KEY) || sessionStorage.getItem(USER_KEY) || "null"); }
    catch { return null; }
  }
  function updateUser(user) {
    const s = localStorage.getItem(TOKEN_KEY) ? localStorage : sessionStorage;
    s.setItem(USER_KEY, JSON.stringify(user || {}));
  }
  function clearSession() {
    [localStorage, sessionStorage].forEach(s => {
      s.removeItem(TOKEN_KEY);
      s.removeItem(REFRESH_KEY);
      s.removeItem(USER_KEY);
      s.removeItem(REMEMBER_KEY);
      s.removeItem("phc_auth_provider");
    });
    // Privacy fix: clear cached chat transcripts on logout for shared devices
    localStorage.removeItem("phc_chats");
  }
  function setSession(token, user, remember, refreshToken = null) {
    const existingRefresh = refreshToken || getRefreshToken();
    clearSession();
    const s = remember ? localStorage : sessionStorage;
    s.setItem(TOKEN_KEY, token);
    if (existingRefresh) s.setItem(REFRESH_KEY, existingRefresh);
    s.setItem(USER_KEY, JSON.stringify(user || {}));
    if (remember) localStorage.setItem(REMEMBER_KEY, "1");
  }

  /* kind: "network" (server unreachable), "unauthorized" (401), "forbidden" (403), "http" (anything else) */
  class ApiError extends Error {
    constructor(message, { status = 0, kind = "http", data = null } = {}) {
      super(message); this.status = status; this.kind = kind; this.data = data;
    }
  }

  let refreshPromise = null;
  async function tryRefresh() {
    if (!refreshPromise) {
      refreshPromise = (async () => {
        try {
          if (typeof SupabaseAuth !== "undefined" && SupabaseAuth.isSupabaseSession()) {
            const sbSess = await SupabaseAuth.refreshSession();
            return Boolean(sbSess && sbSess.access_token);
          }
          const rt = getRefreshToken();
          if (!rt) return false;
          const res = await fetch(API_BASE_URL + "/api/auth/refresh", {
            method: "POST",
            headers: { "Content-Type": "application/json", Accept: "application/json" },
            body: JSON.stringify({ refresh_token: rt }),
          });
          if (!res.ok) return false;
          const data = await res.json();
          if (data && data.token) {
            setSession(data.token, data.user, isRemembered(), data.refresh_token || rt);
            return true;
          }
          return false;
        } catch {
          return false;
        } finally {
          refreshPromise = null;
        }
      })();
    }
    return refreshPromise;
  }

  async function request(path, { method = "GET", body, auth = true, timeout = 30000, _retried = false } = {}) {
    const headers = { Accept: "application/json" };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    const token = getToken();
    if (auth && token) headers.Authorization = "Bearer " + token;

    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeout);
    let res;
    try {
      res = await fetch(API_BASE_URL + path, {
        method, headers, signal: ctrl.signal,
        body: body !== undefined ? JSON.stringify(body) : undefined,
      });
    } catch (e) {
      throw new ApiError(
        e.name === "AbortError"
          ? "The server took too long to respond. Please try again."
          : "Cannot connect to the server at " + API_BASE_URL + ". Make sure the Flask backend is running.",
        { kind: "network" }
      );
    } finally { clearTimeout(timer); }

    let data = null;
    try { data = await res.json(); } catch { /* non-JSON body */ }

    if (res.status === 401) {
      if (auth && token && !_retried && !path.includes("/refresh")) {
        const ok = await tryRefresh();
        if (ok) return request(path, { method, body, auth, timeout, _retried: true });
      }
      if (token) clearSession();
      throw new ApiError((data && (data.message || data.error)) || "Please log in to continue.", { status: 401, kind: "unauthorized", data });
    }
    if (res.status === 403) {
      throw new ApiError((data && (data.message || data.error)) || "You do not have permission to do this.", { status: 403, kind: "forbidden", data });
    }
    if (!res.ok || (data && data.success === false)) {
      throw new ApiError((data && (data.message || data.error)) || `Request failed (HTTP ${res.status}).`, { status: res.status, data });
    }
    return data || {};
  }

  function handleUnauthorized(err) {
    if (err && err.kind === "unauthorized") {
      const here = location.pathname.split("/").pop() + location.search;
      location.href = "login.html?next=" + encodeURIComponent(here);
      return true;
    }
    return false;
  }

  const q = obj => {
    const p = new URLSearchParams();
    Object.entries(obj || {}).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== "") p.set(k, v); });
    const s = p.toString(); return s ? "?" + s : "";
  };

  return {
    ApiError, getToken, getRefreshToken, getUser, updateUser, setSession, clearSession, handleUnauthorized,
    isLoggedIn: () => !!getToken(),
    isAdmin: () => (getUser() || {}).role === "admin",

    /* System */
    health:          () => request("/api/health", { auth: false, timeout: 6000 }),
    publicConfig:    () => request("/api/config/public", { auth: false, timeout: 6000 }),
    supabaseSync:    payload => request("/api/auth/supabase/sync", { method: "POST", body: payload }),

    /* Chatbot & feedback (including real-time SSE streaming) */
    chat:            payload => request("/api/chat", { method: "POST", body: payload }),
    async chatStream(payload, { onMeta, onDelta, onDone, onError } = {}) {
      const headers = { "Content-Type": "application/json", Accept: "text/event-stream" };
      const token = getToken();
      if (token) headers.Authorization = "Bearer " + token;

      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), 45000);
      let res;
      try {
        res = await fetch(API_BASE_URL + "/api/chat/stream", {
          method: "POST",
          headers,
          signal: ctrl.signal,
          body: JSON.stringify(payload),
        });
      } catch (e) {
        clearTimeout(timer);
        throw new ApiError(
          e.name === "AbortError"
            ? "The server took too long to respond. Please try again."
            : "Cannot connect to the server at " + API_BASE_URL + ". Make sure the Flask backend is running.",
          { kind: "network" }
        );
      }

      if (!res.ok || !res.body) {
        clearTimeout(timer);
        let data = null;
        try { data = await res.json(); } catch { /* ignore */ }
        throw new ApiError(
          (data && (data.message || data.error)) || `Request failed (HTTP ${res.status}).`,
          { status: res.status, kind: res.status === 401 ? "unauthorized" : res.status === 403 ? "forbidden" : "http", data }
        );
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buffer = "";
      let finalDone = null;
      let streamErr = null;

      try {
        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const frames = buffer.split("\n\n");
          buffer = frames.pop() || "";

          for (const frame of frames) {
            let evName = "message";
            const dataLines = [];
            for (const line of frame.split(/\r?\n/)) {
              if (line.startsWith("event:")) evName = line.slice(6).trim();
              else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
            }
            if (!dataLines.length) continue;
            let parsed;
            try { parsed = JSON.parse(dataLines.join("\n")); } catch { continue; }
            if (evName === "meta") onMeta && onMeta(parsed);
            else if (evName === "delta") onDelta && onDelta(parsed.text || "");
            else if (evName === "done") { finalDone = parsed; onDone && onDone(parsed); }
            else if (evName === "error") {
              streamErr = new ApiError(parsed.message || "Streaming error occurred.", { status: parsed.status || 500 });
              onError && onError(streamErr);
            }
          }
        }
      } finally {
        clearTimeout(timer);
      }

      if (streamErr) throw streamErr;
      if (!finalDone) throw new ApiError("Incomplete response stream. Please try again.");
      return finalDone;
    },
    feedback:        payload => request("/api/feedback", { method: "POST", body: payload }),

    /* Health awareness library & verified hospital discovery */
    diseases:        params => request("/api/diseases" + q(params), { auth: false }),
    disease:         (id, params) => request("/api/disease/" + encodeURIComponent(id) + q(params), { auth: false }),
    healthInfo:      params => request("/api/health-info" + q(params), { auth: false }),
    nearbyHospitals: params => request("/api/hospitals/nearby" + q(params), { auth: false, timeout: 20000 }),
    searchHospitals: params => request("/api/hospitals/search" + q(params), { auth: false, timeout: 22000 }),
    consultation:    id => request("/api/consultations/" + encodeURIComponent(id)),

    /* User authentication & account management */
    register:        payload => request("/api/register", { method: "POST", body: payload, auth: false }),
    registerPhone:   payload => request("/api/auth/register", { method: "POST", body: payload, auth: false }),
    registerAuth:    payload => request("/api/auth/register", { method: "POST", body: payload, auth: false }),
    login:           payload => request("/api/auth/login", { method: "POST", body: payload, auth: false }),
    sendOtp:         payload => request("/api/auth/send-otp", { method: "POST", body: payload, auth: false }),
    verifyOtp:       payload => request("/api/auth/verify-otp", { method: "POST", body: payload, auth: false }),
    refreshSession:  refresh_token => request("/api/auth/refresh", { method: "POST", body: { refresh_token }, auth: false }),
    sessionInfo:     () => request("/api/auth/session"),
    logout:          async () => {
      try { if (typeof SupabaseAuth !== "undefined" && SupabaseAuth.isSupabaseSession()) await SupabaseAuth.signOut(); } catch { /* ignore */ }
      return request("/api/auth/logout", { method: "POST" });
    },
    logoutAll:       () => request("/api/auth/logout-all", { method: "POST" }),
    forgotPassword:  payload => request("/api/forgot-password", { method: "POST", body: payload, auth: false }),
    resetPassword:   payload => request("/api/reset-password", { method: "POST", body: payload, auth: false }),

    /* Profile & dashboard */
    profile:         () => request("/api/profile"),
    updateProfile:   payload => request("/api/profile", { method: "PUT", body: payload }),
    changePassword:  payload => request("/api/auth/change-password", { method: "POST", body: payload }),
    deleteAccount:   payload => request("/api/auth/account", { method: "DELETE", body: payload }),
    userDashboard:   () => request("/api/user/dashboard"),

    /* Chat history (supports pagination & search) */
    history:         params => request("/api/history" + q(params)),
    historyDetail:   (id, params) => request("/api/history/" + encodeURIComponent(id) + q(params)),
    createHistory:   payload => request("/api/history/new", { method: "POST", body: payload }),
    deleteHistory:   id => request("/api/history/" + encodeURIComponent(id), { method: "DELETE" }),

    /* Legacy admin helper kept for backwards compatibility */
    admin: {
      stats:  () => request("/api/admin/stats"),
      list:   res => request("/api/admin/" + res),
      create: (res, data) => request("/api/admin/" + res, { method: "POST", body: data }),
      update: (res, id, data) => request("/api/admin/" + res + "/" + encodeURIComponent(id), { method: "PUT", body: data }),
      remove: (res, id) => request("/api/admin/" + res + "/" + encodeURIComponent(id), { method: "DELETE" }),
    },
  };
})();
