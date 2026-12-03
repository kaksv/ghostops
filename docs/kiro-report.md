# How Kiro Contributed to GhostOps

## Spec-driven development
- `.kiro/specs/ghostops-mvp/` contains the requirements (EARS-style acceptance
  criteria for auth, monitoring, diagnosis, recovery, chaos, UI), the technical
  design (state machines, data model, trust boundaries, demo architecture) and a
  phase-by-phase task list that was updated as work progressed.
- Every engine invariant in the spec was mapped to a dedicated test
  (`tests/unit/test_recovery_invariants.py` — the seven mandatory invariants).

## Steering
- `.kiro/steering/` files (product, tech stack, architecture, security, testing,
  UI design, AI integration, infrastructure execution) were written before
  implementation and drove concrete decisions: the recovery action allowlist,
  the socket-proxy Docker policy, secret redaction before AI calls, the design
  tokens of the command center.

## Hooks
- `lint-python-on-save.json` runs ruff after Python file saves.
- `no-force-push.json` blocks destructive git usage in sessions.
- `test-before-stop.json` runs the backend test suite before a session stops.

## Debugging and verification
- The agent iteratively executed import checks and the test suite, fixed real
  failures (state machine tables, SQLAlchemy constraints on SQLite, FastAPI
  import wiring, Next.js 16 prerender/config issues) and re-ran tests until
  green — no test output was fabricated.

## Limits
- Devpost pages are bot-protected (HTTP 403); competition requirements could not
  be fetched automatically and must be verified manually before submission.
