import { Link, NavLink } from "react-router-dom";
import { Building2, CalendarCheck, Home, MessageSquareHeart, User } from "lucide-react";
import { CookieBanner } from "../components/CookieBanner";
import { LanguageSelector } from "../components/LanguageSelector";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";

export function PatientLayout({ children }) {
  const { t, dir } = useLanguage();
  const { user } = useAuth();

  const desktopLinks = [
    ["/dashboard", t("dashboard")],
    ["/chat", t("assistant")],
    ["/hospitals", t("hospitals")],
    ["/doctors", t("doctors")],
    ["/appointments", t("appointments")],
    ["/reports", t("reports")],
    ["/history", t("history")],
    ["/profile", t("profile")],
  ];

  const mobileLinks = [
    ["/dashboard", t("mHome"), Home],
    ["/chat", t("mChat"), MessageSquareHeart],
    ["/hospitals", t("mHospitals"), Building2],
    ["/appointments", t("mAppointments"), CalendarCheck],
    ["/profile", t("mProfile"), User],
  ];

  return (
    <div dir={dir}>
      <header className="topbar">
        <div className="container topbar-inner">
          <Link to="/" className="brand">
            <img src="/logo.svg" alt="" width="32" height="32" />
            <span>{t("brand")}</span>
          </Link>

          <nav className="desktop-nav" aria-label="Main navigation">
            {desktopLinks.map(([to, label]) => (
              <NavLink key={to} to={to} className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>
                {label}
              </NavLink>
            ))}
          </nav>

          <div className="row" style={{ flexWrap: "nowrap", gap: ".45rem" }}>
            <LanguageSelector compact />
            {!user && (
              <Link to="/login" className="btn btn-primary btn-sm">
                {t("login")}
              </Link>
            )}
          </div>
        </div>
      </header>

      <main className="page-shell">
        <div className="container">{children}</div>
      </main>

      <footer className="site-footer">
        {t("disclaimer")} · <Link to="/about">About</Link> · <Link to="/prevention">Prevention</Link> · <Link to="/privacy">Privacy</Link> · <Link to="/disclaimer">Disclaimer</Link>
        <div style={{ marginTop: 4 }}>Emergency (India): <strong>112</strong> / <strong>108</strong> · Tele-MANAS: <strong>14416</strong></div>
      </footer>

      <nav className="bottom-nav" aria-label="Mobile navigation">
        {mobileLinks.map(([to, label, Icon]) => (
          <NavLink key={to} to={to} className={({ isActive }) => (isActive ? "active" : "")}>
            <Icon size={20} aria-hidden="true" />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>
      <CookieBanner />
    </div>
  );
}
