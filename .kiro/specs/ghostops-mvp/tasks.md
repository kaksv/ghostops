# GhostOps MVP — Implementation Tasks

Status markers: [ ] todo · [~] in progress · [x] done

## Phase 0 — Planning
- [x] Inspect workspace & toolchain
- [x] Attempt hackathon requirement verification (Devpost blocked by bot protection — user must verify manually; documented)
- [x] Kiro steering files
- [x] MVP spec: requirements (EARS), design
- [ ] Threat model document (docs/security.md)
- [x] This task list

## Phase 1 — Foundation
- [x] Monorepo scaffolding (pnpm workspace, uv projects)
- [x] docker-compose core stack (postgres, api, ollama, socket-proxy)
- [x] FastAPI skeleton: config, db, models, Alembic initial migration (init_db bootstrap; Alembic deferred)
- [x] Auth: user model, register/login, JWT, RBAC dependencies, org scoping
- [x] Next.js app with design tokens, landing page, login (builds clean)
- [x] CI: GitHub Actions (api, agent, web jobs)
- [x] .env.example, README

## Phase 2 — Monitoring
- [x] Agent: enrollment, heartbeat, psutil metrics, Docker container status via socket proxy
- [x] HTTP health checks from agent (configurable targets)
- [x] API: agent command queue, metric ingestion
- [x] Monitoring engine: thresholds, consecutive failures, dedup, cooldown, auto-resolve
- [x] SSE event stream (polling fallback = TanStack Query 3-5s refetch)
- [x] Incident model + lifecycle

## Phase 3 — Diagnostics
- [x] Evidence collection (logs, metrics, checks, restart history)
- [x] Secret redaction module
- [x] AI adapter: provider interface, Ollama provider, rule-based provider
- [x] Diagnosis schema + validation + malicious-output rejection
- [x] Diagnosis API + UI (incident page evidence, root cause, recommended actions)

## Phase 4 — Recovery
- [x] Recovery action state machine + allowlist
- [x] Approval workflow (RBAC + recovery modes)
- [x] Agent executor: restart/start container, health check, evidence collect (idempotent, timeout)
- [x] Verification engine (independent)
- [x] Circuit breaker, retries, cooldowns
- [x] Audit events for all transitions
- [x] Recovery Center UI

## Phase 5 — Product experience
- [x] Command Center dashboard with real KPIs, Recharts trends, MTTD/MTTR
- [x] Inventory page
- [x] Reports (Markdown/JSON export)
- [x] Audit log page
- [x] Settings (recovery mode, enrollment tokens)
- [x] Polish: animations, states, accessibility (color + icon + text)

## Phase 6 — Chaos Lab
- [x] demo-api, demo-worker demo services (labeled, resource-limited)
- [x] chaos-harness with label/namespace enforcement
- [x] Scenario 1: stopped container full flow (end-to-end pending live docker run)
- [x] Scenario 2: unhealthy API full flow (end-to-end pending live docker run)
- [x] Reset mechanism

## Phase 7 — Validation
- [x] Seven invariant tests passing (engine level)
- [x] Hypothesis property tests (threshold eval, state machine, redaction, backoff)
- [ ] Playwright E2E demo flow
- [x] Security review pass (threat model doc; live hardening pending docker run)
- [x] Docs: README, architecture (spec/design), security model, Kiro report; agent install/deployment/demo guide sections (README quickstart)
- [ ] Live end-to-end run (BLOCKED: Docker daemon not running on this machine)
- [ ] Submission package (BLOCKED: Devpost requirements unverifiable via automation)
