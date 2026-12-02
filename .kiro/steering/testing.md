# Testing Requirements

## Stack
Backend/agent: pytest, Hypothesis (property-based), httpx test client, testcontainers or docker-compose Postgres.
Frontend: Vitest, React Testing Library, Playwright for E2E.

## Coverage targets
- Agent enrollment/auth, heartbeat ingestion, metric ingestion.
- Incident detection: thresholds, consecutive failures, dedup, cooldown.
- Diagnostic schema validation; rejection of malformed/malicious AI output.
- Recovery authorization matrix (role × mode × action), allowlist enforcement, state transition validation, idempotency, retry limits, circuit breaker.
- Independent verification: recovery cannot be marked SUCCEEDED without verification evidence.
- Tenant isolation: org A never reads org B.
- Chaos Lab: experiments cannot target non-chaos-labeled resources.

## Mandatory invariants (each must have a dedicated test)
1. Unauthorized actions never execute.
2. Unknown action types are rejected.
3. Invalid state transitions are rejected.
4. Duplicate requests cannot duplicate recovery operations.
5. Recovery cannot succeed without verification evidence.
6. Retry limits cannot be exceeded.
7. Chaos experiments cannot target unauthorized resources.

Run actual tests and report actual results. No mock substitution for incomplete features; mocks only for external boundaries (AI provider) with clearly labeled fakes.
