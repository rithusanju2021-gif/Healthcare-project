import { apiRequest } from "./api";

export const adminService = {
  overview: () => apiRequest("/api/analytics/overview"),
  users: (q = "") => apiRequest(`/api/admin/users${q.trim() ? `?q=${encodeURIComponent(q.trim())}` : ""}`),
  setUserStatus: (id, is_active) =>
    apiRequest(`/api/admin/users/${id}/status`, { method: "PUT", body: JSON.stringify({ is_active }) }),
  guests: () => apiRequest("/api/admin/guests"),
  hospitals: () => apiRequest("/api/admin/hospitals"),
  doctors: () => apiRequest("/api/admin/doctors"),
  appointments: () => apiRequest("/api/admin/appointments"),
  chatbotMonitoring: () => apiRequest("/api/admin/chatbot-monitoring"),
  knowledgeBase: () => apiRequest("/api/admin/knowledge-base"),
  languages: () => apiRequest("/api/admin/languages"),
  toggleLanguage: (code, enabled) =>
    apiRequest(`/api/admin/languages/${encodeURIComponent(code)}`, { method: "PUT", body: JSON.stringify({ enabled }) }),
  settings: () => apiRequest("/api/admin/settings"),
  updateSetting: (key, value) =>
    apiRequest(`/api/admin/settings/${encodeURIComponent(key)}`, { method: "PUT", body: JSON.stringify({ value: Number(value) }) }),
  verifications: () => apiRequest("/api/admin/verifications"),
  reviewVerification: (id, decision) =>
    apiRequest(`/api/admin/verifications/${id}/review`, { method: "POST", body: JSON.stringify({ decision }) }),
  auditLogs: () => apiRequest("/api/admin/audit-logs"),
  authLogs: () => apiRequest("/api/admin/auth-logs"),
  feedback: () => apiRequest("/api/admin/feedback"),
  health: () => apiRequest("/api/health"),
};
