// Non-sensitive location preference helpers.
// Uses a lightweight SameSite=Lax cookie + sessionStorage.
// NEVER stores precise GPS latitude/longitude coordinates and NEVER bypasses browser permissions.

const PREF_COOKIE = "arogya_loc_pref";
const MANUAL_KEY = "arogya_last_manual_loc";
const LABEL_KEY = "arogya_last_loc_label";

function readCookie(name) {
  try {
    const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
    return match ? decodeURIComponent(match[1]) : "";
  } catch {
    return "";
  }
}

function writeCookie(name, value, days = 30) {
  try {
    const maxAge = days * 24 * 3600;
    const secure = window.location.protocol === "https:" ? "; Secure" : "";
    document.cookie = `${name}=${encodeURIComponent(value)}; Path=/; Max-Age=${maxAge}; SameSite=Lax${secure}`;
  } catch {
    /* ignore */
  }
}

export function getLocationPreference() {
  return readCookie(PREF_COOKIE) || ""; // "" | "manual" | "gps_allowed" | "not_now"
}

export function setLocationPreference(pref) {
  if (["manual", "gps_allowed", "not_now"].includes(pref)) {
    writeCookie(PREF_COOKIE, pref, 30);
  }
}

export function getSavedManualLocation() {
  try {
    return sessionStorage.getItem(MANUAL_KEY) || readCookie("arogya_manual_loc") || "";
  } catch {
    return "";
  }
}

export function saveManualLocation(text) {
  const clean = String(text || "").trim().slice(0, 80);
  if (!clean) return;
  try {
    sessionStorage.setItem(MANUAL_KEY, clean);
  } catch {
    /* ignore */
  }
  writeCookie("arogya_manual_loc", clean, 14);
}

export function getLastResolvedLabel() {
  try {
    return sessionStorage.getItem(LABEL_KEY) || "";
  } catch {
    return "";
  }
}

export function saveLastResolvedLabel(label) {
  const clean = String(label || "").trim().slice(0, 120);
  try {
    if (clean) sessionStorage.setItem(LABEL_KEY, clean);
    else sessionStorage.removeItem(LABEL_KEY);
  } catch {
    /* ignore */
  }
}

export function clearLocationSession() {
  try {
    sessionStorage.removeItem(LABEL_KEY);
    sessionStorage.removeItem(MANUAL_KEY);
  } catch {
    /* ignore */
  }
}
