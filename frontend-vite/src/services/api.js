// Centralized Fetch client for the Render FastAPI backend.
// Uses HttpOnly cookie authentication (`credentials: "include"`).
// NEVER stores sensitive authentication tokens in localStorage.
const rawEnvUrl = (import.meta.env.VITE_API_URL || "").trim();
export const API_URL = (rawEnvUrl || (import.meta.env.DEV ? "http://127.0.0.1:8000" : "")).replace(/\/+$/, "");

if (!API_URL && import.meta.env.PROD) {
  console.error("VITE_API_URL is not configured in Vercel environment variables.");
}

export async function apiRequest(path, options = {}) {
  if (!API_URL) {
    const err = new Error("Backend API URL (VITE_API_URL) is not configured for production.");
    err.status = 500;
    throw err;
  }
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && options.body !== undefined && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers,
    credentials: "include",
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.detail || data.message || `Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}
