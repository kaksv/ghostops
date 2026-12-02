# Infrastructure Execution Policy

- All recovery execution happens on the agent, over its authenticated channel, triggered by the control plane's Recovery Orchestrator.
- Allowlisted actions only (see security.md). Action parameters are validated (container name must match a registered service pattern; no wildcards, no shell metacharacters).
- Docker access: the demo agent runs inside the Compose network with access to a scoped Docker socket proxy (`tecnativa/docker-socket-proxy`, only `/containers/*` endpoints, no `/images`, no privileged builds). Never mount the raw host socket into anything internet-reachable.
- Idempotency: every execution carries a unique idempotency key; agents reject replayed commands.
- Timeouts: 30s per action; bounded retries (max 2) with exponential backoff and jitter; cooldown per service+action; circuit breaker opens after 3 consecutive failed executions and requires manual reset.
- Verification: a separate Verification Engine re-runs health checks and metric collection through a *different* code path than the executor; SUCCEEDED requires explicit verification evidence (healthy health check + container running), recorded in `verification_results`.
- Systemd and Nginx actions are P1 and disabled in the MVP build.
- Chaos Lab: disposable labeled containers with resource limits, reset script, automatic cleanup; can never target resources outside the `ghostops-chaos` Docker project namespace.
