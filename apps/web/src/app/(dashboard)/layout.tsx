"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { api, clearTokens, getToken } from "@/lib/api";
import { GhostLogo } from "@/components/ui";
import {
  LayoutDashboard, Server, Siren, Wrench, FlaskConical, FileText, ScrollText, Settings, LogOut,
} from "lucide-react";

const nav = [
  { href: "/dashboard", label: "Command Center", icon: LayoutDashboard },
  { href: "/inventory", label: "Inventory", icon: Server },
  { href: "/incidents", label: "Incidents", icon: Siren },
  { href: "/recovery", label: "Recovery Center", icon: Wrench },
  { href: "/chaos", label: "Chaos Lab", icon: FlaskConical },
  { href: "/reports", label: "Reports", icon: FileText },
  { href: "/audit", label: "Audit Logs", icon: ScrollText },
  { href: "/settings", label: "Settings", icon: Settings },
];

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const me = useQuery({
    queryKey: ["me"],
    queryFn: () => api<{ user: { email: string }; role: string; org: { name: string; recovery_mode: string } }>("/auth/me"),
  });

  if (typeof window !== "undefined" && !getToken()) {
    router.push("/login");
  }

  return (
    <div className="flex-1 flex">
      <aside className="w-60 border-r border-border-subtle p-4 flex flex-col gap-1 shrink-0 min-h-screen">
        <Link href="/dashboard" className="flex items-center gap-2 font-semibold px-2 py-3">
          <GhostLogo /> GhostOps
        </Link>
        {nav.map((n) => (
          <Link key={n.href} href={n.href}
            className="flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm text-muted hover:text-foreground hover:bg-surface transition">
            <n.icon className="w-4 h-4" /> {n.label}
          </Link>
        ))}
        <div className="mt-auto px-3 py-2 text-xs text-muted">
          {me.data && (
            <div>
              <div className="text-foreground">{me.data.user.email}</div>
              <div>role: {me.data.role} · mode: {me.data.org.recovery_mode}</div>
            </div>
          )}
          <button onClick={() => { clearTokens(); router.push("/"); }}
            className="mt-3 flex items-center gap-1.5 text-critical hover:opacity-80">
            <LogOut className="w-3.5 h-3.5" /> Sign out
          </button>
        </div>
      </aside>
      <main className="flex-1 p-6 overflow-x-hidden">{children}</main>
    </div>
  );
}
