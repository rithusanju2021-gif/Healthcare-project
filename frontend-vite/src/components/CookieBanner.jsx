import { useState } from "react";
import { Link } from "react-router-dom";
import { Cookie } from "lucide-react";

const KEY = "arogya_cookie_notice_ack";

export function CookieBanner() {
  const [visible, setVisible] = useState(() => {
    try {
      return !localStorage.getItem(KEY);
    } catch {
      return true;
    }
  });

  if (!visible) return null;

  const dismiss = () => {
    try {
      localStorage.setItem(KEY, "1");
    } catch {
      /* ignore */
    }
    setVisible(false);
  };

  return (
    <div
      role="region"
      aria-label="Cookie notice"
      style={{
        position: "fixed",
        bottom: 72,
        left: 16,
        right: 16,
        zIndex: 50,
        maxWidth: 680,
        marginInline: "auto",
      }}
      className="card between"
    >
      <div className="row" style={{ flexWrap: "nowrap", alignItems: "flex-start", gap: ".65rem", flex: 1 }}>
        <Cookie size={18} style={{ color: "var(--primary)", flex: "none", marginTop: 2 }} aria-hidden="true" />
        <p style={{ margin: 0, fontSize: ".8rem", color: "var(--text-soft)" }}>
          We use essential HttpOnly cookies for secure sign-in and temporary guest sessions — never medical info or invasive fingerprinting.{" "}
          <Link to="/privacy">Privacy details</Link>
        </p>
      </div>
      <button type="button" className="btn btn-primary btn-sm" onClick={dismiss}>
        Got it
      </button>
    </div>
  );
}
