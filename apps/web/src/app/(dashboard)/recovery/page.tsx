"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { StatusBadge, Spinner } from "@/components/ui";
import { Loader2 } from "lucide-react";
import { useState } from "react";

type Recovery = {
  id: string; incident_id: string; action_type: string; state: string; risk_level: string;
  attempts: number;
  executions: { id: string; attempt: number; exit_status: string | null; output: string;
                dispatched_at: string }[];
  verification: { verified: boolean; checks: { name: string; ok: boolean; observed: unknown }[];
                  detail: string } | null;
};

export default function RecoveryCenter() {
  const qc = useQueryClient();
  const [busy, setBusy] = useState<string | null>(null);
  const { data, isLoading } = useQuery({
    queryKey: ["recoveries"],
    queryFn: () => api<Recovery[]>("/recoveries"),
    refetchInterval: 3000,
  });

  async function retry(id: string) {
    setBusy(id);
    try {
      await api(`/recoveries/${id}/retry`, { method: "POST", body: "{}" });
      qc.invalidateQueries({ queryKey: ["recoveries"] });
    } catch (e) { alert(e) }
    setBusy(null);
  }

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Recovery Center</h1>
      {isLoading && <div className="flex justify-center py-20"><Spinner /></div>}
      <div className="space-y-3">
        {(data ?? []).map((a) => (
          <div key={a.id} className="card p-4 space-y-2">
            <div className="flex items-center justify-between gap-4">
              <div>
                <span className="font-mono text-sm">{a.action_type}</span>
                <span className="text-xs text-muted ml-2">
                  attempts: {a.attempts} · risk: {a.risk_level}
                </span>
              </div>
              <div className="flex items-center gap-2">
                {a.state === "failed" && (
                  <button onClick={() => retry(a.id)} disabled={busy === a.id}
                    className="text-xs px-2.5 py-1 rounded-lg bg-warning/20 text-warning">
                    {busy === a.id ? <Loader2 className="w-3 h-3 animate-spin" /> : "Retry"}
                  </button>
                )}
                <StatusBadge state={a.state} />
              </div>
            </div>
            {a.executions.map((e) => (
              <div key={e.id} className="text-xs text-muted">
                attempt {e.attempt}: {e.exit_status ?? "in flight"}
                {e.output && <span className="ml-2 font-mono">{e.output.slice(0, 120)}</span>}
              </div>
            ))}
            {a.verification && (
              <div className="text-xs">
                <span className={a.verification.verified ? "text-healthy" : "text-critical"}>
                  verification: {a.verification.verified ? "PASSED" : "FAILED"}
                </span>
                <span className="text-muted ml-2">{a.verification.detail}</span>
              </div>
            )}
          </div>
        ))}
        {(data ?? []).length === 0 && <p className="text-muted text-sm">No recovery actions yet.</p>}
      </div>
    </div>
  );
}
