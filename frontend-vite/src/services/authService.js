import { apiRequest } from "./api";

export const authService = {
  me: () => apiRequest("/api/auth/me"),
  login: (identifier, password, rememberMe = false) =>
    apiRequest("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ identifier, password, remember_me: Boolean(rememberMe) }),
    }),
  adminLogin: (identifier, password) =>
    apiRequest("/api/admin/login", {
      method: "POST",
      body: JSON.stringify({ identifier, password }),
    }),
  register: (payload) =>
    apiRequest("/api/auth/register", { method: "POST", body: JSON.stringify(payload) }),
  logout: () => apiRequest("/api/auth/logout", { method: "POST" }),
  logoutAll: () => apiRequest("/api/auth/logout-all", { method: "POST" }),
  forgotPassword: (identifier) =>
    apiRequest("/api/auth/forgot-password", { method: "POST", body: JSON.stringify({ identifier }) }),
  resetPassword: (token, new_password) =>
    apiRequest("/api/auth/reset-password", { method: "POST", body: JSON.stringify({ token, new_password }) }),
  googleStatus: () => apiRequest("/api/auth/oauth/google/status"),
  googleLogin: (id_token, preferred_language = "en") =>
    apiRequest("/api/auth/oauth/google", {
      method: "POST",
      body: JSON.stringify({ id_token, preferred_language, consent_accepted: true }),
    }),
  listContacts: () => apiRequest("/api/auth/contacts"),
  addContact: (contact_type, value) =>
    apiRequest("/api/auth/contacts", { method: "POST", body: JSON.stringify({ contact_type, value }) }),
  verifyContact: (id) => apiRequest(`/api/auth/contacts/${id}/verify-request`, { method: "POST" }),
  setPrimaryContact: (id) => apiRequest(`/api/auth/contacts/${id}/set-primary`, { method: "POST" }),
  deleteContact: (id) => apiRequest(`/api/auth/contacts/${id}`, { method: "DELETE" }),
  listSessions: () => apiRequest("/api/auth/sessions"),
  revokeSession: (id) => apiRequest(`/api/auth/sessions/${id}`, { method: "DELETE" }),
  updatePreferences: (payload) =>
    apiRequest("/api/auth/preferences", { method: "PUT", body: JSON.stringify(payload) }),
  exportData: () => apiRequest("/api/auth/export"),
  deleteAccount: () => apiRequest("/api/auth/account", { method: "DELETE" }),
};
