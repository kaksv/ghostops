# Security Policy

## Absolute prohibitions
- No arbitrary remote shell execution, ever.
- No execution of AI-generated commands. AI output is data: parsed, validated against a fixed allowlist of action types, never executed as shell.
- No Docker socket exposed through the public API or web.
- No hardcoded credentials. All secrets via env; `.env` git-ignored; `.env.example` documents every variable.
- No cross-tenant access. Every query is org-scoped; ownership verified server-side.
- No destructive automatic operations; no unbounded retries (bounded with jitter, circuit breakers).
- Chaos experiments may only target resources labeled `ghostops.chaos-allowed=true` in the demo environment. Never target production.

## Authentication & authorization
- JWT-based user auth (short-lived access tokens, refresh flow). Passwords hashed with bcrypt/argon2.
- Agent enrollment via short-lived single-use enrollment tokens; agents authenticate with a long-lived agent token (hashed at rest) + rotating nonce for replay protection.
- RBAC: Administrator, Operator, Viewer. Recovery modes: Observe Only, Approval Required (default), Controlled Autopilot (low-risk allowlisted actions only).

## Input trust boundaries
- Agent-reported metrics and service logs are untrusted data. Length-limited, schema-validated, and treated as evidence text — never as instructions.
- Logs are redacted (secret patterns: bearer tokens, passwords, AWS keys, private key blocks) before being sent to any external AI provider.
- Health check destinations validated against an allowlist of schemes/hosts; private/link-local ranges and cloud metadata (169.254.169.254) blocked (SSRF).
- Parameterized queries only; output encoding in the frontend (XSS); CSRF-protected auth endpoints.

## Recovery safety
- Allowlisted action types only: `restart_container`, `start_container`, `run_health_check`, `collect_evidence`, (`restart_service` systemd, `validate_nginx` — P1, disabled in MVP).
- Idempotency keys prevent duplicate executions; state machine rejects invalid transitions; execution timeouts; per-action cooldowns; verification is a separate engine from the executor.

## Threat model (summary, full doc in docs/security.md)
Adversaries: compromised monitored host, malicious AI provider, prompt injection via logs, rogue insider, network attacker. Mitigations map to the above. Known limitation: MVP runs HTTP inside the local demo network; production requires TLS termination at Nginx/Vercel.
