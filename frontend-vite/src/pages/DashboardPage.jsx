import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CalendarCheck, Clock, MapPin, MessageSquareHeart, Stethoscope } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { apiRequest } from "../services/api";
import { formatDateTime } from "../utils/format";

export function DashboardPage() {
  const { user } = useAuth();
  const { t, speechCode } = useLanguage();
  const [upcoming, setUpcoming] = useState(null);
  const [recent, setRecent] = useState([]);

  useEffect(() => {
    if (!user) return;
    apiRequest("/api/appointments/mine")
      .then((r) => setUpcoming((r.appointments || []).find((a) => ["pending", "confirmed"].includes(a.status)) || null))
      .catch(() => undefined);
    apiRequest("/api/chat/sessions")
      .then((r) => setRecent((r.sessions || []).slice(0, 4)))
      .catch(() => undefined);
  }, [user]);

  return (
    <div className="stack-lg">
      <section className="card">
        <h1 style={{ fontSize: "1.6rem", margin: "0 0 .25rem" }}>
          {t("welcome")}{user ? `, ${user.full_name}` : ""}
        </h1>
        <p style={{ margin: 0, color: "var(--muted)", fontSize: ".92rem" }}>{t("heroSub")}</p>
      </section>

      <section className="grid-3">
        <Link to="/chat" className="card card-link">
          <span className="icon-box"><MessageSquareHeart size={22} aria-hidden="true" /></span>
          <strong>{t("startChat")}</strong>
          <span style={{ fontSize: ".82rem", color: "var(--muted)" }}>Short, clear answers by text or voice.</span>
        </Link>
        <Link to="/hospitals" className="card card-link">
          <span className="icon-box green"><MapPin size={22} aria-hidden="true" /></span>
          <strong>{t("findHospitals")}</strong>
          <span style={{ fontSize: ".82rem", color: "var(--muted)" }}>Real government and private hospitals near you.</span>
        </Link>
        <Link to="/doctors" className="card card-link">
          <span className="icon-box cyan"><Stethoscope size={22} aria-hidden="true" /></span>
          <strong>{t("findSpecialists")}</strong>
          <span style={{ fontSize: ".82rem", color: "var(--muted)" }}>Browse verified specialists and book a slot.</span>
        </Link>
      </section>

      <section className="grid-2">
        <div className="card stack">
          <div className="between">
            <strong className="row" style={{ gap: ".4rem" }}><CalendarCheck size={17} color="#1D4ED8" aria-hidden="true" /> {t("upcomingAppt")}</strong>
            <Link to="/appointments" style={{ fontSize: ".82rem", fontWeight: 600 }}>{t("bookAppt")}</Link>
          </div>
          {upcoming ? (
            <div style={{ background: "#F8FAFC", border: "1px solid var(--border)", borderRadius: 12, padding: ".75rem" }}>
              <div className="between">
                <code style={{ fontSize: ".76rem" }}>{upcoming.booking_ref}</code>
                <span className="badge badge-blue">{upcoming.status}</span>
              </div>
              <div style={{ fontWeight: 600, marginTop: 4 }}>{upcoming.doctor?.full_name || "Doctor"}</div>
              <div style={{ fontSize: ".8rem", color: "var(--muted)" }}>{upcoming.hospital?.name || "Hospital"} · {formatDateTime(upcoming.starts_at, speechCode)}</div>
            </div>
          ) : (
            <p style={{ margin: 0, fontSize: ".88rem", color: "var(--muted)" }}>No upcoming appointment right now.</p>
          )}
        </div>

        <div className="card stack">
          <div className="between">
            <strong className="row" style={{ gap: ".4rem" }}><Clock size={17} color="#1D4ED8" aria-hidden="true" /> {t("recentActivity")}</strong>
            <Link to="/history" style={{ fontSize: ".82rem", fontWeight: 600 }}>{t("history")}</Link>
          </div>
          {recent.length ? (
            <div className="stack" style={{ gap: ".45rem" }}>
              {recent.map((s) => (
                <div key={s.session_id} className="between" style={{ background: "#F8FAFC", border: "1px solid var(--border)", borderRadius: 10, padding: ".5rem .7rem", fontSize: ".84rem" }}>
                  <span>{s.title}</span>
                  <span style={{ fontSize: ".75rem", color: "var(--muted)" }}>{formatDateTime(s.updated_at, speechCode)}</span>
                </div>
              ))}
            </div>
          ) : (
            <p style={{ margin: 0, fontSize: ".88rem", color: "var(--muted)" }}>No recent chats yet.</p>
          )}
        </div>
      </section>
    </div>
  );
}
