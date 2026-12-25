import { AlertTriangle } from "lucide-react";
import { useLanguage } from "../context/LanguageContext";

export function EmergencyBanner() {
  const { t } = useLanguage();
  return (
    <div className="alert alert-error row" role="alert" style={{ gap: ".5rem" }}>
      <AlertTriangle size={18} aria-hidden="true" />
      <span><strong>Emergency:</strong> {t("emergency")} (Mental health crisis: <strong>Tele-MANAS 14416</strong>)</span>
    </div>
  );
}
