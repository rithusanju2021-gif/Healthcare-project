/* ==========================================================================
   api.js — centralized API configuration and Fetch wrapper.
   Every network call in the app goes through this file.
   No API keys live in the frontend; the backend holds all secrets.
   ========================================================================== */
const API_BASE_URL = "https://healthcare-project-9163.onrender.com/";   // change when you deploy the Flask backend
const CONTACT_EMAIL = "contact@your-domain.example"; // shown in the footer / contact section

const Api = (() => {
  const TOKEN_KEY = "phc_token";
  const USER_KEY = "phc_user";

  /* ---------- Session handling (localStorage = "remember me", sessionStorage otherwise) ---------- */
  const getToken = () => localStorage.getItem(TOKEN_KEY) || sessionStorage.getItem(TOKEN_KEY);
  function getUser() {
    try { return JSON.parse(localStorage.getItem(USER_KEY) || sessionStorage.getItem(USER_KEY) || "null"); }
    catch { return null; }
  }
  function clearSession() {
    [localStorage, sessionStorage].forEach(s => { s.removeItem(TOKEN_KEY); s.removeItem(USER_KEY); });
  }
  function setSession(token, user, remember) {
    clearSession();
    const s = remember ? localStorage : sessionStorage;
    s.setItem(TOKEN_KEY, token);
    s.setItem(USER_KEY, JSON.stringify(user || {}));
  }

  /* kind: "network" (server unreachable), "unauthorized" (401), "forbidden" (403), "http" (anything else) */
  class ApiError extends Error {
    constructor(message, { status = 0, kind = "http" } = {}) {
      super(message); this.status = status; this.kind = kind;
    }
  }

  async function request(path, { method = "GET", body, auth = true, timeout = 30000 } = {}) {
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
        body: body !== undefined ? JSON.stringify(body) : undefined
      });
    } catch (e) {
      throw new ApiError(
        e.name === "AbortError"
          ? "The server took too long to respond. Please try again."
          : "Cannot connect to the server. Make sure the backend is running at " + API_BASE_URL + ".",
        { kind: "network" });
    } finally { clearTimeout(timer); }

    let data = null;
    try { data = await res.json(); } catch { /* non-JSON body */ }

    if (res.status === 401) {
      if (token) clearSession();            // expired or invalid session
      throw new ApiError((data && (data.message || data.error)) || "Please log in to continue.", { status: 401, kind: "unauthorized" });
    }
    if (res.status === 403) throw new ApiError((data && (data.message || data.error)) || "You do not have permission to do this.", { status: 403, kind: "forbidden" });
    if (!res.ok || (data && data.success === false)) {
      throw new ApiError((data && (data.message || data.error)) || `Request failed (HTTP ${res.status}).`, { status: res.status });
    }
    return data || {};
  }

  /* Send the visitor to the login page when a call fails with 401. Returns true if it redirected. */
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
    Object.entries(obj || {}).forEach(([k, v]) => { if (v !== undefined && v !== "") p.set(k, v); });
    const s = p.toString(); return s ? "?" + s : "";
  };

  return {
    ApiError, getToken, getUser, setSession, clearSession, handleUnauthorized,
    isLoggedIn: () => !!getToken(),
    isAdmin: () => (getUser() || {}).role === "admin",

    /* Public & user authentication endpoints */
    health:          () => request("/api/health", { auth: false, timeout: 6000 }),
    chat:            payload => request("/api/chat", { method: "POST", body: payload }),
    feedback:        payload => request("/api/feedback", { method: "POST", body: payload }),
    diseases:        params => request("/api/diseases" + q(params), { auth: false }),
    disease:         (id, params) => request("/api/disease/" + encodeURIComponent(id) + q(params), { auth: false }),
    login:           payload => request("/api/auth/login", { method: "POST", body: payload, auth: false }),
    register:        payload => request("/api/register", { method: "POST", body: payload, auth: false }),
    registerPhone:   payload => request("/api/auth/register", { method: "POST", body: payload, auth: false }),
    sendOtp:         payload => request("/api/auth/send-otp", { method: "POST", body: payload, auth: false }),
    verifyOtp:       payload => request("/api/auth/verify-otp", { method: "POST", body: payload, auth: false }),
    logout:          () => request("/api/auth/logout", { method: "POST" }),
    forgotPassword:  payload => request("/api/forgot-password", { method: "POST", body: payload, auth: false }),
    history:         () => request("/api/history"),
    deleteHistory:   id => request("/api/history/" + encodeURIComponent(id), { method: "DELETE" }),

    /* Admin endpoints (the backend must enforce the admin role) */
    admin: {
      stats:  () => request("/api/admin/stats"),
      list:   res => request("/api/admin/" + res),
      create: (res, data) => request("/api/admin/" + res, { method: "POST", body: data }),
      update: (res, id, data) => request("/api/admin/" + res + "/" + encodeURIComponent(id), { method: "PUT", body: data }),
      remove: (res, id) => request("/api/admin/" + res + "/" + encodeURIComponent(id), { method: "DELETE" })
    }
  };
})();
