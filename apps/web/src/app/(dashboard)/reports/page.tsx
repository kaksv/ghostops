"use client";

import { useQuery } from "@tanstack/react-query";
import { api, type Incident } from "@/lib/api";
import { Spinner } from "@/components/ui";
import { Download } from "lucide-react";

const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

export default function Reports() {
  const { data, isLoading } = useQuery({
    queryKey: ["incidents"],
    queryFn: () => api<Incident[]>("/incidents"),
  });
  function download(id: string, format: "md" | "json") {
    const token = localStorage.getItem("ghostops_access");
    fetch(`${API}/reports/${id}.${format}`, { headers: { Authorization: `Bearer ${token}` } })
      .then((r) => r.text())
      .then((text) => {
        const blob = new Blob([text], { type: format === "md" ? "text/markdown" : "application/json" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `ghostops-incident-${id}.${format}`;
        a.click();
        URL.revokeObjectURL(url);
      });
  }
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Reports</h1>
      {isLoading && <Spinner />}
      <div className="space-y-2">
        {(data ?? []).map((inc) => (
          <div key={inc.id} className="card p-4 flex items-center justify-between gap-4">
            <div className="text-sm">
              <div className="font-medium">{inc.summary || inc.type}</div>
              <div className="text-xs text-muted">{inc.state} · {new Date(inc.detected_at).toLocaleString()}</div>
            </div>
            <div className="flex gap-2">
              <button onClick={() => download(inc.id, "md")}
                className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-primary/20 text-primary">
                <Download className="w-3.5 h-3.5" /> Markdown
              </button>
              <button onClick={() => download(inc.id, "json")}
                className="flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-border-subtle text-muted">
                <Download className="w-3.5 h-3.5" /> JSON
              </button>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
