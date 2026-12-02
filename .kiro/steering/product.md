# Product Vision

**GhostOps** — an AI-powered self-healing infrastructure guardian for the Kiroween hackathon (Frankenstein category).

**Tagline:** Infrastructure dies. GhostOps brings it back.

**Hero headline:** Your infrastructure never has to die alone.

## Mission

Give developers and startups the capabilities of a dedicated SRE team without the cost: continuous monitoring, evidence-based AI diagnosis, authorized recovery, independent verification and a complete audit trail.

## Core lifecycle

Monitor → Detect → Diagnose → Authorize → Recover → Verify → Audit

## Non-negotiables

- No fabricated metrics, diagnoses or recovery results. Every displayed number originates from real telemetry.
- Never mark a recovery as successful without independent post-recovery verification.
- Human approval is required for recovery by default (Observe Only / Approval Required / Controlled Autopilot modes).
- Never execute arbitrary or AI-generated shell commands. Recovery actions are a fixed, allowlisted set.
- The system must remain functional with no AI provider configured (deterministic rule-based fallback).

## MVP scope (P0)

Authentication, real monitoring agent (CPU/memory), Docker + HTTP monitoring, incident detection with deduplication, evidence-based AI diagnosis with structured output, human-approved Docker restart recovery, independent verification, audit history, polished dark command-center dashboard, two Chaos Lab scenarios, Kiro specs, automated tests, documentation.

## Deferred (P1+)

Interactive topology, Controlled Autopilot, historical incident retrieval for recommendations, systemd recovery, Nginx config validation, advanced reports, additional AI providers. Explicitly out: Kubernetes, billing, SSO, mobile, predictive analytics.
