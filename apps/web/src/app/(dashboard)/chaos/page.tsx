"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/lib/api";
import { Spinner } from "@/components/ui";
import { FlaskConical, RotateCcw, Loader2 } from "lucide-react";

type Scenario = { name: string; description: string };

const SCENARIO_COPY: Record<string, string> = {
  stop_container: "Scenario 1: stops the demo API container. Watch detection, diagnosis, approval and verified recovery.",
  unhealthy_api: "Scenario 2: container keeps running while the HTTP endpoint fails. Tests running-vs-healthy discrimination.",
  cpu_pressure: "Optional: bounded CPU pressure on the demo worker.",
  reset: "Restore all chaos resources to a healthy baseline.",
};

export default function ChaosLab() {
  const qc = useQueryClient();
  const [busy, setBusy] = useState<string | null>(null);
  const [last, setLast] = useState<string>("");
  const { data, isLoading } = useQuery({
    queryKey: ["chaos"],
    queryFn: () => api<Scenario[]>("/chaos/scenarios"),
  });

  async function trigger(name: string) {
    setBusy(name);
    try {
      const result = await api<Record<string, unknown>>("/chaos/trigger", {
        method: "POST",
        body: JSON.stringify({ scenario: name }),
      });
      setLast(JSON.stringify(result, null, 2));
      qc.invalidateQueries({ queryKey: ["incidents"] });
    } catch (e) { setLast(String(e)) }
    setBusy(null);
  }

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-semibold flex items-center gap-2">
          <FlaskConical className="text-primary" /> Chaos Lab
        </h1>
        <p className="text-sm text-muted mt-1">
          Experiments target only disposable, labeled demo resources. Never production.
        </p>
      </div>
      {isLoading && <Spinner />}
      <div className="grid gap-3">
        {(data ?? []).map((s) => (
          <div key={s.name} className="card p-4 flex items-center justify-between gap-4">
            <div>
              <div className="font-mono text-sm">{s.name}</div>
              <div className="text-xs text-muted mt-1">
                {SCENARIO_COPY[s.name] ?? s.description}
              </div>
            </div>
            <button onClick={() => trigger(s.name)} disabled={busy === s.name}
              className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-primary text-white text-xs font-medium hover:opacity-90 shrink-0">
              {busy === s.name ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> :
                s.name === "reset" ? <RotateCcw className="w-3.5 h-3.5" /> : null}
              {s.name === "reset" ? "Reset demo" : "Trigger"}
            </button>
          </div>
        ))}
      </div>
      {last && (
        <pre className="card p-4 text-xs text-muted overflow-x-auto">{last}</pre>
      )}
    </div>
  );
}
