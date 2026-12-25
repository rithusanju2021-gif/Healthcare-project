import { Globe } from "lucide-react";
import { useLanguage } from "../context/LanguageContext";

export function LanguageSelector({ compact = false }) {
  const { lang, setLang, languages } = useLanguage();
  return (
    <div
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: 6,
        border: "1px solid var(--border-strong)",
        borderRadius: 10,
        padding: "0 10px",
        minHeight: compact ? 36 : 42,
        background: "#FFFFFF",
        boxShadow: "0 1px 2px rgba(15, 23, 42, 0.04)",
      }}
    >
      <Globe size={15} color="#1D4ED8" aria-hidden="true" />
      <select
        aria-label="Select language"
        value={lang}
        onChange={(e) => setLang(e.target.value)}
        style={{
          border: 0,
          background: "transparent",
          font: "inherit",
          fontSize: "0.82rem",
          fontWeight: 600,
          color: "var(--text)",
          outline: "none",
          cursor: "pointer",
          maxWidth: compact ? 112 : 160,
        }}
      >
        {languages.map((l) => (
          <option key={l.code} value={l.code}>
            {compact ? l.native : `${l.native} (${l.name})`}
          </option>
        ))}
      </select>
    </div>
  );
}
