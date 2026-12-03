"use client";

import Link from "next/link";
import { motion } from "framer-motion";
import { GhostLogo } from "@/components/ui";
import { ArrowRight, Eye, Brain, HeartPulse, ShieldCheck, FlaskConical, FileText } from "lucide-react";

const features = [
  { icon: Eye, title: "GhostWatch", text: "Continuous monitoring of hosts, containers and HTTP endpoints with real incidents, not synthetic ones." },
  { icon: Brain, title: "GhostBrain", text: "Evidence-based AI diagnosis with a deterministic rule engine fallback. Root causes, never guesses." },
  { icon: HeartPulse, title: "GhostHeal", text: "Allowlisted, human-approved recovery with independent verification. Never trusts exit codes alone." },
  { icon: ShieldCheck, title: "GhostShield", text: "Role-based access, audit trails and approval workflows. No arbitrary shell execution, ever." },
  { icon: FlaskConical, title: "Chaos Lab", text: "Break disposable demo infrastructure on purpose and watch GhostOps bring it back." },
  { icon: FileText, title: "GhostReport", text: "Incident reports with detection and recovery times computed from real recorded events." },
];

export default function Landing() {
  return (
    <main className="flex-1">
      <nav className="flex items-center justify-between px-8 py-5 border-b border-border-subtle">
        <div className="flex items-center gap-2 font-semibold"><GhostLogo /> GhostOps</div>
        <Link href="/login" className="px-4 py-2 rounded-lg bg-primary text-white text-sm font-medium hover:opacity-90 transition">
          Enter Command Center
        </Link>
      </nav>
      <section className="max-w-5xl mx-auto text-center pt-24 pb-16 px-6">
        <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }}
          className="text-primary text-sm font-mono tracking-widest uppercase mb-4">
          Infrastructure dies. GhostOps brings it back.
        </motion.p>
        <motion.h1 initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }}
          className="text-5xl md:text-6xl font-bold leading-tight">
          Your infrastructure never has to die alone.
        </motion.h1>
        <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.3 }}
          className="mt-6 text-lg text-muted max-w-2xl mx-auto">
          An intelligent SRE that monitors real services, diagnoses failures from evidence,
          proposes recovery, executes what you approve and independently verifies the result.
        </motion.p>
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.5 }} className="mt-10 flex gap-4 justify-center">
          <Link href="/login" className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-primary text-white font-medium hover:opacity-90 transition">
            Open the Command Center <ArrowRight className="w-4 h-4" />
          </Link>
        </motion.div>
      </section>
      <section className="max-w-5xl mx-auto grid grid-cols-1 md:grid-cols-3 gap-4 px-6 pb-24">
        {features.map((f, i) => (
          <motion.div key={f.title} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.15 * i }} className="card p-5">
            <f.icon className="w-6 h-6 text-primary mb-3" />
            <h3 className="font-semibold mb-1">{f.title}</h3>
            <p className="text-sm text-muted leading-relaxed">{f.text}</p>
          </motion.div>
        ))}
      </section>
    </main>
  );
}
