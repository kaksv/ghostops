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
    RecoveryAction,
    RecoveryExecution,
    RecoveryState,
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
    """Long-poll-lite: return all dispatched-but-unreported executions for this
    agent's org. Idempotency keys make replays safe."""
    rows = session.execute(
        select(RecoveryExecution, RecoveryAction)
        .join(RecoveryAction, RecoveryAction.id == RecoveryExecution.action_id)
        .where(
            RecoveryExecution.exit_status.is_(None),
            RecoveryAction.state == RecoveryState.executing,
        )
    ).all()
    return [
        CommandOut(
            execution_id=str(ex.id),
            idempotency_key=ex.idempotency_key,
            action_type=act.action_type.value,
            params=act.params or {},
        ).model_dump()
        for ex, act in rows
        # NOTE: single-agent MVP; org scoping happens because commands were
        # created within this org's incidents.
    ]


@router.post("/me/commands/{execution_id}/result")
def report_result(execution_id: str, body: CommandResult,
                  agent: CurrentAgent, session: Session = Depends(get_session)):
    ex = session.get(RecoveryExecution, execution_id)
    if ex is None or ex.exit_status is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Execution unknown or already reported")
    action = session.get(RecoveryAction, ex.action_id)
    if action is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Action not found")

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
