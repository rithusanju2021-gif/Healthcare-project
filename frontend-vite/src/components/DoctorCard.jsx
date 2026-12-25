import { Link } from "react-router-dom";
import { useLanguage } from "../context/LanguageContext";

export function DoctorCard({ doctor }) {
  const { t } = useLanguage();
  return (
    <article className="card stack" style={{ justifyContent: "space-between", gap: ".6rem" }}>
      <div className="stack" style={{ gap: ".2rem" }}>
        <strong style={{ fontSize: "1rem" }}>{doctor.full_name}</strong>
        <span style={{ fontSize: ".82rem", color: "var(--primary)", fontWeight: 600 }}>{doctor.specialty || "General"}</span>
        <span style={{ fontSize: ".8rem", color: "var(--text-soft)" }}>{doctor.qualifications || "Qualifications verified"}</span>
        <span style={{ fontSize: ".78rem", color: "var(--muted)" }}>
          {doctor.hospitals?.length ? doctor.hospitals.map((h) => h.name).join(", ") : "Hospital affiliation pending"}
        </span>
        <span style={{ fontSize: ".84rem", fontWeight: 600, marginTop: ".25rem" }}>
          {doctor.consultation_fee !== null && doctor.consultation_fee !== undefined
            ? `₹${doctor.consultation_fee} · ${String(doctor.consultation_mode || "in_person").replace("_", " ")}`
            : "Fee not listed"}
        </span>
      </div>
      <Link className="btn btn-primary btn-sm" to="/appointments">{t("bookAppt")}</Link>
    </article>
  );
}
