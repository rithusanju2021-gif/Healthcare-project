import { Link } from "react-router-dom";
import { Globe, MapPin, MessageSquareHeart, ShieldCheck, Stethoscope } from "lucide-react";
import { useLanguage } from "../context/LanguageContext";

export function HomePage() {
  const { t, languages } = useLanguage();
  return (
    <div className="stack-lg">
      <section className="card grid-2" style={{ alignItems: "center", padding: "clamp(1.25rem, 3vw, 2.25rem)", gap: "1.5rem" }}>
        <div className="stack">
          <span className="badge badge-blue" style={{ width: "fit-content" }}>
            <Globe size={13} aria-hidden="true" /> 8 Languages · Simple &amp; Safe · Verified Data
          </span>
          <h1 style={{ fontSize: "clamp(1.75rem, 4vw, 2.65rem)", margin: 0, lineHeight: 1.14 }}>
            {t("heroTitle")}
          </h1>
          <p style={{ color: "var(--muted)", margin: 0, fontSize: "1.02rem" }}>{t("heroSub")}</p>
          <div className="row" style={{ marginTop: ".35rem" }}>
            <Link to="/chat" className="btn btn-primary">
              <MessageSquareHeart size={18} aria-hidden="true" /> {t("startChat")}
            </Link>
            <Link to="/hospitals" className="btn btn-secondary">
              <MapPin size={18} aria-hidden="true" /> {t("findHospitals")}
            </Link>
            <Link to="/doctors" className="btn btn-secondary">
              <Stethoscope size={18} aria-hidden="true" /> {t("findSpecialists")}
            </Link>
          </div>
          <div className="row" style={{ gap: ".35rem", marginTop: ".25rem" }}>
            {languages.map((l) => (
              <span key={l.code} className="badge" style={{ fontSize: ".72rem" }}>{l.native}</span>
            ))}
          </div>
        </div>

        <div style={{ display: "grid", placeItems: "center" }}>
          <img
            src="/hero-8-languages.jpg"
            width="640"
            height="480"
            loading="eager"
            decoding="async"
            alt="Arogya AI healthcare chatbot illustration showing a smartphone conversation, medical shield cross, pulse monitor, and an 8 Languages badge"
            style={{
              width: "100%",
              maxWidth: 460,
              height: "auto",
              aspectRatio: "4 / 3",
              objectFit: "cover",
              borderRadius: 20,
              border: "1px solid var(--border)",
              boxShadow: "0 14px 34px rgba(29, 78, 216, 0.10)",
            }}
          />
        </div>
      </section>

      <section className="grid-3">
        <div className="card">
          <h2 style={{ fontSize: "1.05rem", margin: "0 0 .3rem" }}>1. Share how you feel</h2>
          <p style={{ fontSize: ".88rem", color: "var(--muted)", margin: 0 }}>
            Short, friendly questions by text or voice across 8 languages — English, Tamil, Hindi, Telugu, Kannada, Malayalam, Arabic &amp; French.
          </p>
        </div>
        <div className="card">
          <h2 style={{ fontSize: "1.05rem", margin: "0 0 .3rem" }}>2. Find real hospitals</h2>
          <p style={{ fontSize: ".88rem", color: "var(--muted)", margin: 0 }}>
            Government and private hospitals sorted by distance near you with verified contact links.
          </p>
        </div>
        <div className="card">
          <h2 style={{ fontSize: "1.05rem", margin: "0 0 .3rem" }}>3. Request an appointment</h2>
          <p style={{ fontSize: ".88rem", color: "var(--muted)", margin: 0 }}>
            Guided 5-step booking with verified doctors, open slots, and clear status updates.
          </p>
        </div>
      </section>

      <section className="card row" style={{ justifyContent: "space-between", background: "var(--primary-soft)", borderColor: "#BFDBFE" }}>
        <div className="row" style={{ gap: ".6rem" }}>
          <ShieldCheck size={20} color="#1D4ED8" aria-hidden="true" />
          <span style={{ fontSize: ".88rem", color: "var(--text-soft)" }}>
            <strong>Privacy &amp; Safety First:</strong> Non-diagnostic awareness backed by WHO/MoHFW references. Emergency warning signs always surface <strong>112 / 108</strong> immediately.
          </span>
        </div>
        <Link to="/chat" className="btn btn-primary btn-sm">Try as Guest</Link>
      </section>
    </div>
  );
}
