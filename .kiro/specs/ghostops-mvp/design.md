# GhostOps MVP — Technical Design

## Repository layout

```
apps/web            Next.js 15 App Router frontend
apps/api            FastAPI control plane (uv project)
agents/ghost-agent   Python agent (uv project)
packages/shared      Shared TS types & Zod schemas
infrastructure/      Nginx conf, deploy scripts
chaos-lab/           Demo service definitions + chaos harness
tests/               E2E (Playwright)
docker-compose.yml   Core stack (postgres, api, web, ollama, socket-proxy, agent)
docker-compose.demo.yml  + chaos targets
```

## Control plane internals (apps/api)

```
ghostops_api/
  main.py            FastAPI app, /api/v1 router, OpenAPI
  config.py          Pydantic settings, env-driven
  db.py              SQLAlchemy async engine/session
  models/            ORM models (users, orgs, agents, hosts, services, metrics,
                     health_checks, incidents, evidence, diagnoses,
                     recovery_actions, executions, verification_results,
                     policies, audit_events, chaos_experiments)
  api/v1/            auth, agents, hosts, services, metrics, incidents,
                     diagnoses, recoveries, topology, reports, audit, chaos, events
  engines/
    monitoring.py    metric ingestion, threshold evaluation, consecutive-failure
                     counters, dedup/cooldown logic
    incident.py      incident lifecycle (OPEN, DIAGNOSED, RECOVERING, RESOLVED, CLOSED)
    evidence.py      bounded evidence collection (logs, metrics, checks, restarts)
    diagnosis/       provider interface + ollama + rules; schema validation;
                     secret redaction (redact.py)
    recovery.py      state machine, allowlist, idempotency, cooldowns,
                     circuit breaker, dispatch to agent
    verification.py  independent post-execution verification
    audit.py         append-only audit writer
  security/          JWT, RBAC dependencies, org scoping, agent tokens
```

## Key decisions

- **Auth**: JWT (HS256, 30-min access / 7-day refresh), bcrypt password hashing. Single default org seeded in demo; org_id on every tenant table.
- **Agent transport**: agents poll (outbound HTTPS/HTTP in demo) — actually a hybrid: agent pushes heartbeats/metrics via POST, and polls a command queue (long-poll `/agents/{id}/commands`). No inbound connection to agents. Commands are signed with a per-agent nonce to prevent replay.
- **State machines**:
  - Recovery action: PROPOSED → PENDING_APPROVAL → AUTHORIZED → EXECUTING → VERIFYING → SUCCEEDED | FAILED | ESCALATED; REJECTED terminal from PENDING_APPROVAL. Transitions validated by an explicit table; illegal transition → 409.
  - Incident: OPEN → DIAGNOSED → RECOVERING → RESOLVED | ESCALATED; reopen on re-trigger within cooldown.
- **Idempotency**: recovery_executions unique on (action_id, attempt); dispatch includes idempotency_key = uuid5(action_id, attempt).
- **Docker access**: `tecnativa/docker-socket-proxy` with `CONTAINERS=1`, everything else 0. Agent talks to proxy, not raw socket. In demo Compose only.
- **AI**: Ollama at `http://ollama:11434`, model `llama3.2` (configurable). Prompt asks for strict JSON; response parsed into `DiagnosisResult` Pydantic model with extra="forbid". Failure → `RuleBasedProvider`.
- **SSE**: `/api/v1/events/stream` publishing incident/action state changes from a simple in-process pub-sub fed by the engines; frontend falls back to 5s polling if SSE drops.
- **Detection determinism**: thresholds and consecutive counts stored in `policies` (defaults in config); evaluation is a pure function of (recent samples, config) — unit-testable and property-testable.
- **Timezone**: UTC everywhere; `created_at`/`updated_at` mixin.
- **Migrations**: Alembic; auto-generated revision per model batch.

## Frontend structure (apps/web)

```
app/(marketing)/page.tsx        landing
app/(auth)/login
app/(dashboard)/dashboard       Command Center
   /incidents/[id]              investigation + approvals
   /recovery                    Recovery Center
   /chaos                       Chaos Lab
   /reports, /audit, /settings, /inventory
lib/api.ts                      typed client (Zod-validated)
components/ui                   shadcn primitives
```

## Demo environment (chaos-lab)

- `demo-api`: FastAPI with a /health endpoint and a fault switch (file/flag via admin endpoint) — Scenario 2 (running container, failing app).
- `demo-worker`: background CPU/memory hog with bounded usage, `ghostops.chaos-allowed=true` label — Scenario 3 (optional).
- `chaos-harness`: small CLI (in `chaos-lab/`) that stops containers / flips the fault flag / resets, enforcing the label + namespace checks.
- Nginx in front (Scenario 4 optional, P1).

## Testing plan

- `apps/api/tests/unit`: pure functions (threshold eval, state machine, redaction, dedup) + Hypothesis properties.
- `apps/api/tests/integration`: API flows with a test Postgres (sqlite-free), using factory fixtures; AI provider replaced by a scripted fake (labeled).
- `agents/ghost-agent/tests`: enrollment, backoff, buffering.
- `tests/e2e`: Playwright happy-path (login → incident → approve → verify).
- Invariant tests named `test_invariant_*` per the seven mandatory invariants.
