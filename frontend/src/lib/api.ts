export const API_URL = (
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("arogya_v2_token");
}

export function getStoredUser(): { id: number; full_name: string; role: string; preferred_language: string } | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem("arogya_v2_user");
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function setAuth(token: string, user: Record<string, unknown>) {
  if (typeof window === "undefined") return;
  localStorage.setItem("arogya_v2_token", token);
  localStorage.setItem("arogya_v2_user", JSON.stringify(user));
}

export function clearAuth() {
  if (typeof window === "undefined") return;
  localStorage.removeItem("arogya_v2_token");
  localStorage.removeItem("arogya_v2_user");
}

export async function apiFetch<T = Record<string, unknown>>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getToken();
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const res = await fetch(`${API_URL}${path}`, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error((data as { detail?: string; message?: string }).detail || (data as { message?: string }).message || `HTTP ${res.status}`);
  }
  return data as T;
}
