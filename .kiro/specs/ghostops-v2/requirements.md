# GhostOps V2 — Requirements

## 1. Non-blocking AI diagnosis (P0)
- **WHEN** an agent heartbeat arrives **THEN** the API persists telemetry, evaluates thresholds, creates/updates incidents, produces a rule-based diagnosis and returns within 2 seconds; no AI inference runs on the request path.
- **WHEN** an incident is created or updated with new evidence **THEN** the API enqueues an AI enrichment job in a durable PostgreSQL queue (table `diagnosis_jobs`) in the same transaction as the incident.
- **WHEN** the heartbeat HTTP call completes, the agent must never have waited on AI inference.
- **WHEN** a diagnosis job is processed **THEN** the worker claims it atomically (`FOR UPDATE SKIP LOCKED`), holds no database locks during inference, and renews/uses a bounded lease.
- **WHEN** a job fails **THEN** it is retried at most `max_attempts` (default 3) with backoff, then marked `failed` with a recorded error.
- **WHEN** the worker crashes mid-job **THEN** the expired lease allows another worker to reclaim the job (crash recovery).
- **WHEN** the incident is already resolved when the AI job runs **THEN** the job is marked `skipped` with reason `incident_resolved` and the diagnosis never reopens or mutates the resolved incident.
- **WHEN** AI is unavailable **THEN** monitoring, rule-based diagnosis and incident lifecycle continue unchanged; the job records a `fallback_reason`.
- **WHEN** an AI diagnosis completes **THEN** the stored diagnosis records the actual model, engine, inference duration (ms), confidence and fallback reason.

## 2. GhostBrain quality (P0)
- **WHEN** calling Ollama **THEN** the request uses `qwen2.5:1.5b` with structured JSON output, temperature 0.1, context 4096, output limit 512 tokens, timeout 120s, concurrency 1.
- **WHEN** evidence is assembled for AI **THEN** it is secret-redacted and size-bounded; real service IDs and container identities are preserved verbatim.
- **WHEN** the AI response contains invented targets, unsupported actions or unsafe parameters **THEN** the response is rejected and the rule-based diagnosis stands.
- **WHEN** the AI output is valid **THEN** it replaces the provisional rule-based diagnosis as the incident's current diagnosis.

## 3. Recovery security (P0)
- **WHEN** an agent polls for commands **THEN** it only receives executions whose action belongs to the agent's organization and whose target service is hosted by that agent.
- **WHEN** an agent submits a command result **THEN** the API verifies the execution belongs to that agent before accepting it.
- **WHEN** recovery policy is evaluate (proposal, approval, dispatch, execution) **THEN** the org's mode (observe_only / approval_required / controlled_autopilot) is enforced at each step, and AI-suggested parameters/risk are never trusted: targets are resolved from verified inventory only.
- **WHEN** controlled_autopilot is enabled **THEN** only low-risk allowlisted action types auto-execute; it is disabled by default.

## 4. Monitoring accuracy (P1)
- **WHEN** the agent collects host CPU **THEN** it uses a non-blocking psutil reading (no 1s interval block) so heartbeats stay under 2s.
- **WHEN** container state is reported **THEN** running, restarting, stopped, unhealthy (docker health) and unknown are distinguished; HTTP success is 200–299.
- **WHEN** telemetry is unavailable (docker unreachable) **THEN** the report states it explicitly rather than omitting silently.
- **WHEN** container metrics are available **THEN** per-container CPU% (docker stats, no stream) is reported separately from host CPU.
- **WHEN** a rule-based diagnosis renders a summary **THEN** `{name}`/`{value}` placeholders are formatted with real values.
- **WHEN** an incident resolves **THEN** the resolution mode is recorded as `automated` (succeeded recovery action chain) or `manual` (no successful action), and MTTD / diagnosis-duration / MTTR are computed from actual recorded timestamps.

## 5. Verified recovery and Chaos Lab (P1)
- **WHEN** recovery verification runs **THEN** container state AND consecutive successful health checks (default 2) are required before SUCCEEDED.
- **WHEN** a Chaos experiment runs **THEN** it targets only labeled ghostops-owned demo services, with resource limits, a timeout and automatic cleanup; DeepSeek, Logos and all unrelated VPS workloads are unreachable by the harness allowlist.

## 6. Frontend (P2)
- **WHEN** a diagnosis is provisional (rule-based, AI pending) **THEN** the incident page shows AI processing status, and after completion the actual model, engine, inference duration, confidence and fallback reason.
- **WHEN** an incident is resolved **THEN** the UI distinguishes verified automated recovery from manual restoration.
- **WHEN** telemetry ages (host heartbeat stale) **THEN** the dashboard shows freshness explicitly.

## 7. Deployment (P2)
- **WHEN** deployed **THEN** compose includes api, postgres, diagnosis worker, agent, demo services and optional chaos harness; the VPS overlay keeps existing ports (API 8100), the shared external Ollama (`deephost-ollama-1:11434` on `deephost_deephost_net`), model `qwen2.5:1.5b`, and existing volumes/records.
- **WHEN** upgrading the VPS **THEN** no volumes are deleted, no unrelated containers (DeepSeek, Logos) are touched, secrets are env-provided, and migrations are versioned.
