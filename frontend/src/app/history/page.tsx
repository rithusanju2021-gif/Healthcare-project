"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Trash2 } from "lucide-react";
import { apiFetch, getToken } from "@/lib/api";
import { useLanguage } from "@/lib/i18n";

interface Sess { session_id: string; title: string; language: string; message_count: number; updated_at: string | null; emergency_triggered: boolean; }

export default function HistoryPage() {
  const { t, formatDateTime } = useLanguage();
  const [sessions, setSessions] = useState<Sess[]>([]);
  const [loaded, setLoaded] = useState(false);

  const load = () => {
    if (!getToken()) { setLoaded(true); return; }
    apiFetch<{ sessions: Sess[] }>("/api/chat/sessions")
      .then((r) => setSessions(r.sessions || []))
      .finally(() => setLoaded(true));
  };
  useEffect(load, []);

  const remove = async (sid: string) => {
    await apiFetch(`/api/chat/sessions/${encodeURIComponent(sid)}`, { method: "DELETE" });
    load();
  };

  return (
    <div className="max-w-3xl mx-auto space-y-5">
      <div className="card">
        <h1 className="text-xl font-bold text-slate-900">{t("history")}</h1>
        <p className="text-sm text-slate-600">Your private symptom conversations. Only you can view or delete them.</p>
      </div>

      {!getToken() ? (
        <div className="card text-sm text-slate-600">
          Please <Link href="/auth" className="text-sky-700 font-semibold underline">sign in</Link> to see your saved health history.
        </div>
      ) : loaded && sessions.length === 0 ? (
        <div className="card text-center py-8 text-sm text-slate-500">
          No saved chats yet. <Link href="/patient" className="text-sky-700 underline">Start AI Health Chat</Link>.
        </div>
      ) : (
        <div className="space-y-3">
          {sessions.map((s) => (
            <div key={s.session_id} className="card flex items-center justify-between gap-3">
              <div className="min-w-0">
                <div className="font-semibold text-sm text-slate-900 truncate">{s.title}</div>
                <div className="text-xs text-slate-500">
                  {formatDateTime(s.updated_at)} · {s.message_count} messages · {s.language.toUpperCase()}
                  {s.emergency_triggered ? " · Emergency alert" : ""}
                </div>
              </div>
              <button onClick={() => remove(s.session_id)} className="btn-secondary !px-2.5 !py-2 text-red-600" aria-label={`Delete ${s.title}`}>
                <Trash2 className="w-4 h-4" aria-hidden="true" />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
