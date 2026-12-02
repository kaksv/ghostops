from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db import get_session
from ... import events
from ...engines.recovery import (
    AllowlistViolation,
    CircuitOpen,
    approve_action,
    dispatch_to_agent,
    reject_action,
    retry_action,
)
from ...models import (
    Agent,
    Diagnosis,
    Host,
    Incident,
    IncidentState,
    RecoveryAction,
    RecoveryMode,
    RecoveryState,
    Role,
    Service,
    VerificationResult,
)
from ...security import OperatorOrAdmin
from ...state_machines import InvalidTransition

router = APIRouter(prefix="/recoveries", tags=["recoveries"])


def _serialize(a: RecoveryAction, execs, vr) -> dict:
    return {
        "id": str(a.id),
        "incident_id": str(a.incident_id),
        "action_type": a.action_type.value,
        "target_service_id": str(a.target_service_id),
        "state": a.state.value,
        "risk_level": a.risk_level,
        "requires_approval": a.requires_approval,
        "approved_at": a.approved_at.isoformat() if a.approved_at else None,
        "attempts": a.attempts,
        "params": a.params,
        "executions": [
            {"id": str(e.id), "attempt": e.attempt, "idempotency_key": e.idempotency_key,
             "exit_status": e.exit_status, "output": (e.output or "")[:2000],
             "dispatched_at": e.dispatched_at.isoformat()}
            for e in execs
        ],
        "verification": (
            {"verified": vr.verified, "checks": vr.checks, "detail": vr.detail,
             "verified_at": vr.verified_at.isoformat()}
            if vr else None
        ),
    }


@router.get("")
def list_recoveries(auth: OperatorOrAdmin, session: Session = Depends(get_session)):
    actions = session.scalars(
        select(RecoveryAction).where(RecoveryAction.org_id == auth.org.id)
        .order_by(RecoveryAction.created_at.desc()).limit(100)
    ).all()
    out = []
    for a in actions:
        from ...models import RecoveryExecution
        execs = session.scalars(
            select(RecoveryExecution).where(RecoveryExecution.action_id == a.id)
            .order_by(RecoveryExecution.attempt)
        ).all()
        vr = session.scalar(
            select(VerificationResult).where(VerificationResult.action_id == a.id)
            .order_by(VerificationResult.verified_at.desc())
        )
        out.append(_serialize(a, execs, vr))
    return out


@router.post("/{action_id}/approve")
def approve(action_id: str, auth: OperatorOrAdmin, session: Session = Depends(get_session)):
    action = session.get(RecoveryAction, action_id)
    if action is None or action.org_id != auth.org.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    if auth.org.recovery_mode == RecoveryMode.observe_only:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Recovery mode is observe_only; no actions may be authorized")
    try:
        approve_action(session, action, auth.user.id)
    except InvalidTransition as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))

    # Dispatch: find the agent for the target service's host
    svc = session.get(Service, action.target_service_id)
    host = session.get(Host, svc.host_id) if svc else None
    agent = None
    if host is not None:
        agent = session.scalar(select(Agent).where(Agent.id == host.agent_id))
    if agent is None:
        agent = session.scalar(select(Agent).where(Agent.org_id == auth.org.id, Agent.revoked.is_(False)))
    if agent is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "No online agent to dispatch to")

    try:
        dispatch_to_agent(session, action, agent.id)
    except (AllowlistViolation, CircuitOpen, InvalidTransition) as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    session.commit()
    events.publish(str(auth.org.id), {
        "type": "recovery.approved", "at": datetime.now(timezone.utc).isoformat(),
        "payload": {"id": str(action.id), "state": action.state.value},
    })
    return {"ok": True, "state": action.state.value, "attempts": action.attempts}


@router.post("/{action_id}/reject")
def reject(action_id: str, auth: OperatorOrAdmin, session: Session = Depends(get_session)):
    action = session.get(RecoveryAction, action_id)
    if action is None or action.org_id != auth.org.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    try:
        reject_action(session, action, auth.user.id)
    except InvalidTransition as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    session.commit()
    return {"ok": True, "state": action.state.value}


@router.post("/{action_id}/retry")
def retry(action_id: str, auth: OperatorOrAdmin, session: Session = Depends(get_session)):
    action = session.get(RecoveryAction, action_id)
    if action is None or action.org_id != auth.org.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    try:
        retry_action(session, action)
    except InvalidTransition as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc))
    session.commit()
    return {"ok": True, "state": action.state.value}
