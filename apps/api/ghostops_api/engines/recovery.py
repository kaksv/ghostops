"""GhostHeal: recovery state machine, allowlist enforcement, circuit breaker,
idempotency, retries and verification dispatch.

No arbitrary commands are executed here or anywhere. Only ActionType members
in ALLOWED_ACTION_TYPES_MVP may transition through the AUTHORIZED state.
"""
from __future__ import annotations

import logging
import re
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import (
    ALLOWED_ACTION_TYPES_MVP,
    ActionType,
    AuditEvent,
    Incident,
    IncidentState,
    RecoveryAction,
    RecoveryExecution,
    RecoveryMode,
    RecoveryState,
    Service,
    VerificationResult,
)
from ..state_machines import RECOVERY_TRANSITIONS, InvalidTransition

log = logging.getLogger("ghostops.recovery")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _idem_key(action_id: uuid.UUID, attempt: int) -> str:
    return str(uuid.uuid5(action_id, str(attempt)))


class AllowlistViolation(Exception):
    pass


class CircuitOpen(Exception):
    pass


def _assert_transition(action: RecoveryAction, target: RecoveryState) -> None:
    allowed = RECOVERY_TRANSITIONS.get(action.state, set())
    if target not in allowed:
        raise InvalidTransition(action.state, target)


def _record_audit(session: Session, org_id: uuid.UUID, actor: str, verb: str,
                  target: str, before: str | None, after: str | None,
                  detail: dict | None = None) -> None:
    evt = AuditEvent(
        org_id=org_id,
        actor=actor,
        action=verb,
        target=target,
        before_state=before,
        after_state=after,
        detail=detail or {},
    )
    session.add(evt)


def propose_action(session: Session, action: RecoveryAction, org_recovery_mode: RecoveryMode) -> None:
    """Advance a PROPOSED action to PENDING_APPROVAL (or AUTHORIZED if autopilot)."""
    if action.action_type not in ALLOWED_ACTION_TYPES_MVP:
        raise AllowlistViolation(f"{action.action_type} is not allowlisted")
    _assert_transition(action, RecoveryState.pending_approval)
    if org_recovery_mode == RecoveryMode.observe_only:
        # Silently keep in PROPOSED; observer cannot approve either
        return
    action.state = RecoveryState.pending_approval
    if org_recovery_mode == RecoveryMode.controlled_autopilot and action.risk_level == "low":
        action.state = RecoveryState.authorized
    _record_audit(session, action.org_id, "system", "recovery.proposed",
                  str(action.id), "proposed", action.state.value)


def approve_action(session: Session, action: RecoveryAction, approver_id: uuid.UUID) -> None:
    """Operator/Admin approves a PENDING_APPROVAL action."""
    _assert_transition(action, RecoveryState.authorized)
    action.state = RecoveryState.authorized
    action.approved_by = approver_id
    action.approved_at = _utcnow()
    _record_audit(session, action.org_id, f"user:{approver_id}", "recovery.approved",
                  str(action.id), "pending_approval", "authorized")


def reject_action(session: Session, action: RecoveryAction, actor_id: uuid.UUID) -> None:
    _assert_transition(action, RecoveryState.rejected)
    action.state = RecoveryState.rejected
    _record_audit(session, action.org_id, f"user:{actor_id}", "recovery.rejected",
                  str(action.id), action.state.value, "rejected")


def dispatch_to_agent(session: Session, action: RecoveryAction, agent_id: uuid.UUID) -> RecoveryExecution:
    """Mark AUTHORIZED → EXECUTING, create an execution record with idempotency key."""
    settings = get_settings()
    if action.action_type not in ALLOWED_ACTION_TYPES_MVP:
        raise AllowlistViolation(f"{action.action_type} is not allowlisted")

    # Circuit-breaker: check consecutive failures for (service, action_type)
    recent = (
        session.query(RecoveryAction)
        .filter(
            RecoveryAction.target_service_id == action.target_service_id,
            RecoveryAction.action_type == action.action_type,
            RecoveryAction.state.in_([RecoveryState.failed, RecoveryState.escalated]),
        )
        .order_by(RecoveryAction.updated_at.desc())
        .limit(settings.circuit_breaker_threshold)
        .all()
    )
    if len(recent) >= settings.circuit_breaker_threshold:
        raise CircuitOpen("Circuit breaker open: too many consecutive failures")

    _assert_transition(action, RecoveryState.executing)
    attempt = action.attempts + 1
    if attempt > settings.max_retries + 1:
        raise AllowlistViolation("Retry limit exceeded")

    idem_key = _idem_key(action.id, attempt)
    action.state = RecoveryState.executing
    action.attempts = attempt

    execution = RecoveryExecution(
        action_id=action.id,
        attempt=attempt,
        idempotency_key=idem_key,
        agent_id=agent_id,
    )
    session.add(execution)
    _record_audit(session, action.org_id, f"agent:{agent_id}", "recovery.dispatched",
                  str(action.id), "authorized", "executing",
                  {"attempt": attempt, "idempotency_key": idem_key})
    return execution


def mark_verifying(session: Session, action: RecoveryAction, execution: RecoveryExecution,
                   exit_status: str, output: str) -> None:
    _assert_transition(action, RecoveryState.verifying)
    action.state = RecoveryState.verifying
    execution.exit_status = exit_status
    execution.output = output
    execution.completed_at = _utcnow()
    _record_audit(session, action.org_id, "system", "recovery.verifying",
                  str(action.id), "executing", "verifying", {"exit_status": exit_status})


def complete_verification(session: Session, action: RecoveryAction,
                           result: VerificationResult) -> None:
    """NEVER marks SUCCEEDED without actual verification evidence."""
    if not result.verified:
        _assert_transition(action, RecoveryState.failed)
        action.state = RecoveryState.failed
        after = "failed"
    else:
        _assert_transition(action, RecoveryState.succeeded)
        action.state = RecoveryState.succeeded
        after = "succeeded"
    session.add(result)
    _record_audit(session, action.org_id, "system", "recovery.completed",
                  str(action.id), "verifying", after,
                  {"verified": result.verified, "checks": result.checks})


def retry_action(session: Session, action: RecoveryAction) -> None:
    """Advance a FAILED action back to AUTHORIZED for retry if within limits."""
    settings = get_settings()
    if action.attempts > settings.max_retries:
        action.state = RecoveryState.escalated
        _record_audit(session, action.org_id, "system", "recovery.escalated",
                      str(action.id), "failed", "escalated",
                      {"attempts": action.attempts})
        return
    _assert_transition(action, RecoveryState.authorized)
    action.state = RecoveryState.authorized
    _record_audit(session, action.org_id, "system", "recovery.retry",
                  str(action.id), "failed", "authorized", {"attempt": action.attempts})
