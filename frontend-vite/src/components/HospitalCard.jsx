import { useState } from "react";
import { Bookmark, Check, Clock, ExternalLink, Info, MapPin, Navigation, Phone, Siren, Stethoscope } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { apiRequest } from "../services/api";

export function HospitalCard({ hospital, onViewDetails }) {
  const { user } = useAuth();
  const { t } = useLanguage();
  const [saved, setSaved] = useState(false);

  const ftype = hospital.facility_type || "unknown";
  const badgeMeta =
    ftype === "government"
      ? { label: "Government", cls: "badge-green" }
      : ftype === "phc_chc"
        ? { label: "PHC / CHC", cls: "badge-green" }
        : ftype === "private"
          ? { label: "Private", cls: "badge-blue" }
          : ftype === "clinic"
            ? { label: "Clinic", cls: "" }
            : ftype === "diagnostic"
              ? { label: "Diagnostic Lab", cls: "" }
              : ftype === "pharmacy"
                ? { label: "Pharmacy", cls: "" }
                : { label: "Hospital", cls: "" };

  const specTxt = Array.isArray(hospital.specialties) ? hospital.specialties.join(", ") : hospital.specialties || "";

  const handleSave = async () => {
    try {
      await apiRequest("/api/patients/saved-hospitals", {
        method: "POST",
        body: JSON.stringify({
          hospital_name: hospital.name,
          facility_type: ftype,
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
    <article className="card stack" style={{ gap: ".55rem", height: "100%", display: "flex", flexDirection: "column" }}>
      <div className="between" style={{ alignItems: "flex-start", gap: ".5rem" }}>
        <strong style={{ fontSize: ".97rem", lineHeight: 1.3 }}>{hospital.name}</strong>
        {hospital.distance_km !== undefined && (
          <span className="badge badge-blue" style={{ flex: "none" }}>
            <MapPin size={11} aria-hidden="true" /> {Number(hospital.distance_km).toFixed(1)} km
          </span>
        )}
      </div>

      <div className="row" style={{ gap: ".35rem" }}>
        <span className={`badge ${badgeMeta.cls}`}>{badgeMeta.label}</span>
        {hospital.specialty_match && (
          <span className="badge badge-green">Specialty listed</span>
        )}
        {hospital.emergency_capable && (
          <span className="badge badge-red"><Siren size={11} aria-hidden="true" /> Emergency</span>
        )}
        {(hospital.categories || []).includes("multispecialty") && (
          <span className="badge">Multi-Speciality</span>
        )}
      </div>

      <div style={{ fontSize: ".82rem", color: "var(--muted)" }}>
        {hospital.address || "Address not listed in map data"}
      </div>

      {specTxt && (
        <div style={{ fontSize: ".79rem", color: "var(--text-soft)" }}>
          <strong>Specialties:</strong> {specTxt}
        </div>
      )}

      {hospital.opening_hours && (
        <div className="row" style={{ gap: ".3rem", fontSize: ".78rem", color: "var(--text-soft)" }}>
          <Clock size={13} aria-hidden="true" /> {hospital.opening_hours}
        </div>
      )}

      <div className="row" style={{ marginTop: "auto", paddingTop: ".35rem", gap: ".4rem" }}>
        {hospital.phone ? (
          <a className="btn btn-primary btn-sm" href={`tel:${hospital.phone}`}>
            <Phone size={14} aria-hidden="true" /> Call Now
          </a>
        ) : (
          <span className="badge" style={{ fontSize: ".72rem" }}>Phone unavailable</span>
        )}
        {hospital.directions_url && (
          <a className="btn btn-secondary btn-sm" href={hospital.directions_url} target="_blank" rel="noopener noreferrer">
            <Navigation size={14} aria-hidden="true" /> {t("directions")}
          </a>
        )}
        {onViewDetails && (
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => onViewDetails(hospital)}>
            <Info size={14} aria-hidden="true" /> View Details
          </button>
        )}
        {hospital.website && (
          <a className="btn btn-secondary btn-sm" href={hospital.website} target="_blank" rel="noopener noreferrer" aria-label="Website">
            <ExternalLink size={14} aria-hidden="true" />
          </a>
        )}
        <Link className="btn btn-secondary btn-sm" to="/doctors" title={t("viewDoctors")} aria-label={t("viewDoctors")}>
          <Stethoscope size={14} aria-hidden="true" />
        </Link>
        {user && (
          <button type="button" className="btn btn-secondary btn-sm" onClick={handleSave} disabled={saved} title="Save hospital" aria-label="Save hospital">
            {saved ? <Check size={14} aria-hidden="true" /> : <Bookmark size={14} aria-hidden="true" />}
          </button>
        )}
      </div>
    </article>
  );
}
