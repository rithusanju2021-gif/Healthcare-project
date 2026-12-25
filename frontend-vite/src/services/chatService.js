import { apiRequest } from "./api";

export const chatService = {
  send: (payload) => apiRequest("/api/chat", { method: "POST", body: JSON.stringify(payload) }),
  feedback: (session_id, rating, language = "en", comment = "") =>
    apiRequest("/api/chat/feedback", {
      method: "POST",
      body: JSON.stringify({ session_id, rating, language, comment }),
    }),
  listSessions: (q = "") =>
    apiRequest(`/api/chat/sessions${q.trim() ? `?q=${encodeURIComponent(q.trim())}` : ""}`),
  getSession: (sid) => apiRequest(`/api/chat/sessions/${encodeURIComponent(sid)}`),
  deleteSession: (sid) => apiRequest(`/api/chat/sessions/${encodeURIComponent(sid)}`, { method: "DELETE" }),
  guestSession: () => apiRequest("/api/guest/session", { method: "POST" }),
  guestStatus: () => apiRequest("/api/guest/status"),
  guestConversation: () => apiRequest("/api/guest/conversation"),
  transferGuest: (consent_transfer) =>
    apiRequest("/api/guest/transfer", { method: "POST", body: JSON.stringify({ consent_transfer: Boolean(consent_transfer) }) }),
  clearGuest: () => apiRequest("/api/guest/session", { method: "DELETE" }),
};
