import { useMemo, useState } from "react";
import { Clock, ExternalLink, List, Map as MapIcon, Navigation, Phone, RefreshCw, ShieldCheck, X } from "lucide-react";
import { EmptyState } from "../components/EmptyState";
import { HospitalCard } from "../components/HospitalCard";
import { HospitalMap } from "../components/HospitalMap";
import { LocationSelector } from "../components/LocationSelector";
import { useLanguage } from "../context/LanguageContext";
import { useGeolocation } from "../hooks/useGeolocation";
import { hospitalService } from "../services/hospitalService";
import {
  clearLocationSession,
  getLastResolvedLabel,
  getLocationPreference,
  getSavedManualLocation,
  saveLastResolvedLabel,
  saveManualLocation,
  setLocationPreference,
} from "../utils/locationPrefs";

const FILTER_OPTIONS = [
  ["all", "All Facilities"],
  ["government", "Government"],
  ["phc_chc", "PHC / CHC"],
  ["private", "Private"],
  ["clinic", "Clinics"],
  ["diagnostic", "Diagnostics"],
  ["pharmacy", "Pharmacies"],
  ["emergency", "Emergency"],
  ["multispecialty", "Multi-Speciality"],
  ["specialty", "Specialty"],
];

const DISTANCE_PRESETS = [2000, 5000, 10000, 25000];

export function HospitalsPage() {
  const { t, dir } = useLanguage();
  const { locating, getPosition } = useGeolocation();

  const savedPref = getLocationPreference();
  const [showPermissionPrompt, setShowPermissionPrompt] = useState(savedPref !== "not_now" && savedPref !== "manual");
  const [location, setLocation] = useState(() => getSavedManualLocation());
  const [nameQuery, setNameQuery] = useState("");
  const [specialty, setSpecialty] = useState("");
  const [ftype, setFtype] = useState("all");
  const [radius, setRadius] = useState(5000);
  const [customKm, setCustomKm] = useState("");
  const [viewMode, setViewMode] = useState("list"); // list | map

  const [coords, setCoords] = useState(null);
  const [resolvedLabel, setResolvedLabel] = useState(() => getLastResolvedLabel());
  const [locDetails, setLocDetails] = useState(null);
  const [source, setSource] = useState("");
  const [coverageNotice, setCoverageNotice] = useState("");

  const [items, setItems] = useState([]);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [searched, setSearched] = useState(false);
  const [selected, setSelected] = useState(null);

  const runFetch = async (fn, labelOverride = "") => {
    setBusy(true);
    setErr("");
    setSearched(true);
    try {
      const r = await fn();
      setItems(r.hospitals || []);
      setSource(r.source || "OpenStreetMap");
      setCoverageNotice(r.coverage_notice || "");
      const areaLabel = r.resolved_location || labelOverride;
      if (areaLabel) {
        setResolvedLabel(areaLabel);
        saveLastResolvedLabel(areaLabel);
      }
      if (r.location_details) setLocDetails(r.location_details);
      if (r.center) setCoords(r.center);
    } catch (ex) {
      setErr(ex.message || "Unable to fetch nearby healthcare facilities right now.");
      setItems([]);
    } finally {
      setBusy(false);
    }
  };

  const triggerSearch = (nextType = ftype, nextRadius = radius, nextSpec = specialty) => {
    if (coords && !location.trim()) {
      runFetch(() => hospitalService.nearby(coords.lat, coords.lon, nextRadius, nextType, nextSpec));
    } else if (location.trim()) {
      setLocationPreference("manual");
      saveManualLocation(location.trim());
      setShowPermissionPrompt(false);
      runFetch(() => hospitalService.search(location.trim(), nextRadius, nextType, nextSpec));
    }
  };

  const handleManualSubmit = (e) => {
    if (e) e.preventDefault();
    triggerSearch(ftype, radius, specialty);
  };

  const handleAllowLocation = async () => {
    setErr("");
    try {
      const pos = await getPosition();
      setLocationPreference("gps_allowed");
      setShowPermissionPrompt(false);
      setCoords(pos);
      setLocation("");
      await runFetch(() => hospitalService.nearby(pos.lat, pos.lon, radius, ftype, specialty));
    } catch (ex) {
      setErr(ex.message);
      setShowPermissionPrompt(false);
      setTimeout(() => document.getElementById("manual-location-input")?.focus(), 50);
    }
  };

  const handleApplyCustomKm = () => {
    const km = Number(customKm);
    if (!Number.isFinite(km) || km < 1 || km > 25) {
      setErr("Custom distance must be between 1 km and 25 km.");
      return;
    }
    const nextR = Math.round(km * 1000);
    setRadius(nextR);
    if (coords || location.trim()) triggerSearch(ftype, nextR, specialty);
  };

  const handleChangeLocation = () => {
    setCoords(null);
    setResolvedLabel("");
    setLocDetails(null);
    setLocation("");
    setItems([]);
    setSearched(false);
    setShowPermissionPrompt(true);
    clearLocationSession();
  };

  const visibleItems = useMemo(() => {
    const q = nameQuery.trim().toLowerCase();
    if (!q) return items;
    return items.filter((h) => `${h.name} ${h.address} ${h.specialties}`.toLowerCase().includes(q));
  }, [items, nameQuery]);

  const gov = visibleItems.filter((h) => h.facility_type === "government" || h.facility_type === "phc_chc");
  const pvt = visibleItems.filter((h) => h.facility_type === "private");
  const clinics = visibleItems.filter((h) => ["clinic", "diagnostic", "pharmacy"].includes(h.facility_type));
  const other = visibleItems.filter((h) => h.facility_type === "unknown");

  return (
    <div className="stack-lg" dir={dir}>
      <div className="card stack">
        <div className="between">
          <div>
            <h1 style={{ fontSize: "1.5rem", margin: 0 }}>{t("hospitals")}</h1>
            <p style={{ margin: ".2rem 0 0", fontSize: ".86rem", color: "var(--muted)" }}>
              Free OpenStreetMap discovery for hospitals, PHCs/CHCs, clinics, labs &amp; pharmacies — zero fabricated entries.
            </p>
          </div>
          <div className="row" style={{ gap: ".4rem" }}>
            {source && <span className="badge badge-green"><ShieldCheck size={12} aria-hidden="true" /> {source}</span>}
            <div className="row" style={{ gap: ".25rem", flexWrap: "nowrap" }}>
              <button type="button" className={`btn btn-sm ${viewMode === "list" ? "btn-primary" : "btn-secondary"}`} onClick={() => setViewMode("list")}>
                <List size={14} aria-hidden="true" /> List
              </button>
              <button type="button" className={`btn btn-sm ${viewMode === "map" ? "btn-primary" : "btn-secondary"}`} onClick={() => setViewMode("map")}>
                <MapIcon size={14} aria-hidden="true" /> Map
              </button>
            </div>
          </div>
        </div>

        <LocationSelector
          showPermissionPrompt={showPermissionPrompt}
          locating={locating}
          busy={busy}
          location={location}
          radius={radius}
          onLocationChange={setLocation}
          onRadiusChange={(r) => { setRadius(r); if (coords || location.trim()) triggerSearch(ftype, r, specialty); }}
          onAllowLocation={handleAllowLocation}
          onEnterManual={() => { setLocationPreference("manual"); setShowPermissionPrompt(false); setTimeout(() => document.getElementById("manual-location-input")?.focus(), 50); }}
          onNotNow={() => { setLocationPreference("not_now"); setShowPermissionPrompt(false); }}
          onSubmitManual={handleManualSubmit}
          onVerifiedDirectory={() => runFetch(() => hospitalService.verified(location, ftype), "Verified Partner Directory")}
        />

        {/* Distance Presets + Custom + Name & Specialty Filter */}
        <div className="row" style={{ gap: ".4rem" }}>
          <span style={{ fontSize: ".78rem", color: "var(--muted)", fontWeight: 600 }}>Distance:</span>
          {DISTANCE_PRESETS.map((m) => (
            <button key={m} type="button" className={`quick-chip${radius === m ? " active-chip" : ""}`} onClick={() => { setRadius(m); if (coords || location.trim()) triggerSearch(ftype, m, specialty); }}>
              Within {m / 1000} km
            </button>
          ))}
          <input className="input" type="number" min={1} max={25} placeholder="Custom km" style={{ width: 105, minHeight: 36, fontSize: ".8rem" }} value={customKm} onChange={(e) => setCustomKm(e.target.value)} />
          <button type="button" className="btn btn-secondary btn-sm" onClick={handleApplyCustomKm}>Apply</button>
        </div>

        <div className="row" style={{ gap: ".5rem" }}>
          <input className="input" style={{ flex: 1, minWidth: 180, minHeight: 38, fontSize: ".84rem" }} placeholder="Filter results by hospital / clinic name…" value={nameQuery} onChange={(e) => setNameQuery(e.target.value)} />
          <select className="select" style={{ width: "auto", minHeight: 38, fontSize: ".84rem" }} aria-label="Specialty preference" value={specialty} onChange={(e) => { setSpecialty(e.target.value); if (coords || location.trim()) triggerSearch(ftype, radius, e.target.value); }}>
            <option value="">Any Specialty</option>
            <option value="cardiologist">Cardiology</option>
            <option value="dermatologist">Dermatology (Skin)</option>
            <option value="neurologist">Neurology</option>
            <option value="orthopedic">Orthopedics</option>
            <option value="pediatrician">Pediatrics</option>
            <option value="gynecologist">Gynecology</option>
            <option value="ent">ENT</option>
            <option value="ophthalmologist">Ophthalmology (Eye)</option>
            <option value="dentist">Dental</option>
            <option value="pulmonologist">Pulmonology (Lung)</option>
            <option value="gastroenterologist">Gastroenterology</option>
            <option value="endocrinologist">Endocrinology / Diabetes</option>
            <option value="psychiatrist">Psychiatry / Mental Health</option>
          </select>
        </div>

        <div className="row" role="group" aria-label="Facility category filters" style={{ gap: ".35rem" }}>
          {FILTER_OPTIONS.map(([val, label]) => (
            <button key={val} type="button" className={`quick-chip${ftype === val ? " active-chip" : ""}`} onClick={() => { setFtype(val); if (coords || location.trim()) triggerSearch(val, radius, specialty); }}>
              {label}
            </button>
          ))}
        </div>

        {resolvedLabel && (
          <div className="between" style={{ fontSize: ".82rem", color: "var(--text-soft)", borderTop: "1px solid var(--border)", paddingTop: ".55rem" }}>
            <div>
              <strong>Active location:</strong> {resolvedLabel}
              {locDetails?.postal_code ? ` · PIN ${locDetails.postal_code}` : ""}
              {locDetails?.country ? ` · ${locDetails.country}` : ""}
              {searched ? ` (${visibleItems.length} found)` : ""}
            </div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={handleChangeLocation}>
              <RefreshCw size={13} aria-hidden="true" /> Change Location
            </button>
          </div>
        )}

        {coverageNotice && (
          <div style={{ fontSize: ".75rem", color: "var(--muted)" }}>{coverageNotice}</div>
        )}

        {err && (
          <div className="alert alert-error between">
            <span>{err}</span>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => (coords && !location.trim() ? handleAllowLocation() : handleManualSubmit())}>Retry</button>
          </div>
        )}
      </div>

      {busy && (
        <div className="grid-2">
          {[1, 2, 3, 4].map((n) => (
            <div key={n} className="card stack" style={{ gap: ".6rem" }}>
              <div className="skeleton" style={{ height: 20, width: "68%" }} />
              <div className="skeleton" style={{ height: 14, width: "90%" }} />
              <div className="skeleton" style={{ height: 14, width: "45%" }} />
            </div>
          ))}
        </div>
      )}

      {searched && !busy && !err && visibleItems.length === 0 && (
        <EmptyState title="No matching facilities found" description="Try widening the distance (10 km or 25 km), choosing 'All Facilities', or searching a nearby city or 6-digit PIN code." />
      )}

      {!busy && visibleItems.length > 0 && viewMode === "map" && (
        <HospitalMap center={coords} hospitals={visibleItems} onSelect={setSelected} />
      )}

      {!busy && viewMode === "list" && (
        <>
          {gov.length > 0 && (
            <section className="stack">
              <h2 style={{ fontSize: "1.15rem", color: "var(--success)", margin: 0 }}>Government Hospitals &amp; PHCs/CHCs ({gov.length})</h2>
              <div className="grid-2">{gov.map((h) => <HospitalCard key={`${h.name}-${h.lat}-${h.lon}`} hospital={h} onViewDetails={setSelected} />)}</div>
            </section>
          )}
          {pvt.length > 0 && (
            <section className="stack">
              <h2 style={{ fontSize: "1.15rem", color: "var(--primary)", margin: 0 }}>Private Hospitals ({pvt.length})</h2>
              <div className="grid-2">{pvt.map((h) => <HospitalCard key={`${h.name}-${h.lat}-${h.lon}`} hospital={h} onViewDetails={setSelected} />)}</div>
            </section>
          )}
          {clinics.length > 0 && (
            <section className="stack">
              <h2 style={{ fontSize: "1.15rem", color: "var(--cyan)", margin: 0 }}>Clinics, Diagnostic Labs &amp; Pharmacies ({clinics.length})</h2>
              <div className="grid-2">{clinics.map((h) => <HospitalCard key={`${h.name}-${h.lat}-${h.lon}`} hospital={h} onViewDetails={setSelected} />)}</div>
            </section>
          )}
          {other.length > 0 && (
            <section className="stack">
              <h2 style={{ fontSize: "1.15rem", color: "var(--text-soft)", margin: 0 }}>Other Nearby Hospitals ({other.length})</h2>
              <div className="grid-2">{other.map((h) => <HospitalCard key={`${h.name}-${h.lat}-${h.lon}`} hospital={h} onViewDetails={setSelected} />)}</div>
            </section>
          )}
        </>
      )}

      {selected && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="hosp-modal-title" onClick={() => setSelected(null)}>
          <div className="card modal-card stack" onClick={(e) => e.stopPropagation()}>
            <div className="between" style={{ alignItems: "flex-start" }}>
              <div>
                <h2 id="hosp-modal-title" style={{ fontSize: "1.2rem", margin: 0 }}>{selected.name}</h2>
                <div className="row" style={{ marginTop: ".3rem" }}>
                  <span className="badge badge-blue">{selected.facility_type === "unknown" ? "Ownership unverified" : selected.facility_type}</span>
                  {selected.emergency_capable && <span className="badge badge-red">Emergency Capable</span>}
                  {selected.specialty_match && <span className="badge badge-green">Specialty listed in OSM</span>}
                  {selected.distance_km !== undefined && <span className="badge">{Number(selected.distance_km).toFixed(2)} km away</span>}
                </div>
              </div>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => setSelected(null)} aria-label="Close details"><X size={16} aria-hidden="true" /></button>
            </div>
            <div className="stack" style={{ gap: ".45rem", fontSize: ".88rem" }}>
              <div><strong>Address:</strong> {selected.address || "Not listed in map source"}</div>
              <div><strong>Contact Number:</strong> {selected.phone || "Unavailable — verify locally before visiting"}</div>
              <div><strong>Specialties:</strong> {Array.isArray(selected.specialties) ? selected.specialties.join(", ") || "Not listed" : selected.specialties || "Not listed"}</div>
              <div className="row" style={{ gap: ".35rem" }}><Clock size={14} aria-hidden="true" /><strong>Hours:</strong> {selected.opening_hours || "Not verified — call ahead"}</div>
              <div style={{ fontSize: ".75rem", color: "var(--muted)" }}>Source: {selected.source_name || source} · Checked {selected.verified_at ? new Date(selected.verified_at).toLocaleString() : "now"}</div>
            </div>
            <div className="row">
              {selected.phone && <a className="btn btn-primary btn-sm" href={`tel:${selected.phone}`}><Phone size={14} aria-hidden="true" /> Call Now</a>}
              {selected.directions_url && <a className="btn btn-secondary btn-sm" href={selected.directions_url} target="_blank" rel="noopener noreferrer"><Navigation size={14} aria-hidden="true" /> Get Directions</a>}
              {selected.website && <a className="btn btn-secondary btn-sm" href={selected.website} target="_blank" rel="noopener noreferrer"><ExternalLink size={14} aria-hidden="true" /> Website</a>}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
