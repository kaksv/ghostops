# GhostOps

**Infrastructure dies. GhostOps brings it back.**

An AI-powered self-healing infrastructure guardian built for the Kiroween hackathon
(Frankenstein category). GhostOps monitors real infrastructure, detects incidents,
collects evidence, diagnoses root causes with AI (with a deterministic fallback),
executes human-approved recovery, and independently verifies the result.

Monitor → Detect → Diagnose → Authorize → Recover → Verify → Audit

## Quick start (demo environment)

Requirements: Docker, Docker Compose, and Ollama (optional — without it the
diagnoses use the deterministic rule engine and are labeled as such).

```bash
cp .env.example .env
docker compose up --build -d
docker compose exec ollama ollama pull llama3.2   # once, ~2 GB
```

- Frontend: http://localhost:3000 (run `pnpm --filter web dev` from the repo root, or `cd apps/web && pnpm dev`)
- API: http://localhost:8000/api/v1 (OpenAPI docs at `/docs`)
- Demo login: `ghost@ghostops.local` / `ghostops-demo-2026` (bootstrap prints/creates this)

Then open the **Chaos Lab** and trigger **Scenario 1 (stop container)**:
1. The demo API container stops.
2. GhostAgent reports it within seconds → incident opens (GhostWatch).
3. GhostBrain collects evidence and produces a diagnosis (Ollama or rules).
4. A recovery action is proposed (start container) and awaits your approval.
5. Approve in the incident page → the agent executes it through a scoped Docker
   socket proxy → the Verification Engine independently re-checks the container
   and HTTP health → the action is marked SUCCEEDED only with that evidence.
6. The incident auto-resolves once the service is healthy again; the audit trail
   records every step.

**Scenario 2 (unhealthy API)** keeps the container running while `/health` fails —
watch GhostOps distinguish a stopped container from a broken application.

`Reset demo` in the Chaos Lab restores the healthy baseline for a repeatable
demonstration.

## Repository layout

```
apps/web              Next.js command center (App Router, Tailwind, Recharts)
apps/api              FastAPI control plane (SQLAlchemy, Postgres)
agents/ghost-agent    Python agent (psutil, Docker SDK via socket proxy)
chaos-lab/            demo-api, demo-worker, chaos harness (label-enforced)
.kiro/                steering docs, MVP spec (EARS), hooks
docs/                 threat model, architecture
```

## Development

```bash
# API (Python 3.12 via uv)
cd apps/api && uv sync && uv run pytest tests/ -q

# Agent
cd agents/ghost-agent && uv sync && uv run pytest tests/ -q

# Frontend
cd apps/web && pnpm install && pnpm dev
```

## Security model (summary)

- No arbitrary shell execution anywhere. Recovery actions are a fixed allowlist
  (`restart_container`, `start_container`, `run_health_check`, `collect_evidence`).
- AI output is untrusted data: strict schema validation, forbidden extra fields,
  non-allowlisted action proposals rejected. Secrets are redacted from evidence
  before any AI call.
- The Docker socket is never exposed publicly; the agent talks to a scoped
  socket proxy (`/containers` only).
- Recovery requires operator/admin approval by default; verification is a
  separate engine from execution; a recovery can never be marked successful
  without recorded verification evidence.
- Chaos experiments only touch containers labeled `ghostops.chaos-allowed=true`
  inside the `ghostops` compose project.

Full threat model: [docs/security.md](docs/security.md).

## How Kiro contributed

See [docs/kiro-report.md](docs/kiro-report.md).

## License

MIT
