"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Incident } from "@/lib/api";
import { StatusBadge, Spinner } from "@/components/ui";
import { CheckCircle2, XCircle, Loader2 } from "lucide-react";

export function IncidentDetail() {
  const { id } = useParams<{ id: string }>();
  const qc = useQueryClient();
  const [approving, setApproving] = useState<string | null>(null);
  const { data, isLoading } = useQuery({
    queryKey: ["incident", id],
    queryFn: () => api<Incident>(`/incidents/${id}`),
    refetchInterval: 3000,
  });

  async function approve(actionId: string) {
    setApproving(actionId);
    try {
      await api(`/recoveries/${actionId}/approve`, { method: "POST", body: "{}" });
      qc.invalidateQueries({ queryKey: ["incident", id] });
    } catch (e) { alert(e) }
    setApproving(null);
  }
  async function reject(actionId: string) {
    setApproving(actionId);
    try {
      await api(`/recoveries/${actionId}/reject`, { method: "POST", body: "{}" });
      qc.invalidateQueries({ queryKey: ["incident", id] });
    } catch (e) { alert(e) }
    setApproving(null);
  }

  if (isLoading) return <div className="flex justify-center py-20"><Spinner /></div>;
  if (!data) return <p className="text-critical">Not found</p>;

  return (
    <div className="space-y-6 max-w-3xl">
      <div className="flex items-center gap-3">
        <h1 className="text-2xl font-semibold flex-1 truncate">{data.summary || data.type}</h1>
        <StatusBadge state={data.state} />
      </div>
      <div className="text-sm text-muted">
        {data.type} · detected {new Date(data.detected_at).toLocaleString()}
        {data.resolved_at && ` · resolved ${new Date(data.resolved_at).toLocaleString()}`}
      </div>

      {data.diagnosis && (
        <section className="card p-5 space-y-3">
          <div className="flex items-center gap-2 flex-wrap">
            <h2 className="font-semibold">
              {data.diagnosis.engine.startsWith("ai") ? "AI Diagnosis" : "Rule-based Diagnosis"}
            </h2>
            <span className={`text-xs px-2 py-0.5 rounded-full ${data.diagnosis.engine.startsWith("ai") ? "bg-primary/20 text-primary" : "bg-border-subtle text-muted"}`}>
              {data.diagnosis.engine}
              {data.diagnosis.model ? ` · ${data.diagnosis.model}` : ""}
            </span>
            {data.diagnosis.provisional && (
              <span className="text-xs px-2 py-0.5 rounded-full bg-warning/20 text-warning">
                provisional — AI pending
              </span>
            )}
            <span className="text-xs text-muted">
              confidence: {(data.diagnosis.confidence * 100).toFixed(0)}% (heuristic)
            </span>
            {data.diagnosis.inference_ms != null && (
              <span className="text-xs text-muted">
                inference: {data.diagnosis.inference_ms}ms
              </span>
            )}
            {data.diagnosis.fallback_reason && (
              <span className="text-xs px-2 py-0.5 rounded-full bg-critical/20 text-critical">
                fallback: {data.diagnosis.fallback_reason}
              </span>
            )}
          </div>
          {data.ai_status && data.ai_status.status !== "succeeded" && (
            <div className="text-xs text-muted flex items-center gap-2">
              <Loader2 className="w-3.5 h-3.5 animate-spin text-primary" />
              AI enrichment: {data.ai_status.status}
              {data.ai_status.attempts > 0 && ` (attempt ${data.ai_status.attempts}/${data.ai_status.max_attempts})`}
              {data.ai_status.fallback_reason && ` — ${data.ai_status.fallback_reason}`}
            </div>
          )}
          {data.resolution_mode && (
            <div className="text-xs">
              <span className="text-muted">resolution: </span>
              <span className={data.resolution_mode === "automated" ? "text-healthy" : "text-warning"}>
                {data.resolution_mode === "automated"
                  ? "verified automated recovery"
                  : "manual restoration"}
              </span>
            </div>
          )}
          <div>
            <div className="text-sm font-medium text-muted mb-1">Probable root cause</div>
            <p className="text-sm">{data.diagnosis.probable_root_cause}</p>
          </div>
          {data.diagnosis.evidence.length > 0 && (
            <div>
              <div className="text-sm font-medium text-muted mb-1">Evidence</div>
              <ul className="space-y-1">
                {data.diagnosis.evidence.map((e, i) => (
                  <li key={i} className="text-xs text-muted">
                    <span className="font-mono text-primary">[{e.type}]</span> {e.observation}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {data.diagnosis.verification_steps.length > 0 && (
            <div>
              <div className="text-sm font-medium text-muted mb-1">Verification steps</div>
              <ul className="list-disc ml-4 text-xs text-muted space-y-0.5">
                {data.diagnosis.verification_steps.map((s, i) => <li key={i}>{s}</li>)}
              </ul>
            </div>
          )}
        </section>
      )}

      {data.recovery_actions.length > 0 && (
        <section className="card p-5 space-y-4">
          <h2 className="font-semibold">Recovery actions</h2>
          {data.recovery_actions.map((a) => (
            <div key={a.id} className="border border-border-subtle rounded-lg p-3">
              <div className="flex items-center justify-between gap-4">
                <div>
                  <span className="font-mono text-sm">{a.action_type}</span>
                  <span className="text-xs text-muted ml-2">risk: {a.risk_level}</span>
                </div>
                <StatusBadge state={a.state} />
              </div>
              {a.state === "pending_approval" && (
                <div className="flex gap-2 mt-3">
                  <button onClick={() => approve(a.id)} disabled={approving === a.id}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-healthy/20 text-healthy text-xs hover:bg-healthy/30 transition">
                    {approving === a.id ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <CheckCircle2 className="w-3.5 h-3.5" />}
                    Approve & Execute
                  </button>
                  <button onClick={() => reject(a.id)} disabled={approving === a.id}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-critical/20 text-critical text-xs hover:bg-critical/30 transition">
                    <XCircle className="w-3.5 h-3.5" /> Reject
                  </button>
                </div>
              )}
            </div>
          ))}
        </section>
      )}

      <section className="card p-5 space-y-2">
        <h2 className="font-semibold mb-2">Evidence ({data.evidence.length})</h2>
        {data.evidence.map((e, i) => (
          <div key={i} className="text-xs">
            <span className="font-mono text-primary">[{e.type}]</span>
            <span className="text-muted ml-2">{e.observation.slice(0, 300)}</span>
          </div>
        ))}
      </section>
    </div>
  );
}
