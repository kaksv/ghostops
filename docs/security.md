# GhostOps Threat Model

## Assets
- Control plane database (incidents, evidence, credentials hashes, audit trail)
- Agent enrollment + agent tokens (ability to report metrics, execute allowlisted actions)
- Recovery execution path (ability to restart containers in the demo environment)
- User session tokens
- Monitored service logs (may contain secrets — redacted before AI calls)

## Trust boundaries
1. Agent → API: agent-reported data is untrusted. Schema-validated, length-bounded, never executed, never rendered as HTML without encoding.
2. AI provider → API: AI output is untrusted data. Parsed into a strict schema (extra fields forbidden); disallowed action types rejected and logged; never executed as commands.
3. Browser → API: standard web trust boundary (JWT auth, RBAC, org scoping, CSRF-safe patterns, Zod validation client-side).
4. API → Docker socket proxy: only /containers/* verbs; no image builds, no exec, no raw socket anywhere public.

## Adversaries & mitigations
| Adversary | Attack | Mitigation |
|---|---|---|
| Compromised monitored host | Forged metrics; replayed commands | Bearer agent token + per-command nonce; commands signed to action ids; idempotency keys |
| Prompt injection via logs | AI told to "execute rm -rf" | AI output never executed; schema allowlist; redaction; quoted evidence blocks |
| Network attacker (demo LAN) | Token capture | Demo runs inside isolated compose network; production requires HTTPS; short-lived tokens |
| Rogue insider (Viewer) | Approve recovery | RBAC: Viewers cannot approve; audit log records actor |
| Cross-tenant user | Read other org's incidents | org_id scoping on every query; 404 on foreign ids |
| Chaos Lab misuse | Stop arbitrary container | Label + compose-project namespace checks in harness and API |
| DoS via engine loops | Unbounded retries/verifications | Bounded retries, timeouts, circuit breakers, cooldowns |

## Known limitations (MVP)
- Demo traffic inside compose network is HTTP; TLS is a production deployment concern (Nginx/Vercel terminate).
- Single-organization demo by default; the tenancy model exists but invites/admin UI is minimal.
- Agent credential rotation is manual (documented procedure) — automated rotation is post-MVP.
- The Docker socket proxy still grants container lifecycle control inside the demo host; in production the agent would run on a dedicated box with the proxy firewalled to the agent only.

## Credential rotation procedure (documented)
1. Admin generates a new enrollment token via Settings.
2. Operator re-runs agent with `GHOSTOPS_ENROLLMENT_TOKEN=<new>`; new agent credential issued.
3. Old agent revoked (token invalidated) after the new agent's first successful heartbeat.
