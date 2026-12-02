# GhostOps MVP — Requirements

## 1. Authentication & tenancy
- **WHEN** a user submits valid credentials **THEN** the system issues a short-lived JWT and refresh token.
- **WHEN** a user submits invalid credentials **THEN** the system returns 401 without revealing whether the username exists.
- **WHEN** any API request omits or presents an invalid token **THEN** the system rejects it with 401.
- **WHEN** a user accesses a resource belonging to another organization **THEN** the system returns 404 and records nothing from that resource.
- **WHEN** an Administrator, Operator or Viewer requests a recovery approval action **THEN** the system permits Administrators and Operators, and rejects Viewers with 403.

## 2. GhostAgent
- **WHEN** an agent presents a valid unused enrollment token **THEN** the system registers it, issues a unique agent credential, and marks the token consumed.
- **WHEN** an agent presents an enrollment token that is expired, already used, or invalid **THEN** registration is rejected.
- **WHEN** a registered agent sends a heartbeat **THEN** its last-seen timestamp updates.
- **WHEN** an agent's heartbeat is not received within 2× its configured interval **THEN** the host is marked offline and an incident is opened if none is active for that host.
- **WHEN** the network between agent and control plane is interrupted **THEN** the agent retries with exponential backoff and bounded jitter, and buffers up to N (default 500) reports locally, sending them on reconnect in order.
- **WHEN** the agent collects metrics **THEN** CPU, memory, disk, uptime, network counters, container status and restart counts originate from psutil and the Docker API (real data only).

## 3. GhostWatch — detection
- **WHEN** a metric crosses a configured threshold for N consecutive samples (default 3) **THEN** an incident is created.
- **WHEN** a monitored HTTP endpoint fails for N consecutive checks **THEN** an incident is created with type `endpoint_unhealthy`.
- **WHEN** a registered container is observed stopped **THEN** an incident is created with type `container_stopped`.
- **WHEN** an incident is active for the same (service, type) pair **THEN** no duplicate incident is created (deduplication).
- **WHEN** an incident resolves and re-triggers within the cooldown window (default 5 min) **THEN** the original incident is reopened rather than duplicated.
- **WHEN** a failing signal recovers for M consecutive samples **THEN** the incident is marked resolved automatically.
- **WHEN** dashboard clients connect to `/api/v1/events/stream` **THEN** they receive real-time updates via SSE, with polling fallback.

## 4. GhostBrain — diagnosis
- **WHEN** an incident is created (or a diagnosis is requested) **THEN** the system collects evidence (recent logs, metrics, container state, health check results, restart history) before any diagnosis runs.
- **WHEN** evidence collection completes **THEN** the system produces a structured diagnosis containing summary, severity, probable root cause, confidence, evidence list, alternative causes, recommended allowlisted actions and verification requirements, validated against the diagnosis schema.
- **WHEN** an AI provider is configured and reachable **THEN** the diagnosis is AI-assisted, labeled with provider and model, and its raw output is schema-validated.
- **WHEN** the AI provider is unreachable, times out (default 20s), or returns unparseable/injected content **THEN** the system produces a rule-based diagnosis and labels it as such.
- **WHEN** AI output proposes a non-allowlisted action type **THEN** the proposal is rejected and logged as a rejected AI suggestion.
- **WHEN** evidence text is sent to any provider **THEN** secret patterns are redacted first.

## 5. GhostHeal — recovery
- **WHEN** a diagnosis recommends a recovery action **THEN** the action enters state PROPOSED and, under the default policy (Approval Required), transitions to PENDING_APPROVAL.
- **WHEN** an Operator or Administrator approves **THEN** the action becomes AUTHORIZED and is dispatched to the agent with an idempotency key.
- **WHEN** a Viewer approves **THEN** the request is rejected (403).
- **WHEN** the recovery mode is Observe Only **THEN** no action is ever dispatched regardless of approval.
- **WHEN** the recovery mode is Controlled Autopilot **THEN** only low-risk allowlisted actions (restart/start container, health check, evidence collection) may auto-execute.
- **WHEN** an action type is not in the allowlist **THEN** the system rejects it and records the rejection.
- **WHEN** a duplicate dispatch with the same idempotency key arrives **THEN** no second execution occurs.
- **WHEN** an execution exceeds its timeout (30s) or fails **THEN** the system retries at most 2 times with backoff, then marks the action FAILED/ESCALATED.
- **WHEN** 3 consecutive executions fail for a service **THEN** the circuit breaker opens and blocks further executions until manually reset.
- **WHEN** an execution completes **THEN** the Verification Engine independently re-checks the service (container running + healthy endpoint where applicable) before any SUCCEEDED state.
- **WHEN** verification fails **THEN** the action is marked FAILED (or ESCALATED) with the verification evidence recorded; it is never marked SUCCEEDED.
- **WHEN** any recovery state event occurs **THEN** an audit event is recorded with actor, action, before/after state and timestamp.

## 6. Chaos Lab
- **WHEN** a chaos experiment targets a resource not labeled `ghostops.chaos-allowed=true` in the `ghostops-chaos` namespace **THEN** it is rejected.
- **WHEN** the user triggers Scenario 1 (stopped container) **THEN** the demo API container stops and the full detect → diagnose → approve → recover → verify flow must complete with real results.
- **WHEN** the user triggers Scenario 2 (unhealthy API) **THEN** the container keeps running while the HTTP endpoint fails, and the system distinguishes `container_stopped` from `application_unhealthy`.
- **WHEN** the user requests a reset **THEN** all chaos resources are restored to a healthy baseline.

## 7. UI
- **WHEN** an unauthenticated visitor opens `/` **THEN** a landing page with hero "Your infrastructure never has to die alone." is shown.
- **WHEN** an authenticated user opens the Command Center **THEN** real KPIs (hosts, services, incidents, pending approvals, recoveries, CPU/memory trends, MTTD, MTTR) are displayed from live API data.
- **WHEN** a pending approval exists **THEN** an Operator can approve or reject it from the incident page, and execution progress and verification results are visible.
- **WHEN** any page renders **THEN** all values come from the API; no fabricated numbers.

## 8. Reporting & audit
- **WHEN** a user exports an incident report **THEN** Markdown and JSON reports are generated from actual recorded events with detection and recovery timestamps.
- **WHEN** any user views the Audit Log **THEN** immutable-sequence events with actor, action, target and timestamp are listed, filtered by role permissions.
