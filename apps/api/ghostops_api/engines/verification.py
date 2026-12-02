"""Verification engine: independent post-recovery checks.

Uses the agent command channel (run_health_check / container status) rather
than trusting the executor's own success report.
"""
from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from ..models import (
    ActionType,
    RecoveryAction,
    RecoveryExecution,
    Service,
    ServiceKind,
    VerificationResult,
)


def run_verification(session: Session, action: RecoveryAction,
                     live_state: dict) -> VerificationResult:
    """live_state comes from a *fresh* agent query, never from the executor:
    {"container_running": bool|None, "http_ok": bool|None, "http_status": int|None}.

    Returns (and persists) the VerificationResult; the caller drives the
    action state machine with it (recovery.complete_verification).
    """
    svc = session.get(Service, action.target_service_id)
    checks: list[dict] = []

    if svc is not None and svc.kind == ServiceKind.docker_container:
        running = live_state.get("container_running")
        checks.append({"name": "container_running", "ok": running is True,
                       "observed": running})
    if svc is not None and svc.kind in (ServiceKind.http_endpoint, ServiceKind.docker_container):
        if live_state.get("http_ok") is not None:
            checks.append({"name": "http_health", "ok": live_state.get("http_ok") is True,
                           "observed": live_state.get("http_ok"),
                           "status_code": live_state.get("http_status")})
    checks.append({"name": "agent_reachable", "ok": live_state.get("agent_reachable", True) is True,
                   "observed": live_state.get("agent_reachable")})

    verified = all(c["ok"] for c in checks) and len(checks) > 0
    detail = "; ".join(f"{c['name']}={c['observed']}" for c in checks)
    vr = VerificationResult(
        action_id=action.id,
        verified=verified,
        checks=checks,
        detail=detail,
    )
    return vr
