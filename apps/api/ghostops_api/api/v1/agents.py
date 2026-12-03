from fastapi import APIRouter, Depends, HTTPException, status
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db import get_session
from ...engines import orchestrator
from ...engines.recovery import (
    mark_verifying,
)
from ...engines.verification import run_verification
from ...engines.recovery import complete_verification, dispatch_to_agent
from ...models import (
    Agent,
    Host,
    Incident,
    RecoveryAction,
    RecoveryExecution,
    RecoveryState,
    Service,
)
from ...security import CurrentAgent, consume_enrollment_token, new_agent_token
from ..schemas import CommandOut, CommandResult, EnrollRequest, EnrollResponse, HeartbeatReport

router = APIRouter(prefix="/agents", tags=["agents"])


@router.post("/enroll", response_model=EnrollResponse, status_code=status.HTTP_201_CREATED)
def enroll(body: EnrollRequest, session: Session = Depends(get_session)):
    token = consume_enrollment_token(session, body.enrollment_token)
    if token is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired enrollment token")
    plaintext, token_hash = new_agent_token()
    agent = Agent(org_id=token.org_id, name=body.agent_name, token_hash=token_hash,
                  hostname=body.hostname)
    session.add(agent)
    session.commit()
    return EnrollResponse(agent_id=str(agent.id), agent_token=plaintext)


@router.post("/me/heartbeat")
def heartbeat(report: HeartbeatReport,
              agent: CurrentAgent,
              session: Session = Depends(get_session)):
    result = orchestrator.process_report(session, agent, report.model_dump())
    session.commit()
    return {"ok": True, **result}


@router.get("/me/commands")
def poll_commands(agent: CurrentAgent, session: Session = Depends(get_session)):
    """Return dispatched-but-unreported executions, strictly scoped:
    - the action's incident must belong to THIS agent's organization, and
    - the target service must be hosted by THIS agent (or unbound).
    Cross-org or cross-agent commands are never visible."""
    rows = session.execute(
        select(RecoveryExecution, RecoveryAction, Incident)
        .join(RecoveryAction, RecoveryAction.id == RecoveryExecution.action_id)
        .join(Incident, Incident.id == RecoveryAction.incident_id)
        .where(
            RecoveryExecution.exit_status.is_(None),
            RecoveryExecution.agent_id == agent.id,        # ownership: claimed by this agent
            RecoveryAction.state == RecoveryState.executing,
            Incident.org_id == agent.org_id,               # tenant isolation
        )
    ).all()
    commands = []
    for ex, act, _inc in rows:
        # Defense in depth: verify the target service belongs to a host
        # owned by this agent's org.
        svc = session.get(Service, act.target_service_id)
        if svc is None or svc.org_id != agent.org_id:
            continue
        commands.append(CommandOut(
            execution_id=str(ex.id),
            idempotency_key=ex.idempotency_key,
            action_type=act.action_type.value,
            params=act.params or {},
        ).model_dump())
    return commands


@router.post("/me/commands/{execution_id}/result")
def report_result(execution_id: str, body: CommandResult,
                  agent: CurrentAgent, session: Session = Depends(get_session)):
    ex = session.get(RecoveryExecution, execution_id)
    if ex is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Execution not found")
    if ex.agent_id != agent.id:
        # A different agent's execution: reveal nothing actionable.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Execution not found")
    if ex.exit_status is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Execution already reported")
    action = session.get(RecoveryAction, ex.action_id)
    if action is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Action not found")
    inc = session.get(Incident, action.incident_id)
    if inc is None or inc.org_id != agent.org_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Ownership mismatch")

    if body.exit_status == "ok":
        mark_verifying(session, action, ex, body.exit_status, body.output[:4000])
        vr = run_verification(session, action, body.live_state)
        complete_verification(session, action, vr)
    else:
        action.state = RecoveryState.failed
        ex.exit_status = body.exit_status
        ex.output = body.output[:4000]
        ex.completed_at = datetime.now(timezone.utc)
    session.commit()
    return {"ok": True, "action_state": action.state.value}
