"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { Spinner } from "@/components/ui";

type Event = { id: string; ts: string; actor: string; action: string; target: string | null;
               before_state: string | null; after_state: string | null };

export default function Audit() {
  const { data, isLoading } = useQuery({
    queryKey: ["audit"],
    queryFn: () => api<Event[]>("/audit"),
  });
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Audit Logs</h1>
      {isLoading && <Spinner />}
      <div className="card divide-y divide-border-subtle">
        {(data ?? []).map((e) => (
          <div key={e.id} className="flex items-center gap-3 px-4 py-2.5 text-xs">
            <span className="text-muted w-44 font-mono shrink-0">{new Date(e.ts).toLocaleString()}</span>
            <span className="font-mono text-primary shrink-0">{e.action}</span>
            <span className="text-muted truncate">by {e.actor}</span>
            {e.before_state && <span className="text-muted ml-auto">{e.before_state} → {e.after_state}</span>}
          </div>
        ))}
        {(data ?? []).length === 0 && <p className="p-4 text-muted text-sm">No events recorded yet.</p>}
      </div>
    </div>
  );
}
