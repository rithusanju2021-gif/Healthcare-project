import { useEffect, useState } from "react";
import { useLanguage } from "../context/LanguageContext";
import { apiRequest } from "../services/api";

export function DiseasesPage() {
  const { lang, t } = useLanguage();
  const [items, setItems] = useState([]);
  const [q, setQ] = useState("");

  useEffect(() => {
    apiRequest(`/api/assessment/diseases?lang=${encodeURIComponent(lang)}`)
      .then((r) => setItems(r.diseases || []))
      .catch(() => setItems([]));
  }, [lang]);

  const filtered = items.filter((d) => `${d.name} ${d.category} ${d.description}`.toLowerCase().includes(q.toLowerCase()));

  return (
    <div className="stack-lg">
      <div className="card stack">
        <h1 style={{ fontSize: "1.45rem", margin: 0 }}>{t("diseases")}</h1>
        <input className="input" style={{ maxWidth: 360 }} placeholder="Search disease…" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <div className="grid-2">
        {filtered.map((d) => (
          <article key={d.slug} className="card stack" style={{ gap: ".4rem" }}>
            <div className="between">
              <strong>{d.name}</strong>
              <span className="badge badge-blue">{d.category}</span>
            </div>
            <p style={{ margin: 0, fontSize: ".88rem", color: "var(--text-soft)" }}>{d.description}</p>
            {d.reference?.url && (
              <a href={d.reference.url} target="_blank" rel="noopener noreferrer" style={{ fontSize: ".78rem" }}>
                Source: {d.reference.name}
              </a>
            )}
          </article>
        ))}
      </div>
    </div>
  );
}
