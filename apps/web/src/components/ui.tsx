"use client";

import { motion } from "framer-motion";
import { CheckCircle2, AlertTriangle, XCircle, HelpCircle, Loader2 } from "lucide-react";
import type { ReactNode } from "react";

export function StatusBadge({ state }: { state: string }) {
  const healthy = ["healthy", "succeeded", "resolved", "online", "ok", "completed"];
  const warning = ["degraded", "recovering", "verifying", "executing"];
  const critical = ["critical", "failed", "escalated", "offline", "open", "rejected"];
  const map: Record<string, ReactNode> = {
    healthy: <CheckCircle2 className="w-3.5 h-3.5 text-healthy" />,
    warning: <AlertTriangle className="w-3.5 h-3.5 text-warning" />,
    critical: <XCircle className="w-3.5 h-3.5 text-critical" />,
  };
  let kind = "warning";
  if (healthy.includes(state)) kind = "healthy";
  else if (critical.includes(state)) kind = "critical";
  else if (state.includes("approval") || state.includes("proposed")) kind = "warning";
  return (
    <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium
      bg-surface border border-border-subtle">
      {map[kind]}
      <span className={
        kind === "healthy" ? "text-healthy" : kind === "critical" ? "text-critical" : "text-warning"
      }>{state.replace(/_/g, " ")}</span>
    </span>
  );
}

export function KpiCard({ label, value, hint, accent }: {
  label: string; value: string | number | null; hint?: string; accent?: string;
}) {
  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
      className="card p-4 glow">
      <div className="text-xs uppercase tracking-wide text-muted">{label}</div>
      <div className="text-2xl font-semibold mt-1" style={accent ? { color: accent } : undefined}>
        {value ?? <HelpCircle className="w-5 h-5 text-muted" />}
      </div>
      {hint && <div className="text-xs text-muted mt-1">{hint}</div>}
    </motion.div>
  );
}

export function Spinner() {
  return <Loader2 className="w-5 h-5 animate-spin text-primary" />;
}

export function GhostLogo({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden>
      <path d="M16 3C10 3 6 7.6 6 13v13.5c0 1.4 1.7 2 2.6 1L11 24l2.7 3.4a1.5 1.5 0 0 0 2.3 0L19 24l2.4 3.5c.9 1 2.6.4 2.6-1V13C24 7.6 22 3 16 3Z" fill="#8B5CF6" />
      <circle cx="13" cy="12" r="1.8" fill="#08090D" />
      <circle cx="19" cy="12" r="1.8" fill="#08090D" />
    </svg>
  );
}
