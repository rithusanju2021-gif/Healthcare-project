import { useState } from "react";
import { MapPin } from "lucide-react";
import { EmptyState } from "../components/EmptyState";
import { HospitalCard } from "../components/HospitalCard";
import { useLanguage } from "../context/LanguageContext";
import { useGeolocation } from "../hooks/useGeolocation";
import { apiRequest } from "../services/api";

export function HospitalsPage() {
  const { t } = useLanguage();
  const { locating, getPosition } = useGeolocation();
  const [location, setLocation] = useState("");
  const [ftype, setFtype] = useState("all");
  const [gov, setGov] = useState([]);
  const [pvt, setPvt] = useState([]);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [searched, setSearched] = useState(false);

  const runSearch = async (url) => {
    setBusy(true);
    setErr("");
    setSearched(true);
    try {
      const r = await apiRequest(url);
      setGov(r.government_hospitals || []);
      setPvt(r.private_hospitals || []);
    } catch (ex) {
      setErr(ex.message);
      setGov([]);
      setPvt([]);
    } finally {
      setBusy(false);
    }
  };

  const handleGps = async () => {
    try {
      const pos = await getPosition();
      await runSearch(`/api/hospitals/nearby?lat=${pos.lat}&lon=${pos.lon}&type=${ftype}`);
    } catch (ex) {
      setErr(ex.message);
    }
  };

  return (
    <div className="stack-lg">
      <div className="card stack">
        <h1 style={{ fontSize: "1.45rem", margin: 0 }}>{t("hospitals")}</h1>
        <div className="row">
          <input className="input" style={{ flex: 1, minWidth: 200 }} placeholder="City, area, or 6-digit PIN code" value={location} onChange={(e) => setLocation(e.target.value)} />
          <select className="select" style={{ width: "auto" }} value={ftype} onChange={(e) => setFtype(e.target.value)}>
            <option value="all">All Types</option>
            <option value="government">Government</option>
            <option value="private">Private</option>
          </select>
          <button className="btn btn-primary" disabled={!location.trim() || busy} onClick={() => runSearch(`/api/hospitals/search?location=${encodeURIComponent(location)}&type=${ftype}`)}>Search</button>
          <button className="btn btn-secondary" disabled={busy || locating} onClick={handleGps}><MapPin size={16} aria-hidden="true" /> Use GPS</button>
          <button className="btn btn-secondary" disabled={busy} onClick={() => runSearch(`/api/hospitals/verified?city=${encodeURIComponent(location)}&facility_type=${ftype}`)}>Verified Portal</button>
        </div>
        {err && <div className="alert alert-error">{err}</div>}
      </div>

      {searched && !busy && !err && gov.length === 0 && pvt.length === 0 && (
        <EmptyState title="No hospitals found" description="Try a wider city name or 6-digit PIN code." />
      )}

      {(gov.length > 0 || pvt.length > 0) && (
        <div className="grid-2" style={{ alignItems: "start" }}>
          <section className="stack">
            <h2 style={{ fontSize: "1.1rem", color: "var(--success)", margin: 0 }}>Government Hospitals ({gov.length})</h2>
            {gov.map((h) => <HospitalCard key={h.name + (h.address || "")} hospital={h} />)}
          </section>
          <section className="stack">
            <h2 style={{ fontSize: "1.1rem", color: "var(--primary)", margin: 0 }}>Private Hospitals ({pvt.length})</h2>
            {pvt.map((h) => <HospitalCard key={h.name + (h.address || "")} hospital={h} />)}
          </section>
        </div>
      )}
    </div>
  );
}
