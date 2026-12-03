# GhostOps V2 — Design

## Asynchronous diagnosis pipeline

```
Agent heartbeat (POST /agents/me/heartbeat)
   └─ orchestrator.process_report()          [sync, <2s budget]
        ├─ persist Host/Service/Metric/HealthCheck
        ├─ incident lifecycle (dedup, cooldown, resolve)
        ├─ RuleBasedProvider().diagnose()    [deterministic, ms]
        └─ enqueue DiagnosisJob               [same DB transaction]
                  │
                  ▼
diagnosis_jobs (PostgreSQL, durable)
   status: pending | running | succeeded | failed | skipped
   lease_expires_at, claimed_by, attempts, error,
   snapshot: evidence JSON, service/ incident refs
                  │
                  ▼
ghostops_worker (separate process/uvicorn-less loop, one instance, concurrency 1)
   1. claim: UPDATE ... WHERE id IN (SELECT id FROM diagnosis_jobs
        WHERE status='pending' OR (status='running' AND lease_expires_at < now())
        ORDER BY created_at LIMIT 1 FOR UPDATE SKIP LOCKED) RETURNING *
      → commit, release all locks.
   2. reload incident: if resolved → mark skipped(incident_resolved), done.
   3. inference (no DB session held): OllamaProvider (qwen2.5:1.5b,
      temperature 0.1, num_ctx 4096, num_predict 512, timeout 120s).
   4. validate strict Pydantic schema (extra=forbid, allowlisted actions,
      targets resolved against real inventory IDs only).
   5. persist AI Diagnosis (engine=ai_ollama, model, inference_ms,
      fallback_reason=None), link recovery actions, publish SSE
      `diagnosis.ai_completed`. On failure: attempts+1, backoff
      (2^attempts × 30s, jitter), or `failed` after max_attempts with
      fallback_reason recorded on the existing rule diagnosis row.
```

No inference ever runs inside a request handler or with an open transaction.

## Model changes (additive)

- `DiagnosisJob`: id uuid, org_id, incident_id, status, attempts, max_attempts,
  lease_expires_at, claimed_by, claimed_at, finished_at, error,
  evidence_snapshot JSON, model, inference_ms, fallback_reason, engine.
- `Diagnosis`: + `provisional` bool, + `fallback_reason`, + `inference_ms`.
- `Incident`: + `resolution_mode` (automated | manual | null), + `resolved_by`
  (recovery action id | "manual").
- `Service`: + `cpu_percent` (per-container), + `telemetry_state`
  (reported | unavailable).
- `Host`: + `cpu_count` for accurate % context.

Migrations: additive `ALTER TABLE`s via a small `scripts/migrate_v2.sql`
(safe, idempotent `IF NOT EXISTS` guards) — Alembic introduced but demo
bootstrap still uses create_all; the SQL script is the authoritative upgrade
for the existing VPS database.

## Ownership-enforced agent command channel

- `poll_commands(agent)`: join execution → action → incident where
  `incident.org_id == agent.org_id` AND
  (action.target_service.host.agent_id == agent.id OR no host binding), and
  only actions in `executing` state.
- `report_result(agent)`: load execution; require `execution.agent_id ==
  agent.id` AND action org match; otherwise 403/404 without side effects.
- Central `recovery_policy.py`: `evaluate(org_mode, action, phase)` used by
  propose/approve/dispatch/report paths; AI params never trusted — target
  always re-resolved from `Service` inventory row.

## Agent changes

- `collect_host`: `psutil.cpu_percent(interval=None)` with a startup priming
  call; per-container `docker stats` one-shot (no stream) for cpu_percent;
  container status classification: running / restarting / stopped / unhealthy /
  unknown; `telemetry_available: bool` flags per source; HTTP ok = 200–299.
- Heartbeat payload carries `docker_available`, `psutil_available` flags.

## Metrics correctness

- MTTD = first diagnosis (rule) created_at − incident.detected_at.
- AI diagnosis duration = diagnosis_job.finished_at − claimed_at (inference_ms).
- MTTR = incident.resolved_at − incident.detected_at.
- resolution_mode set at resolve time: automated iff a recovery action for
  the incident reached `succeeded`, else manual.

## Deployment

- `docker-compose.yml` (local) adds `worker` service (same image as api,
  command `python -m ghostops_api.worker`).
- `docker-compose.vps.yml`: overlay for the VPS — API port 8100, external
  network `deephost_deephost_net`, Ollama `http://deephost-ollama-1:11434`,
  model `qwen2.5:1.5b`, resource limits, `init: true`, healthchecks.
- Upgrade path: `git pull` → `docker compose -f docker-compose.prod.yml -f
  docker-compose.vps.yml up -d --build` → run `scripts/migrate_v2.sql` via
  `psql` inside the postgres container. Rollback: previous image tags; the
  migration is additive-only so the old code ignores new columns.

## Testing

- `test_queue.py`: atomic claim (two workers, one job → one claimant),
  lease expiry reclaim, retry ceiling, skip-on-resolved, enqueue idempotency
  (one pending job per incident).
- `test_agent_channel_security.py`: org/agent ownership filtering on poll and
  result.
- `test_nonblocking_heartbeat.py`: heartbeat handler with a poisoned AI
  provider returns without invoking it.
- `test_metrics.py`: MTTD/MTTR/resolution_mode computation; rule template
  formatting; 2xx-only health classification.
- Existing V1 invariant tests keep passing (regression gate).
