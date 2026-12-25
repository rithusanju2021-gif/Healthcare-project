import { MapPin, Navigation, Search } from "lucide-react";

export function LocationSelector({
  showPermissionPrompt,
  locating,
  busy,
  location,
  radius,
  onLocationChange,
  onRadiusChange,
  onAllowLocation,
  onEnterManual,
  onNotNow,
  onSubmitManual,
  onVerifiedDirectory,
}) {
  return (
    <div className="stack" style={{ gap: ".75rem" }}>
      {showPermissionPrompt && (
        <div
          className="card stack"
          role="region"
          aria-label="Location permission request"
          style={{
            background: "var(--primary-soft)",
            borderColor: "#BFDBFE",
            boxShadow: "none",
            gap: ".65rem",
          }}
        >
          <div className="row" style={{ gap: ".55rem", alignItems: "flex-start" }}>
            <div className="icon-box" style={{ background: "#FFFFFF" }}>
              <Navigation size={18} aria-hidden="true" />
            </div>
            <div style={{ flex: 1 }}>
              <strong style={{ fontSize: ".95rem" }}>Find hospitals near you.</strong>
              <p style={{ margin: ".15rem 0 0", fontSize: ".85rem", color: "var(--text-soft)" }}>
                Allow location access to discover nearby healthcare facilities. GPS is requested only after you click Allow Location, and precise coordinates are never stored in cookies.
              </p>
            </div>
          </div>
          <div className="row" style={{ gap: ".45rem" }}>
            <button type="button" className="btn btn-primary btn-sm" disabled={locating || busy} onClick={onAllowLocation}>
              <MapPin size={15} aria-hidden="true" /> {locating ? "Detecting GPS…" : "Allow Location"}
            </button>
            <button type="button" className="btn btn-secondary btn-sm" onClick={onEnterManual}>
              <Search size={15} aria-hidden="true" /> Enter Location Manually
            </button>
            <button type="button" className="btn btn-secondary btn-sm" onClick={onNotNow}>
              Not Now
            </button>
          </div>
        </div>
      )}

      <form onSubmit={onSubmitManual} className="row" style={{ gap: ".5rem" }}>
        <div style={{ position: "relative", flex: 1, minWidth: 210 }}>
          <Search size={16} style={{ position: "absolute", left: 12, top: "50%", transform: "translateY(-50%)", color: "var(--muted)" }} aria-hidden="true" />
          <input
            id="manual-location-input"
            className="input"
            style={{ paddingLeft: 38 }}
            placeholder="City, area, landmark, or 6-digit PIN code"
            value={location}
            onChange={(e) => onLocationChange(e.target.value)}
          />
        </div>
        <select
          className="select"
          style={{ width: "auto" }}
          aria-label="Search radius"
          value={radius}
          onChange={(e) => onRadiusChange(Number(e.target.value))}
        >
          <option value={3000}>3 km</option>
          <option value={8000}>8 km</option>
          <option value={15000}>15 km</option>
          <option value={25000}>25 km</option>
        </select>
        <button type="submit" className="btn btn-primary" disabled={busy || !location.trim()}>
          Search
        </button>
        <button type="button" className="btn btn-secondary" disabled={busy || locating} onClick={onAllowLocation}>
          <MapPin size={16} aria-hidden="true" /> {locating ? "Locating…" : "Use GPS"}
        </button>
        <button type="button" className="btn btn-secondary" disabled={busy} onClick={onVerifiedDirectory}>
          Verified Directory
        </button>
      </form>
    </div>
  );
}
