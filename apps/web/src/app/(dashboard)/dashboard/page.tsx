"use client";

import { useQuery } from "@tanstack/react-query";
import { api, type Dashboard } from "@/lib/api";
import { KpiCard, StatusBadge, Spinner } from "@/components/ui";
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";

export default function CommandCenter() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard"],
    queryFn: () => api<Dashboard>("/dashboard"),
  });

  if (isLoading) return <div className="flex justify-center py-20"><Spinner /></div>;
  if (error) return <p className="text-critical">Failed to load: {String(error)}</p>;
  if (!data) return null;

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Command Center</h1>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <KpiCard label="Infrastructure health"
          value={data.services_total ? `${Math.round(100 * data.services_healthy / data.services_total)}%` : "—"}
          hint={`${data.services_healthy}/${data.services_total} services healthy`}
          accent={data.services_healthy === data.services_total ? "#22C55E" : "#F59E0B"} />
        <KpiCard label="Active hosts" value={`${data.hosts_online}/${data.hosts_total}`}
          hint="agents reporting" />
        <KpiCard label="Open incidents" value={data.open_incidents}
          hint={`${data.incidents_total} total`}
          accent={data.open_incidents > 0 ? "#EF4444" : "#22C55E"} />
        <KpiCard label="Pending approvals" value={data.pending_approvals}
          accent={data.pending_approvals > 0 ? "#F59E0B" : undefined} />
        <KpiCard label="Successful recoveries" value={data.successful_recoveries}
          accent="#22C55E" />
        <KpiCard label="Failed recoveries" value={data.failed_recoveries}
          accent={data.failed_recoveries ? "#EF4444" : undefined} />
        <KpiCard label="MTTD" value={data.mttd_minutes != null ? `${data.mttd_minutes} min` : "—"}
          hint="mean time to diagnose" />
        <KpiCard label="MTTR" value={data.mttr_minutes != null ? `${data.mttr_minutes} min` : "—"}
          hint="mean time to restore" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="card p-4">
          <h2 className="text-sm font-medium mb-3 text-muted">CPU / Memory trends</h2>
          <ResponsiveContainer width="100%" height={200}>
            <LineChart data={data.trends}>
              <XAxis dataKey="ts" hide />
              <YAxis domain={[0, 100]} stroke="#8B8D98" fontSize={11} />
              <Tooltip contentStyle={{ background: "#11131A", border: "1px solid #272B38" }} />
              <Line type="monotone" dataKey="cpu" stroke="#8B5CF6" dot={false} strokeWidth={2} />
              <Line type="monotone" dataKey="mem" stroke="#F59E0B" dot={false} strokeWidth={2} />
              <Line type="monotone" dataKey="disk" stroke="#22C55E" dot={false} strokeWidth={1} />
            </LineChart>
          </ResponsiveContainer>
        </div>
        <div className="card p-4">
          <h2 className="text-sm font-medium mb-3 text-muted">Services</h2>
          <div className="space-y-2 max-h-52 overflow-y-auto">
            {data.services.map((s) => (
              <div key={s.id} className="flex items-center justify-between text-sm">
                <div>
                  <span className="font-medium">{s.name}</span>
                  <span className="text-muted text-xs ml-2">{s.kind}</span>
                </div>
                <div className="flex items-center gap-3 text-xs text-muted">
                  {s.latency_ms != null && <span>{s.latency_ms}ms</span>}
                  <StatusBadge state={s.state} />
                </div>
              </div>
            ))}
            {data.services.length === 0 && (
              <p className="text-muted text-sm">No services registered yet — the agent is still reporting.</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
