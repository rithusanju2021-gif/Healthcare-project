export const GUEST_CHAT_LIMIT = Number(import.meta.env.VITE_GUEST_CHAT_LIMIT || 5);

export function formatDateTime(iso, locale = "en-IN") {
  if (!iso) return "—";
  try {
    return new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" }).format(new Date(iso));
  } catch {
    return new Date(iso).toLocaleString();
  }
}

export function getGuestUsage() {
  try {
    return Number(sessionStorage.getItem("arogya_guest_count") || "0");
  } catch {
    return 0;
  }
}

export function incrementGuestUsage() {
  try {
    const next = getGuestUsage() + 1;
    sessionStorage.setItem("arogya_guest_count", String(next));
    return next;
  } catch {
    return 0;
  }
}

export function newSessionId() {
  return `session_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 7)}`;
}
