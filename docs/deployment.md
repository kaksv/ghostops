# Deployment Guide

Architecture: **Vercel** (frontend) + **VPS** (API, Postgres, Ollama, agent, Chaos Lab).

```
Browser → https://<vercel-domain>  (Next.js, static + client-side)
Browser → https://ghostops-api.duckdns.org/api/v1  (Nginx TLS) → 127.0.0.1:8100 (FastAPI)
GhostAgent (on the VPS) → http://api:8000 (internal, outbound-from-agent pattern)
Worker (AI enrichment) → http://deephost-ollama-1:11434 (shared network, qwen2.5:1.5b)
Ollama, Postgres: compose-internal only, never published.
```

## 1. Push to GitHub

```bash
git push origin main
```

## 2. VPS upgrade (existing database, existing ports — never touch DeepSeek/Logos)

On the VPS as the deploy user, with `/opt/ghostops` already cloned:

```bash
cd /opt/ghostops
git pull --ff-only origin main

# 1. Backup (before anything else)
docker compose -f docker-compose.prod.yml exec -T postgres \
  pg_dump -U ghostops ghostops | gzip > ~/ghostops-backup-$(date +%F).sql.gz

# 2. Additive V2 migration (idempotent; old code ignores new columns)
docker compose -f docker-compose.prod.yml exec -T postgres \
  psql -U ghostops ghostops < scripts/migrate_v2.sql

# 3. Rolling restart with the VPS overlay (api on 8100, worker, shared Ollama)
docker compose -f docker-compose.prod.yml -f docker-compose.vps.yml \
  --env-file .env up -d --build

# 4. Health checks
curl -s localhost:8100/api/v1/health
docker compose -f docker-compose.prod.yml logs -f worker
```

The overlay:
- keeps the API on **port 8100** (base file published 8000 on loopback; the override
  re-maps to 8100 — confirm no double-publish, Docker merges `ports` by replacing),
- points AI at `http://deephost-ollama-1:11434` with model `qwen2.5:1.5b`
  (temperature 0.1, num_ctx 4096, num_predict 512, timeout 120s, concurrency 1),
- joins `deephost_deephost_net` **only** to reach Ollama; GhostOps never creates,
  stops or modifies anything on that network (DeepSeek, Logos untouched).

## 3. Vercel (frontend)

Root Directory: `apps/web`; env `NEXT_PUBLIC_API_URL=https://ghostops-api.duckdns.org/api/v1`.

## 4. Rollback

```bash
cd /opt/ghostops
git checkout <previous-tag>
docker compose -f docker-compose.prod.yml -f docker-compose.vps.yml \
  --env-file .env up -d --build
# V2 migration is additive-only; the previous version ignores the new columns.
# Database restore only if data loss occurred:
docker compose exec -T postgres psql -U ghostops ghostops \
  < ~/ghostops-backup-<date>.sql.gz
```

## 5. Operations

- Worker logs: `docker compose logs -f worker` — look for
  `AI diagnosis for incident <id> completed in <ms>`.
- Queue depth: `SELECT status, count(*) FROM diagnosis_jobs GROUP BY status;`
  (psql inside the postgres container).
- Heartbeat latency is now decoupled from AI: agents get sub-2s responses even
  while qwen2.5:1.5b is inferring.
- After first login, set `GHOSTOPS_BOOTSTRAP=0` and restart the api service.

## 6. Local development

`docker-compose.yml` (demo) + `cd apps/web && pnpm dev`. The local stack also
runs a worker service (see compose) so AI enrichment works locally with a
local Ollama.
