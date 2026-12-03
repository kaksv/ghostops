"use client";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("ghostops_access");
}

export function setTokens(access: string, refresh: string) {
  window.localStorage.setItem("ghostops_access", access);
  window.localStorage.setItem("ghostops_refresh", refresh);
}

export function clearTokens() {
  window.localStorage.removeItem("ghostops_access");
  window.localStorage.removeItem("ghostops_refresh");
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string>),
  };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const resp = await fetch(`${API}${path}`, { ...init, headers });
  if (resp.status === 401 && typeof window !== "undefined") {
    // try refresh once
    const refresh = window.localStorage.getItem("ghostops_refresh");
    if (refresh) {
      const r = await fetch(`${API}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refresh }),
      });
      if (r.ok) {
        const data = await r.json();
        setTokens(data.access_token, data.refresh_token);
        return api<T>(path, init);
      }
    }
    clearTokens();
    window.location.href = "/login";
    throw new Error("unauthenticated");
  }
  if (!resp.ok) {
    const text = await resp.text();
    throw new Error(`API ${resp.status}: ${text.slice(0, 300)}`);
  }
  return resp.json() as Promise<T>;
}

export type Incident = {
  id: string;
  type: string;
  state: string;
  summary: string;
  severity: string | null;
  detected_at: string;
  resolved_at: string | null;
  resolution_mode: string | null;
  resolved_by: string | null;
  ai_status: {
    status: string;
    model: string | null;
    engine: string | null;
    inference_ms: number | null;
    fallback_reason: string | null;
    attempts: number;
    max_attempts: number;
    error: string | null;
  } | null;
  diagnosis: {
    id: string;
    engine: string;
    model: string;
    provisional: boolean;
    fallback_reason: string | null;
    inference_ms: number | null;
    summary: string;
    severity: string;
    probable_root_cause: string;
    confidence: number;
    evidence: { type: string; observation: string }[];
    alternative_causes: string[];
    recommended_actions: {
      action_type: string;
      target_id: string;
      risk_level: string;
      requires_approval: boolean;
    }[];
    verification_steps: string[];
  } | null;
  evidence: { type: string; observation: string; ts: string }[];
  recovery_actions: {
    id: string;
    action_type: string;
    state: string;
    risk_level: string;
    requires_approval: boolean;
  }[];
};

export type Dashboard = {
  hosts_total: number;
  hosts_online: number;
  services_total: number;
  services_healthy: number;
  open_incidents: number;
  incidents_total: number;
  pending_approvals: number;
  successful_recoveries: number;
  failed_recoveries: number;
  mttd_minutes: number | null;
  mttr_minutes: number | null;
  trends: { ts: string; cpu: number; mem: number; disk: number }[];
  services: { id: string; name: string; kind: string; state: string; http_ok: boolean | null;
             latency_ms: number | null; restarts: number }[];
  hosts: { id: string; hostname: string; status: string; cpu: number; mem: number;
           disk: number; os: string }[];
};
