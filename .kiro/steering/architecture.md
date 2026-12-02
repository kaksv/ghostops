# Architecture

```
Next.js Command Center (apps/web)
        |
FastAPI Control Plane (apps/api)  /api/v1
        |
+-------------------+--------------------+
|          |         |          |
Monitoring Incident  Diagnosis  Policy/Recovery
Engine     Engine    Engine     Orchestrator
|          |         |          |
+---- AI Adapter (Ollama/OpenAI/rules) --+
        |
Authenticated Agent API (outbound from agents)
        |
GhostAgent (agents/ghost-agent)
        |
Docker services / HTTP endpoints (demo: chaos-lab compose stack)
```

## Principles

- Agents initiate authenticated outbound connections to the control plane. Monitored hosts need no inbound exposure.
- The control plane never stores raw secrets in code or logs; credentials are env/vault-provided.
- Privileged Docker access lives only inside the agent's isolated environment (docker-compose scoped socket or SSH tunnel), never exposed via the public API.
- Engines (monitoring, incident, diagnosis, policy, recovery, verification) are independent modules behind typed interfaces.
- All state transitions are explicit enums with validated transitions.

## Data model (core entities)

users, organizations, memberships, agents, hosts, services, dependencies, metrics, health_checks, incidents, evidence, diagnoses, recovery_actions, recovery_executions, verification_results, policies, audit_events, chaos_experiments.

UUIDs for PKs, UTC timestamps, explicit state enums, tenant (org) isolation on every query, indexes on hot paths (metrics time, incident org+state).

## API conventions

Versioned REST under `/api/v1`. OpenAPI auto-docs. Cursor or offset pagination, consistent error envelope `{error: {code, message, details}}`, Zod/Pydantic validation on both ends, 401/403 for auth, 404 never leaking tenant existence.
