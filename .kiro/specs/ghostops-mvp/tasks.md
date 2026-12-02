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
- [ ] Monorepo scaffolding (pnpm workspace, uv projects)
- [ ] docker-compose core stack (postgres, api, ollama, socket-proxy)
- [ ] FastAPI skeleton: config, db, models, Alembic initial migration
- [ ] Auth: user model, register/login, JWT, RBAC dependencies, org scoping
- [ ] Next.js app with design tokens, shadcn/ui, landing page, login
- [ ] CI: GitHub Actions (lint + tests, both stacks)
- [ ] .env.example, README

## Phase 2 — Monitoring
- [ ] Agent: enrollment, heartbeat, psutil metrics, Docker container status via socket proxy
- [ ] HTTP health checks from agent (configurable targets)
- [ ] API: agent command queue, metric ingestion
- [ ] Monitoring engine: thresholds, consecutive failures, dedup, cooldown, auto-resolve
- [ ] SSE event stream + polling fallback
- [ ] Incident model + lifecycle

## Phase 3 — Diagnostics
- [ ] Evidence collection (logs, metrics, checks, restart history)
- [ ] Secret redaction module
- [ ] AI adapter: provider interface, Ollama provider, rule-based provider
- [ ] Diagnosis schema + validation + malicious-output rejection
- [ ] Diagnosis API + UI (incident page evidence, root cause, recommended actions)

## Phase 4 — Recovery
- [ ] Recovery action state machine + allowlist
- [ ] Approval workflow (RBAC + recovery modes)
- [ ] Agent executor: restart/start container, health check, evidence collect (idempotent, timeout)
- [ ] Verification engine (independent)
- [ ] Circuit breaker, retries, cooldowns
- [ ] Audit events for all transitions
- [ ] Recovery Center UI

## Phase 5 — Product experience
- [ ] Command Center dashboard with real KPIs, Recharts trends, MTTD/MTTR
- [ ] Inventory page
- [ ] Reports (Markdown/JSON export)
- [ ] Audit log page
- [ ] Settings (thresholds, recovery mode)
- [ ] Polish: animations, states, accessibility

## Phase 6 — Chaos Lab
- [ ] demo-api, demo-worker, nginx demo services
- [ ] chaos-harness CLI with label/namespace enforcement
- [ ] Scenario 1: stopped container full flow
- [ ] Scenario 2: unhealthy API full flow
- [ ] Reset mechanism

## Phase 7 — Validation
- [ ] Seven invariant tests passing
- [ ] Hypothesis property tests (threshold eval, state machine, redaction)
- [ ] Playwright E2E demo flow
- [ ] Security review pass
- [ ] Docs: README, architecture, security model, agent install, deployment, demo guide, Kiro report
- [ ] Submission package
