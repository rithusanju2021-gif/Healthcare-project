"use client";

import { useState } from "react";
import { apiFetch, setAuth } from "@/lib/api";
import { LANGUAGES, useLanguage } from "@/lib/i18n";

export default function AuthPage() {
  const { lang } = useLanguage();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [role, setRole] = useState<"patient" | "hospital" | "doctor">("patient");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [identifier, setIdentifier] = useState("");
  const [consent, setConsent] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const redirectForRole = (r: string) => {
    if (r === "hospital") window.location.href = "/hospital";
    else if (r === "doctor") window.location.href = "/doctor";
    else if (r === "super_admin") window.location.href = "/admin";
    else window.location.href = "/patient";
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr("");
    setBusy(true);
    try {
      if (mode === "login") {
        const res = await apiFetch<{ access_token: string; user: { role: string } }>("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({ identifier, password }),
        });
        setAuth(res.access_token, res.user);
        redirectForRole(res.user.role);
      } else {
        const res = await apiFetch<{ access_token: string; user: { role: string } }>("/api/auth/register", {
          method: "POST",
          body: JSON.stringify({
            full_name: fullName,
            email: email || null,
            phone_number: phone || null,
            password,
            role,
            preferred_language: lang,
            consent_accepted: consent,
          }),
        });
        setAuth(res.access_token, res.user);
        redirectForRole(res.user.role);
      }
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : "Authentication failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="max-w-md mx-auto card mt-6">
      <div className="flex gap-2 mb-5">
        <button type="button" onClick={() => setMode("login")} className={mode === "login" ? "btn-primary flex-1" : "btn-secondary flex-1"}>Sign In</button>
        <button type="button" onClick={() => setMode("register")} className={mode === "register" ? "btn-primary flex-1" : "btn-secondary flex-1"}>Create Account</button>
      </div>

      <form onSubmit={submit} className="space-y-4">
        {mode === "register" ? (
          <>
            <div>
              <label className="text-xs font-semibold text-slate-600 block mb-1">Portal Role</label>
              <select value={role} onChange={(e) => setRole(e.target.value as "patient" | "hospital" | "doctor")} className="input-field">
                <option value="patient">Patient</option>
                <option value="hospital">Hospital (requires Super Admin verification)</option>
                <option value="doctor">Doctor (requires Super Admin verification)</option>
              </select>
            </div>
            <input className="input-field" placeholder="Full Name / Hospital Name" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
            <input className="input-field" type="email" placeholder="Email Address" value={email} onChange={(e) => setEmail(e.target.value)} />
            <input className="input-field" placeholder="Mobile Number (e.g. 9876543210 or +91...)" value={phone} onChange={(e) => setPhone(e.target.value)} />
            <input className="input-field" type="password" placeholder="Password (min 8 chars)" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} />
            <label className="flex items-start gap-2 text-xs text-slate-600">
              <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-0.5" required />
              <span>I consent to secure data storage and understand Arogya AI provides educational health awareness only — not a medical diagnosis. (Preferred language: {LANGUAGES.find((l) => l.code === lang)?.native})</span>
            </label>
          </>
        ) : (
          <>
            <input className="input-field" placeholder="Email or Phone Number" value={identifier} onChange={(e) => setIdentifier(e.target.value)} required />
            <input className="input-field" type="password" placeholder="Password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          </>
        )}

        {err && <p className="text-xs text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">{err}</p>}
        <button type="submit" disabled={busy} className="btn-primary w-full">
          {busy ? "Please wait…" : mode === "login" ? "Sign In" : "Create Account"}
        </button>
      </form>
    </div>
  );
}
