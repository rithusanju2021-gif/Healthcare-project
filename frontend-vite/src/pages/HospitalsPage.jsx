import { useState } from "react";
import { Clock, ExternalLink, MapPin, Navigation, Phone, RefreshCw, Search, ShieldCheck, X } from "lucide-react";
import { EmptyState } from "../components/EmptyState";
import { HospitalCard } from "../components/HospitalCard";
import { useLanguage } from "../context/LanguageContext";
import { useGeolocation } from "../hooks/useGeolocation";
import { apiRequest } from "../services/api";

const FILTER_OPTIONS = [
  ["all", "All Hospitals"],
  ["multispecialty", "Multi-Speciality"],
  ["government", "Government"],
  ["private", "Private"],
  ["emergency", "Emergency"],
  ["specialty", "Specialty"],
];

export function HospitalsPage() {
  const { t } = useLanguage();
  const { locating, getPosition } = useGeolocation();

  const [location, setLocation] = useState("");
  const [ftype, setFtype] = useState("all");
  const [radius, setRadius] = useState(8000);
  const [coords, setCoords] = useState(null);
  const [resolvedLabel, setResolvedLabel] = useState("");
  const [source, setSource] = useState("");

  const [gov, setGov] = useState([]);
  const [pvt, setPvt] = useState([]);
  const [other, setOther] = useState([]);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [searched, setSearched] = useState(false);
  const [selected, setSelected] = useState(null);
  const [showPermHint, setShowPermHint] = useState(false);

  const runSearch = async (url, labelOverride = "") => {
    setBusy(true);
    setErr("");
    setSearched(true);
    try {
      const r = await apiRequest(url);
      setGov(r.government_hospitals || []);
      setPvt(r.private_hospitals || []);
      setOther(r.unclassified_hospitals || []);
      setSource(r.source || "Verified Portal");
      if (r.resolved_location) setResolvedLabel(r.resolved_location);
      else if (labelOverride) setResolvedLabel(labelOverride);
      if (r.center) setCoords(r.center);
    } catch (ex) {
      setErr(ex.message || "Unable to fetch nearby hospitals right now. Please try again.");
      setGov([]);
      setPvt([]);
      setOther([]);
    } finally {
      setBusy(false);
    }
  };

  const handleManualSearch = (e, filterOverride = ftype) => {
    if (e) e.preventDefault();
    const q = location.trim();
    if (!q) {
      if (coords) {
        runSearch(`/api/hospitals/nearby?lat=${coords.lat}&lon=${coords.lon}&radius=${radius}&type=${filterOverride}`);
      }
      return;
    }
    runSearch(`/api/hospitals/search?location=${encodeURIComponent(q)}&radius=${radius}&type=${filterOverride}`);
  };

  const handleGps = async () => {
    setErr("");
    setShowPermHint(true);
    try {
      const pos = await getPosition();
      setCoords(pos);
      setLocation("");
      await runSearch(
        `/api/hospitals/nearby?lat=${pos.lat}&lon=${pos.lon}&radius=${radius}&type=${ftype}`,
        `Current GPS Location (${pos.lat.toFixed(3)}, ${pos.lon.toFixed(3)})`
      );
    } catch (ex) {
      setErr(ex.message || "Location permission denied. Enter your city, area, or 6-digit PIN code below.");
    }
  };

  const applyFilter = (nextType) => {
    setFtype(nextType);
    if (coords) {
      runSearch(`/api/hospitals/nearby?lat=${coords.lat}&lon=${coords.lon}&radius=${radius}&type=${nextType}`);
    } else if (location.trim()) {
      handleManualSearch(null, nextType);
    }
  };

  const totalCount = gov.length + pvt.length + other.length;

  return (
    <div className="stack-lg">
      <div className="card stack">
        <div className="between">
          <div>
            <h1 style={{ fontSize: "1.5rem", margin: 0 }}>{t("hospitals")}</h1>
            <p style={{ margin: ".2rem 0 0", fontSize: ".88rem", color: "var(--muted)" }}>
              Real nearby hospitals sorted by distance — zero invented addresses or phone numbers.
            </p>
          </div>
          {source && (
            <span className="badge badge-green">
              <ShieldCheck size={12} aria-hidden="true" /> Source: {source}
            </span>
          )}
        </div>

        <form onSubmit={handleManualSearch} className="row" style={{ gap: ".5rem" }}>
          <div style={{ position: "relative", flex: 1, minWidth: 220 }}>
            <Search size={16} style={{ position: "absolute", left: 12, top: "50%", transform: "translateY(-50%)", color: "var(--muted)" }} aria-hidden="true" />
            <input
              className="input"
              style={{ paddingLeft: 38 }}
              placeholder="City, area, landmark, or 6-digit PIN code"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
            />
          </div>
          <select className="select" style={{ width: "auto" }} aria-label="Search radius" value={radius} onChange={(e) => setRadius(Number(e.target.value))}>
            <option value={3000}>3 km</option>
            <option value={8000}>8 km</option>
            <option value={15000}>15 km</option>
            <option value={25000}>25 km</option>
          </select>
          <button type="submit" className="btn btn-primary" disabled={busy || (!location.trim() && !coords)}>
            Search
          </button>
          <button type="button" className="btn btn-secondary" disabled={busy || locating} onClick={handleGps}>
            <MapPin size={16} aria-hidden="true" /> {locating ? "Locating…" : "Use My Location"}
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            disabled={busy}
            onClick={() => runSearch(`/api/hospitals/verified?city=${encodeURIComponent(location)}&facility_type=${ftype}`, "Verified Partner Directory")}
          >
            Verified Directory
          </button>
        </form>

        {showPermHint && !coords && !err && (
          <div className="alert" style={{ background: "var(--primary-soft)", borderColor: "#BFDBFE", fontSize: ".82rem" }}>
            Your browser will ask for location access solely to find real hospitals near your coordinates. We never store your GPS location.
          </div>
        )}

        <div className="row" role="group" aria-label="Hospital filters" style={{ gap: ".4rem" }}>
          {FILTER_OPTIONS.map(([val, label]) => (
            <button
              key={val}
              type="button"
              className={`quick-chip${ftype === val ? " active-chip" : ""}`}
              onClick={() => applyFilter(val)}
            >
              {label}
            </button>
          ))}
        </div>

        {resolvedLabel && (
          <div className="between" style={{ fontSize: ".82rem", color: "var(--text-soft)", borderTop: "1px solid var(--border)", paddingTop: ".55rem" }}>
            <span><strong>Showing results near:</strong> {resolvedLabel} ({totalCount} found)</span>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => {
                setCoords(null);
                setResolvedLabel("");
                setGov([]);
                setPvt([]);
                setOther([]);
                setSearched(false);
              }}
            >
              <RefreshCw size={13} aria-hidden="true" /> Change Location
            </button>
          </div>
        )}

        {err && (
          <div className="alert alert-error between">
            <span>{err}</span>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => (coords ? handleGps() : handleManualSearch())}>
              Retry
            </button>
          </div>
        )}
      </div>

      {/* Loading Skeletons */}
      {busy && (
        <div className="grid-2">
          {[1, 2, 3, 4].map((n) => (
            <div key={n} className="card stack" style={{ gap: ".6rem" }}>
              <div className="skeleton" style={{ height: 20, width: "68%" }} />
              <div className="skeleton" style={{ height: 14, width: "90%" }} />
              <div className="skeleton" style={{ height: 14, width: "45%" }} />
              <div className="row"><div className="skeleton" style={{ height: 32, width: 96 }} /><div className="skeleton" style={{ height: 32, width: 110 }} /></div>
            </div>
          ))}
        </div>
      )}

      {searched && !busy && !err && totalCount === 0 && (
        <EmptyState
          title="No matching hospitals found"
          description="Try widening the radius (e.g., 15 km or 25 km), choosing 'All Hospitals', or entering a nearby major city or 6-digit PIN code."
        />
      )}

      {!busy && gov.length > 0 && (
        <section className="stack">
          <h2 style={{ fontSize: "1.15rem", color: "var(--success)", margin: 0 }}>Government Hospitals ({gov.length})</h2>
          <div className="grid-2">
            {gov.map((h) => (
              <HospitalCard key={`${h.name}-${h.lat}-${h.lon}`} hospital={h} onViewDetails={setSelected} />
            ))}
          </div>
        </section>
      )}

      {!busy && pvt.length > 0 && (
        <section className="stack">
          <h2 style={{ fontSize: "1.15rem", color: "var(--primary)", margin: 0 }}>Private Hospitals ({pvt.length})</h2>
          <div className="grid-2">
            {pvt.map((h) => (
              <HospitalCard key={`${h.name}-${h.lat}-${h.lon}`} hospital={h} onViewDetails={setSelected} />
            ))}
          </div>
        </section>
      )}

      {!busy && other.length > 0 && (
        <section className="stack">
          <h2 style={{ fontSize: "1.15rem", color: "var(--text-soft)", margin: 0 }}>Other Nearby Hospitals ({other.length})</h2>
          <p style={{ margin: "-.5rem 0 0", fontSize: ".78rem", color: "var(--muted)" }}>
            Listed in map data without verified government/private ownership tags.
          </p>
          <div className="grid-2">
            {other.map((h) => (
              <HospitalCard key={`${h.name}-${h.lat}-${h.lon}`} hospital={h} onViewDetails={setSelected} />
            ))}
          </div>
        </section>
      )}

      {/* Details Modal */}
      {selected && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="hosp-modal-title" onClick={() => setSelected(null)}>
          <div className="card modal-card stack" onClick={(e) => e.stopPropagation()}>
            <div className="between" style={{ alignItems: "flex-start" }}>
              <div>
                <h2 id="hosp-modal-title" style={{ fontSize: "1.2rem", margin: 0 }}>{selected.name}</h2>
                <div className="row" style={{ marginTop: ".3rem" }}>
                  <span className="badge badge-blue">{selected.facility_type === "unknown" ? "Ownership unverified" : selected.facility_type}</span>
                  {selected.emergency_capable && <span className="badge badge-red">Emergency Capable</span>}
                  {selected.distance_km !== undefined && <span className="badge">{Number(selected.distance_km).toFixed(2)} km away</span>}
                </div>
              </div>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => setSelected(null)} aria-label="Close details">
                <X size={16} aria-hidden="true" />
              </button>
            </div>
            <div className="stack" style={{ gap: ".45rem", fontSize: ".88rem" }}>
              <div><strong>Address:</strong> {selected.address || "Not listed in map source"}</div>
              <div><strong>Contact Number:</strong> {selected.phone || "Unavailable — verify locally before visiting"}</div>
              <div><strong>Specialties:</strong> {Array.isArray(selected.specialties) ? selected.specialties.join(", ") || "Not listed" : selected.specialties || "Not listed"}</div>
              <div className="row" style={{ gap: ".35rem" }}>
                <Clock size={14} aria-hidden="true" />
                <strong>Hours:</strong> {selected.opening_hours || "Not verified — call ahead"}
              </div>
              <div style={{ fontSize: ".76rem", color: "var(--muted)" }}>
                Source: {selected.source_name || source} · Checked {selected.verified_at ? new Date(selected.verified_at).toLocaleString() : "now"}
              </div>
            </div>
            <div className="row">
              {selected.phone && (
                <a className="btn btn-primary btn-sm" href={`tel:${selected.phone}`}><Phone size={14} aria-hidden="true" /> Call Now</a>
              )}
              {selected.directions_url && (
                <a className="btn btn-secondary btn-sm" href={selected.directions_url} target="_blank" rel="noopener noreferrer">
                  <Navigation size={14} aria-hidden="true" /> Get Directions
                </a>
              )}
              {selected.website && (
                <a className="btn btn-secondary btn-sm" href={selected.website} target="_blank" rel="noopener noreferrer">
                  <ExternalLink size={14} aria-hidden="true" /> Official Website
                </a>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
