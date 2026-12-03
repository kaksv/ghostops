"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api } from "@/lib/api";

export default function Settings() {
  const qc = useQueryClient();
  const me = useQuery({
    queryKey: ["me"],
    queryFn: () => api<{ org: { recovery_mode: string; name: string }; role: string }>("/auth/me"),
  });
  const [mode, setMode] = useState<string>("");
  const [token, setToken] = useState("");
  const [msg, setMsg] = useState("");

  async function saveMode(next: string) {
    setMode(next);
    try {
      await api("/org/recovery-mode", { method: "PUT", body: JSON.stringify({ recovery_mode: next }) });
      setMsg("Recovery mode updated.");
      qc.invalidateQueries({ queryKey: ["me"] });
    } catch (e) { setMsg(String(e)) }
  }

  async function issueToken() {
    try {
      const r = await api<{ token: string }>("/org/enrollment-tokens", { method: "POST", body: "{}" });
      setToken(r.token);
    } catch (e) { setMsg(String(e)) }
  }

  return (
    <div className="space-y-6 max-w-2xl">
      <h1 className="text-2xl font-semibold">Settings</h1>
      <section className="card p-5 space-y-3">
        <h2 className="font-medium">Recovery mode</h2>
        <div className="flex gap-2">
          {["observe_only", "approval_required", "controlled_autopilot"].map((m) => (
            <button key={m} onClick={() => saveMode(m)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition ${
                (mode || me.data?.org.recovery_mode) === m
                  ? "border-primary text-primary bg-primary/10"
                  : "border-border-subtle text-muted hover:text-foreground"
              }`}>
              {m.replace(/_/g, " ")}
            </button>
          ))}
        </div>
        <p className="text-xs text-muted">
          Observe Only: nothing executes. Approval Required: operators approve each action (default).
          Controlled Autopilot: low-risk allowlisted actions auto-execute.
        </p>
      </section>
      <section className="card p-5 space-y-3">
        <h2 className="font-medium">Agent enrollment</h2>
        <button onClick={issueToken}
          className="px-3 py-1.5 rounded-lg bg-primary/20 text-primary text-xs">
          Generate enrollment token
        </button>
        {token && (
          <pre className="text-xs font-mono bg-background p-3 rounded-lg border border-border-subtle break-all whitespace-pre-wrap">
            {token}
          </pre>
        )}
        <p className="text-xs text-muted">
          Short-lived single-use token for enrolling a new GhostAgent. Rotating credentials: generate
          a new token, enroll the new agent, revoke the old one.
        </p>
      </section>
      {msg && <p className="text-xs text-muted">{msg}</p>}
    </div>
  );
}
