import { useState } from "react";
import { Link } from "react-router-dom";
import { Bookmark, Check, Navigation, Phone, Stethoscope } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { apiRequest } from "../services/api";

export function HospitalCard({ hospital }) {
  const { user } = useAuth();
  const { t } = useLanguage();
  const [saved, setSaved] = useState(false);
  const isGov = hospital.facility_type === "government";
  const specTxt = Array.isArray(hospital.specialties) ? hospital.specialties.join(", ") : hospital.specialties || "";

  const handleSave = async () => {
    try {
      await apiRequest("/api/patients/saved-hospitals", {
        method: "POST",
        body: JSON.stringify({
          hospital_name: hospital.name,
          facility_type: hospital.facility_type || "unknown",
          address: hospital.address || "",
          phone: hospital.phone || "",
          directions_url: hospital.directions_url || "",
        }),
      });
      setSaved(true);
    } catch {
      /* ignore */
    }
  };

  return (
    <article className="card stack" style={{ gap: ".55rem" }}>
      <div className="between" style={{ alignItems: "flex-start" }}>
        <strong style={{ fontSize: ".95rem" }}>{hospital.name}</strong>
        <span className={`badge ${isGov ? "badge-green" : "badge-blue"}`}>
          {isGov ? "Government" : "Private"}
        </span>
      </div>
      <div style={{ fontSize: ".82rem", color: "var(--muted)" }}>{hospital.address || "Address unavailable"}</div>
      {specTxt && <div style={{ fontSize: ".8rem", color: "var(--text-soft)" }}>Specialties: {specTxt}</div>}
      {hospital.distance_km !== undefined && (
        <div style={{ fontSize: ".8rem", fontWeight: 600 }}>{Number(hospital.distance_km).toFixed(1)} km away</div>
      )}
      <div className="row" style={{ marginTop: ".2rem" }}>
        {hospital.phone ? (
          <a className="btn btn-secondary btn-sm" href={`tel:${hospital.phone}`}>
            <Phone size={14} aria-hidden="true" /> {t("contact")}
          </a>
        ) : (
          <span style={{ fontSize: ".78rem", color: "var(--muted)" }}>Phone unavailable</span>
        )}
        {hospital.directions_url && (
          <a className="btn btn-secondary btn-sm" href={hospital.directions_url} target="_blank" rel="noopener noreferrer">
            <Navigation size={14} aria-hidden="true" /> {t("directions")}
          </a>
        )}
        <Link className="btn btn-primary btn-sm" to="/doctors">
          <Stethoscope size={14} aria-hidden="true" /> {t("viewDoctors")}
        </Link>
        {user && (
          <button type="button" className="btn btn-secondary btn-sm" onClick={handleSave} disabled={saved}>
            {saved ? <Check size={14} aria-hidden="true" /> : <Bookmark size={14} aria-hidden="true" />}
            {saved ? "Saved" : "Save"}
          </button>
        )}
      </div>
    </article>
  );
}
