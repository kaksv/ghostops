# Technology Stack

## Frontend — `apps/web`
- Next.js (App Router), TypeScript strict mode
- Tailwind CSS, shadcn/ui, Lucide icons, Framer Motion (purposeful only)
- Recharts (metrics), React Flow (topology, P1)
- TanStack Query, Zod for runtime validation

## Backend — `apps/api`
- Python 3.12 (managed via uv), FastAPI, Pydantic v2
- SQLAlchemy 2.0 (ORM, typed), Alembic migrations
- PostgreSQL, HTTPX, structlog-style JSON logging
- pytest + Hypothesis

## Agent — `agents/ghost-agent`
- Python 3.12, psutil, httpx, Docker SDK (scoped socket access)
- pytest

## Monorepo
pnpm workspaces for JS, uv workspaces for Python. Commit all lockfiles.

## Infrastructure
Docker, Docker Compose, Nginx (demo), GitHub Actions CI, Vercel-compatible frontend, VPS-compatible backend.

## AI
Provider-agnostic adapter: Ollama (primary, local), OpenAI-compatible, Bedrock (P1), deterministic rule-based fallback (always present).
