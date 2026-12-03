# Deployment Guide

Architecture: **Vercel** (frontend) + **VPS** (API, Postgres, Ollama, agent, Chaos Lab).

```
Browser → https://<vercel-domain>  (Next.js, static + client-side)
Browser → https://api.<your-domain>  (Nginx TLS) → 127.0.0.1:8000 (FastAPI in Docker)
GhostAgent (on the VPS) → http://api:8000 (internal, outbound-from-agent pattern)
Ollama, Postgres: compose-internal only, never published.
```

## 1. Push to GitHub

```bash
git remote add origin git@github.com:kaksv/ghostops.git
git push -u origin main
```

`main` should contain everything except `.env` (git-ignored). CI runs the API/agent/web
jobs on every push; the deploy workflow (`.github/workflows/deploy.yml`) ships to the VPS
once the secrets below are configured.

## 2. VPS (Ubuntu 24.04)

1. Point DNS: `api.<your-domain>` → VPS IP.
2. As root: `bash infrastructure/vps-setup.sh api.<your-domain> https://<vercel-domain>`
   (installs Docker, Nginx, Certbot TLS, UFW: only 22/80/443 open).
3. `git clone https://github.com/kaksv/ghostops.git /opt/ghostops && cd /opt/ghostops`
4. `cp .env.example .env` and set:
   - `POSTGRES_PASSWORD` (strong random)
   - `GHOSTOPS_JWT_SECRET` (64+ random chars — required in production)
   - `GHOSTOPS_DEMO_EMAIL` / `GHOSTOPS_DEMO_PASSWORD` (your admin login)
   - edit `GHOSTOPS_CORS_ORIGINS` in `docker-compose.prod.yml` to your Vercel URL
5. `docker compose -f docker-compose.prod.yml --env-file .env up -d --build`
6. `docker compose -f docker-compose.prod.yml exec ollama ollama pull llama3.2`

Verify: `curl https://api.<your-domain>/api/v1/health` → `{"status":"ok"}`.

Notes:
- Postgres and Ollama are **not published**; only the API's port is on loopback behind Nginx.
- The socket-proxy and chaos-harness stay inside the compose network / loopback. The
  harness must never be published publicly.
- After first login, set `GHOSTOPS_BOOTSTRAP=0` in `.env` and restart the api service
  so no further enrollment tokens are auto-issued.

## 3. GitHub Actions deploy secrets

Repo → Settings → Secrets and variables → Actions:
- `VPS_HOST` — VPS IP or hostname
- `VPS_USER` — deploy user (e.g. `deploy`, member of the `docker` group)
- `VPS_SSH_KEY` — private key of that user

Every push to `main` then runs: `git pull` + `docker compose up -d --build` on the VPS.

## 4. Vercel (frontend)

1. Vercel → Add New Project → import `kaksv/ghostops`.
2. Root Directory: `apps/web`. Framework preset: Next.js (auto-detected).
3. Environment variable: `NEXT_PUBLIC_API_URL = https://api.<your-domain>/api/v1`
   (Production + Preview).
4. Deploy.

The frontend is fully client-side for API calls, so no server-side API URL is needed.

## 5. Local development

Keep using `docker-compose.yml` (demo profile) locally: Postgres on 5432, API on 8000,
`pnpm dev` for the web app, agent in-compose. The demo compose publishes the API on
localhost only.

## 6. Operations

- Logs: `docker compose -f docker-compose.prod.yml logs -f api`
- Backup: `docker compose exec postgres pg_dump -U ghostops ghostops | gzip > backup.sql.gz`
- Agent credentials: rotate via Settings → generate enrollment token (docs/security.md).
- Ollama model change: `GHOSTOPS_OLLAMA_MODEL` in `.env` + `ollama pull <model>`.
