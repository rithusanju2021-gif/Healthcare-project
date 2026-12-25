import { useEffect, useState } from "react";
import { DoctorCard } from "../components/DoctorCard";
import { EmptyState } from "../components/EmptyState";
import { useLanguage } from "../context/LanguageContext";
import { apiRequest } from "../services/api";

export function DoctorsPage() {
  const { t } = useLanguage();
  const [docs, setDocs] = useState([]);
  const [specs, setSpecs] = useState([]);
  const [spec, setSpec] = useState("");
  const [loaded, setLoaded] = useState(false);

  const load = async (slug) => {
    const r = await apiRequest(`/api/doctors${slug ? `?specialty=${encodeURIComponent(slug)}` : ""}`);
    setDocs(r.doctors || []);
    setLoaded(true);
  };

  useEffect(() => {
    apiRequest("/api/specialties").then((r) => setSpecs(r.specialties || [])).catch(() => undefined);
    load("").catch(() => setLoaded(true));
  }, []);

  return (
    <div className="stack-lg">
      <div className="card stack">
        <h1 style={{ fontSize: "1.45rem", margin: 0 }}>{t("doctors")}</h1>
        <p style={{ margin: 0, fontSize: ".88rem", color: "var(--muted)" }}>Only verified doctors with confirmed profiles appear here.</p>
        <select className="select" style={{ maxWidth: 300 }} value={spec} onChange={(e) => { setSpec(e.target.value); load(e.target.value); }}>
          <option value="">All specialties</option>
          {specs.map((s) => <option key={s.slug} value={s.slug}>{s.name}</option>)}
        </select>
      </div>
      {loaded && docs.length === 0 ? (
        <EmptyState title="No verified doctors yet" description="Doctors can register and complete Super Admin verification to appear here." />
      ) : (
        <div className="grid-3">{docs.map((d) => <DoctorCard key={d.id} doctor={d} />)}</div>
      )}
    </div>
  );
}
