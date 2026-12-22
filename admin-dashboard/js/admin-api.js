/* ==========================================================================
   admin-api.js — dedicated API client for the separate Admin Monitoring Portal.
   Uses its own isolated token keys so admin sessions stay separated from user sessions.
   ========================================================================== */
const ADMIN_PROD_API_URL = "https://healthcare-project-9163.onrender.com";
const ADMIN_API_BASE_URL = (
  window.AROGYA_ADMIN_API_URL ||
  (["127.0.0.1", "localhost"].includes(location.hostname) ? "http://127.0.0.1:5000" : ADMIN_PROD_API_URL)
).replace(/\/+$/, "");

const AdminApi = (() => {
  const TOKEN_KEY = "phc_admin_token";
  const REFRESH_KEY = "phc_admin_refresh";
  const ADMIN_KEY = "phc_admin_profile";

  const getToken = () => sessionStorage.getItem(TOKEN_KEY);
  const getRefreshToken = () => sessionStorage.getItem(REFRESH_KEY);
  const getProfile = () => {
    try { return JSON.parse(sessionStorage.getItem(ADMIN_KEY) || "null"); }
    catch { return null; }
  };
  const setSession = (token, admin, refreshToken = null) => {
    sessionStorage.setItem(TOKEN_KEY, token);
    if (refreshToken) sessionStorage.setItem(REFRESH_KEY, refreshToken);
    sessionStorage.setItem(ADMIN_KEY, JSON.stringify(admin || {}));
  };
  const clearSession = () => {
    sessionStorage.removeItem(TOKEN_KEY);
    sessionStorage.removeItem(REFRESH_KEY);
    sessionStorage.removeItem(ADMIN_KEY);
  };

  class ApiError extends Error {
    constructor(message, status = 0) {
      super(message);
      this.status = status;
    }
  }

  async function tryRefresh() {
    const rt = getRefreshToken();
    if (!rt) return false;
    try {
      const res = await fetch(ADMIN_API_BASE_URL + "/api/admin/refresh", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ refresh_token: rt }),
      });
      if (!res.ok) return false;
      const data = await res.json();
      if (data && data.token) {
        setSession(data.token, data.admin, data.refresh_token || rt);
        return true;
      }
      return false;
    } catch {
      return false;
    }
  }

  async function request(path, { method = "GET", body, auth = true, _retried = false } = {}) {
    const headers = { Accept: "application/json" };
    if (body !== undefined) headers["Content-Type"] = "application/json";
    const token = getToken();
    if (auth && token) headers.Authorization = "Bearer " + token;

    let res;
    try {
      res = await fetch(ADMIN_API_BASE_URL + path, {
        method,
        headers,
        body: body !== undefined ? JSON.stringify(body) : undefined,
      });
    } catch {
      throw new ApiError("Cannot reach backend API at " + ADMIN_API_BASE_URL + ".", 0);
    }

    let data = {};
    try { data = await res.json(); } catch { /* non-JSON */ }

    if (res.status === 401 && auth) {
      if (token && !_retried && !path.includes("/refresh")) {
        const ok = await tryRefresh();
        if (ok) return request(path, { method, body, auth, _retried: true });
      }
      clearSession();
      throw new ApiError(data.message || "Admin session expired. Please sign in again.", 401);
    }
    if (!res.ok || data.success === false) {
      throw new ApiError(data.message || data.error || `Request failed (${res.status})`, res.status);
    }
    return data;
  }

  return {
    ApiError,
    getToken,
    getProfile,
    setSession,
    clearSession,
    isAuthenticated: () => !!getToken(),

    health: () => request("/api/health", { auth: false }),
    login: payload => request("/api/admin/login", { method: "POST", body: payload, auth: false }),
    logout: () => request("/api/admin/logout", { method: "POST" }),
    me: () => request("/api/admin/me"),

    dashboard: () => request("/api/admin/dashboard"),
    analytics: days => request("/api/admin/analytics" + (days ? `?days=${encodeURIComponent(days)}` : "")),
    diseaseStats: () => request("/api/admin/disease-statistics"),
    chatStats: () => request("/api/admin/chat-statistics"),
    clinicalAnalytics: () => request("/api/admin/clinical-analytics"),
    aiPerformance: days => request("/api/admin/ai-performance" + (days ? `?days=${encodeURIComponent(days)}` : "")),
    feedback: () => request("/api/admin/feedback"),

    users: () => request("/api/admin/users"),
    updateUserStatus: (id, is_active, reason = "") =>
      request(`/api/admin/users/${encodeURIComponent(id)}/status`, { method: "PUT", body: { is_active, reason } }),

    auditLogs: action => request("/api/admin/audit-logs" + (action ? `?action=${encodeURIComponent(action)}` : "")),

    moderationList: onlyEmergency =>
      request("/api/admin/moderation/conversations" + (onlyEmergency ? "?emergency=true" : "")),
    reviewConversation: (sid, reason) =>
      request(`/api/admin/moderation/conversations/${encodeURIComponent(sid)}/review`, { method: "POST", body: { reason } }),
    deleteConversation: (sid, reason) =>
      request(`/api/admin/moderation/conversations/${encodeURIComponent(sid)}`, { method: "DELETE", body: { reason } }),

    previewRetention: retention_days =>
      request("/api/admin/retention/preview", { method: "POST", body: { retention_days } }),
    purgeRetention: (retention_days, reason) =>
      request("/api/admin/retention/purge", { method: "POST", body: { retention_days, reason, confirm: true } }),

    listResource: res => request(`/api/admin/${res}`),
    createResource: (res, data) => request(`/api/admin/${res}`, { method: "POST", body: data }),
    updateResource: (res, id, data) => request(`/api/admin/${res}/${encodeURIComponent(id)}`, { method: "PUT", body: data }),
    deleteResource: (res, id) => request(`/api/admin/${res}/${encodeURIComponent(id)}`, { method: "DELETE" }),
  };
})();
