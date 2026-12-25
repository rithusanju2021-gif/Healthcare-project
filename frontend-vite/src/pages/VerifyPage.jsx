import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Info, Phone, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { apiRequest } from "../services/api";

const SUPABASE_URL = (import.meta.env.VITE_SUPABASE_URL || "").trim().replace(/\/+$/, "");
const SUPABASE_KEY = (import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY || "").trim();
const SUPABASE_READY = Boolean(SUPABASE_URL && SUPABASE_KEY);

const COUNTRY_CODES = [
  ["+91", "IN +91"],
  ["+1", "US +1"],
  ["+44", "UK +44"],
  ["+971", "AE +971"],
  ["+33", "FR +33"],
];

export function VerifyPage() {
  const { refreshUser } = useAuth();
  const { dir } = useLanguage();
  const nav = useNavigate();

  const [step, setStep] = useState("phone"); // phone | otp
  const [countryCode, setCountryCode] = useState("+91");
  const [phone, setPhone] = useState("");
  const [otp, setOtp] = useState("");
  const [cooldown, setCooldown] = useState(0);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");

  useEffect(() => {
    if (cooldown <= 0) return;
    const t = setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => clearTimeout(t);
  }, [cooldown]);

  const e164 = `${countryCode}${phone.replace(/\D/g, "")}`;

  const requestOtp = async (e) => {
    if (e) e.preventDefault();
    setErr("");
    setMsg("");
    const digits = phone.replace(/\D/g, "");
    if (digits.length < 7 || digits.length > 14) {
      setErr("Enter a valid mobile number.");
      return;
    }
    if (!SUPABASE_READY) {
      setErr("Supabase Phone Auth environment variables are not configured yet. See the setup instructions below.");
      return;
    }
    setBusy(true);
    try {
      const r = await fetch(`${SUPABASE_URL}/auth/v1/otp`, {
        method: "POST",
        headers: { "Content-Type": "application/json", apikey: SUPABASE_KEY },
        body: JSON.stringify({ phone: e164 }),
      });
      const data = await r.json().catch(() => ({}));
      if (!r.ok) {
        if (r.status === 429) throw new Error("Too many OTP requests. Please wait a minute before trying again.");
        throw new Error(data.msg || data.error_description || data.message || "Unable to send OTP via Supabase.");
      }
      setOtp("");
      setStep("otp");
      setCooldown(60);
      setMsg("OTP requested via Supabase Auth. For configured test phone numbers, enter your fixed test OTP.");
    } catch (ex) {
      setErr(ex.message || "Network error while requesting OTP.");
    } finally {
      setBusy(false);
    }
  };

  const verifyOtp = async (e) => {
    e.preventDefault();
    setErr("");
    setMsg("");
    if (!/^\d{4,8}$/.test(otp.trim())) {
      setErr("Enter the numeric OTP code.");
      return;
    }
    setBusy(true);
    try {
      const r = await fetch(`${SUPABASE_URL}/auth/v1/verify`, {
        method: "POST",
        headers: { "Content-Type": "application/json", apikey: SUPABASE_KEY },
        body: JSON.stringify({ phone: e164, token: otp.trim(), type: "sms" }),
      });
      const data = await r.json().catch(() => ({}));
      if (!r.ok || !data.access_token) {
        const low = String(data.msg || data.error_description || "").toLowerCase();
        if (low.includes("expired")) throw new Error("OTP has expired. Request a new code.");
        if (r.status === 429) throw new Error("Too many verification attempts. Wait before retrying.");
        throw new Error(data.msg || data.error_description || "Invalid OTP code.");
      }
      // Never persist OTPs! Exchange verified Supabase JWT for HttpOnly session cookie on FastAPI backend.
      await apiRequest("/api/auth/supabase/sync", {
        method: "POST",
        headers: { Authorization: `Bearer ${data.access_token}` },
      });
      setOtp("");
      await refreshUser();
      nav("/chat");
    } catch (ex) {
      setErr(ex.message || "OTP verification failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div style={{ maxWidth: 500, margin: "1.25rem auto" }} className="card stack" dir={dir}>
      <div className="row" style={{ gap: ".6rem" }}>
        <div className="icon-box"><Phone size={20} aria-hidden="true" /></div>
        <div>
          <h1 style={{ fontSize: "1.35rem", margin: 0 }}>Mobile OTP Sign In / Verify</h1>
          <p style={{ margin: 0, fontSize: ".8rem", color: "var(--muted)" }}>
            Powered by Supabase Phone Auth (supports official Test Phone Numbers for free dev testing).
          </p>
        </div>
      </div>

      {!SUPABASE_READY && (
        <div className="alert alert-warn stack" style={{ gap: ".35rem", fontSize: ".82rem" }}>
          <div className="row" style={{ gap: ".35rem", fontWeight: 700 }}>
            <Info size={15} aria-hidden="true" /> Development Test OTP Setup Required
          </div>
          <p style={{ margin: 0 }}>
            No fake OTPs are used. To test phone OTP free of SMS cost:
          </p>
          <ol style={{ margin: ".25rem 0 0", paddingInlineStart: "1.2rem" }}>
            <li>Set <code>VITE_SUPABASE_URL</code> and <code>VITE_SUPABASE_PUBLISHABLE_KEY</code> in <code>frontend-vite/.env</code> (and <code>SUPABASE_URL</code> + <code>SUPABASE_JWT_SECRET</code> on backend).</li>
            <li>In <strong>Supabase Dashboard → Authentication → Sign In / Providers → Phone</strong>, enable Phone and add a test number under <strong>Test Phone Numbers and OTPs</strong> (e.g., <code>919876543210=123456</code>, no <code>+</code>).</li>
            <li>Test OTPs are strictly restricted to configured test numbers and are <strong>not</strong> real SMS delivery. For live India SMS, configure TRAI DLT + MSG91 (via Supabase Send SMS Hook).</li>
          </ol>
        </div>
      )}

      {step === "phone" ? (
        <form onSubmit={requestOtp} className="stack" style={{ gap: ".75rem" }}>
          <div>
            <label className="label" htmlFor="otp-phone">Mobile Number (E.164)</label>
            <div className="row" style={{ flexWrap: "nowrap", gap: ".45rem" }}>
              <select className="select" style={{ width: 108, flex: "none" }} value={countryCode} onChange={(e) => setCountryCode(e.target.value)} aria-label="Country code">
                {COUNTRY_CODES.map(([c, lbl]) => <option key={c} value={c}>{lbl}</option>)}
              </select>
              <input id="otp-phone" className="input" type="tel" required placeholder="9876543210" value={phone} onChange={(e) => setPhone(e.target.value)} />
            </div>
          </div>
          <button className="btn btn-primary" disabled={busy || !SUPABASE_READY} type="submit">
            {busy ? "Requesting OTP…" : "Request OTP"}
          </button>
        </form>
      ) : (
        <form onSubmit={verifyOtp} className="stack" style={{ gap: ".75rem" }}>
          <div style={{ fontSize: ".84rem", color: "var(--text-soft)" }}>
            Enter the OTP code for <strong>{e164}</strong>:
          </div>
          <input
            className="input"
            inputMode="numeric"
            autoComplete="one-time-code"
            placeholder="6-digit OTP"
            maxLength={8}
            required
            style={{ letterSpacing: "0.25em", textAlign: "center", fontSize: "1.15rem", fontWeight: 700 }}
            value={otp}
            onChange={(e) => setOtp(e.target.value.replace(/\D/g, ""))}
          />
          <button className="btn btn-primary" disabled={busy} type="submit">
            <ShieldCheck size={16} aria-hidden="true" /> {busy ? "Verifying…" : "Verify & Continue to Chat"}
          </button>
          <div className="between" style={{ fontSize: ".82rem" }}>
            <button type="button" className="msg-action-btn" onClick={() => setStep("phone")}>← Change number</button>
            <button type="button" className="msg-action-btn" disabled={cooldown > 0 || busy} onClick={requestOtp}>
              {cooldown > 0 ? `Resend in ${cooldown}s` : "Resend OTP"}
            </button>
          </div>
        </form>
      )}

      {err && <div className="alert alert-error">{err}</div>}
      {msg && <div className="alert alert-success">{msg}</div>}

      <div className="between" style={{ fontSize: ".83rem", borderTop: "1px solid var(--border)", paddingTop: ".75rem" }}>
        <Link to="/login">Password Login</Link>
        <Link to="/chat">Continue as Guest</Link>
      </div>
    </div>
  );
}
