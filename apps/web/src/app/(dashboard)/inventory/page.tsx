"use client";

import { useQuery } from "@tanstack/react-query";
import { api, type Dashboard } from "@/lib/api";
import { StatusBadge, Spinner } from "@/components/ui";

export default function Inventory() {
  const { data, isLoading } = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api<Dashboard>("/dashboard"),
  });
  if (isLoading) return <Spinner />;
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Infrastructure Inventory</h1>
      <section className="card p-4">
        <h2 className="text-sm font-medium text-muted mb-3">Hosts</h2>
        <div className="space-y-2">
          {(data?.hosts ?? []).map((h) => (
            <div key={h.id} className="flex items-center justify-between text-sm">
              <div>
                <span className="font-medium">{h.hostname}</span>
                <span className="text-muted text-xs ml-2">{h.os}</span>
              </div>
              <div className="flex items-center gap-4 text-xs text-muted">
                <span>cpu {h.cpu.toFixed(0)}%</span>
                <span>mem {h.mem.toFixed(0)}%</span>
                <span>disk {h.disk.toFixed(0)}%</span>
                <StatusBadge state={h.status} />
              </div>
            </div>
          ))}
        </div>
      </section>
      <section className="card p-4">
        <h2 className="text-sm font-medium text-muted mb-3">Services</h2>
        <div className="space-y-2">
          {(data?.services ?? []).map((s) => (
            <div key={s.id} className="flex items-center justify-between text-sm">
              <div>
                <span className="font-medium">{s.name}</span>
                <span className="text-muted text-xs ml-2">{s.kind}</span>
              </div>
              <div className="flex items-center gap-3 text-xs text-muted">
                {s.http_ok != null && <span>{s.http_ok ? "http ok" : "http failing"}</span>}
                {s.restarts > 0 && <span>restarts: {s.restarts}</span>}
                <StatusBadge state={s.state} />
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
