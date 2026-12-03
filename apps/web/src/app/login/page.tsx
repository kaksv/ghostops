"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { GhostLogo, Spinner } from "@/components/ui";
import { api, setTokens } from "@/lib/api";

export default function Login() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const tokens = await api<{ access_token: string; refresh_token: string }>(
        "/auth/login",
        { method: "POST", body: JSON.stringify({ email, password }) },
      );
      setTokens(tokens.access_token, tokens.refresh_token);
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="flex-1 flex items-center justify-center px-6">
      <form onSubmit={submit} className="card p-8 w-full max-w-sm glow">
        <div className="flex items-center gap-2 justify-center mb-6">
          <GhostLogo size={36} />
          <span className="text-xl font-semibold">GhostOps</span>
        </div>
        <label className="block text-sm text-muted mb-1">Email</label>
        <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)}
          className="w-full mb-4 px-3 py-2 rounded-lg bg-background border border-border-subtle focus:border-primary outline-none" />
        <label className="block text-sm text-muted mb-1">Password</label>
        <input type="password" required value={password} onChange={(e) => setPassword(e.target.value)}
          className="w-full mb-4 px-3 py-2 rounded-lg bg-background border border-border-subtle focus:border-primary outline-none" />
        {error && <p className="text-critical text-sm mb-3">{error}</p>}
        <button disabled={busy}
          className="w-full py-2.5 rounded-lg bg-primary text-white font-medium hover:opacity-90 transition flex items-center justify-center gap-2">
          {busy ? <Spinner /> : "Sign in"}
        </button>
        <p className="text-xs text-muted mt-4 text-center">
          Demo credentials are printed by the bootstrap (default: ghost@ghostops.local)
        </p>
      </form>
    </main>
  );
}
