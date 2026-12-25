"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiFetch, getStoredUser } from "@/lib/api";

export default function AdminPortalPage() {
  const [analytics, setAnalytics] = useState<{
    kpis: Record<string, number>;
    language_usage: { code: string; name: string; count: number }[];
    appointment_status_distribution: Record<string, number>;
  } | null>(null);
  const [reqs, setReqs] = useState<{ id: number; entity_type: string; entity_id: number; status: string }[]>([]);
  const [logs, setLogs] = useState<{ id: number; action: string; actor_role: string; created_at: string }[]>([]);
  const user = getStoredUser();

  const load = async () => {
    const an = await apiFetch<typeof analytics>("/api/analytics/overview");
    setAnalytics(an);
    const vr = await apiFetch<{ requests: typeof reqs }>("/api/admin/verifications");
    setReqs(vr.requests || []);
    const lg = await apiFetch<{ logs: typeof logs }>("/api/admin/audit-logs");
    setLogs(lg.logs || []);
  };

  useEffect(() => { if (user?.role === "super_admin") load().catch(() => undefined); }, [user?.role]);

  const review = async (id: number, decision: "approved" | "rejected") => {
    await apiFetch(`/api/admin/verifications/${id}/review`, { method: "POST", body: JSON.stringify({ decision }) });
    load();
  };

  if (!user || user.role !== "super_admin") {
    return <div className="card">Super Admin Dashboard requires a <strong>super_admin</strong> account. Create one securely via <code>backend-api/create_super_admin.py</code> and <Link href="/auth" className="text-sky-700 underline">sign in</Link>.</div>;
  }

  return (
    <div className="space-y-6">
      <h1 className="text-xl font-bold text-slate-900">Super Admin Dashboard (Anonymized Analytics)</h1>

      {analytics && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          {Object.entries(analytics.kpis).map(([k, v]) => (
            <div key={k} className="card">
              <div className="text-xs text-slate-500 uppercase">{k.replace(/_/g, " ")}</div>
              <div className="text-2xl font-bold text-slate-900 mt-1">{v}</div>
            </div>
          ))}
        </div>
      )}

      <div className="grid lg:grid-cols-2 gap-6">
        <section className="card space-y-3">
          <h2 className="font-semibold">Hospital & Doctor Verification Queue</h2>
          {reqs.length === 0 ? <p className="text-sm text-slate-500">No verification requests yet.</p> : reqs.map((r) => (
            <div key={r.id} className="flex items-center justify-between p-3 border border-slate-200 rounded-xl text-sm">
              <span>{r.entity_type} #{r.entity_id} <span className="text-xs bg-slate-100 px-2 py-0.5 rounded-full ml-1">{r.status}</span></span>
              {r.status === "pending" && (
                <div className="flex gap-2">
                  <button onClick={() => review(r.id, "approved")} className="btn-primary !py-1 !px-3 text-xs">Approve</button>
                  <button onClick={() => review(r.id, "rejected")} className="btn-secondary !py-1 !px-3 text-xs">Reject</button>
                </div>
              )}
            </div>
          ))}
        </section>

        <section className="card space-y-3">
          <h2 className="font-semibold">8-Language Usage</h2>
          <div className="space-y-2">
            {(analytics?.language_usage || []).map((l) => (
              <div key={l.code} className="flex items-center gap-3 text-xs">
                <span className="w-20 font-medium">{l.name}</span>
                <div className="flex-1 bg-slate-100 h-2.5 rounded-full overflow-hidden">
                  <div className="bg-sky-600 h-full" style={{ width: `${Math.min(100, l.count * 20)}%` }} />
                </div>
                <span className="w-6 text-right font-semibold">{l.count}</span>
              </div>
            ))}
          </div>
        </section>
      </div>

      <section className="card space-y-2">
        <h2 className="font-semibold">Security Audit Logs</h2>
        <div className="text-xs space-y-1 max-h-64 overflow-y-auto">
          {logs.map((l) => (
            <div key={l.id} className="flex justify-between py-1.5 border-b border-slate-100">
              <span><strong>{l.action}</strong> ({l.actor_role})</span>
              <span className="text-slate-500">{new Date(l.created_at).toLocaleString()}</span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
