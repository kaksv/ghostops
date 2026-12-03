"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { api, type Incident } from "@/lib/api";
import { StatusBadge, Spinner } from "@/components/ui";

export default function Incidents() {
  const { data, isLoading } = useQuery({
    queryKey: ["incidents"],
    queryFn: () => api<Incident[]>("/incidents"),
  });
  if (isLoading) return <div className="flex justify-center py-20"><Spinner /></div>;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Incidents</h1>
      <div className="space-y-3">
        {(data ?? []).map((inc) => (
          <Link key={inc.id} href={`/incidents/${inc.id}`} className="card p-4 block hover:border-primary transition">
            <div className="flex items-center justify-between gap-4">
              <div>
                <div className="font-medium">{inc.summary || inc.type}</div>
                <div className="text-xs text-muted mt-0.5">
                  {inc.type} · detected {new Date(inc.detected_at).toLocaleString()}
                  {inc.diagnosis && ` · engine: ${inc.diagnosis.engine}`}
                </div>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                {inc.recovery_actions.some((a) => a.state === "pending_approval") && (
                  <span className="text-xs text-warning">approval needed</span>
                )}
                <StatusBadge state={inc.state} />
              </div>
            </div>
          </Link>
        ))}
        {(data ?? []).length === 0 && (
          <p className="text-muted">No incidents recorded. Healthy — or the Chaos Lab awaits.</p>
        )}
      </div>
    </div>
  );
}
