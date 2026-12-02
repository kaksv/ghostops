"""Engine-level tests for the mandatory recovery invariants."""
import uuid

import pytest

from ghostops_api.engines.recovery import (
    AllowlistViolation,
    CircuitOpen,
    approve_action,
    dispatch_to_agent,
    mark_verifying,
    complete_verification,
    propose_action,
    reject_action,
    retry_action,
)
from ghostops_api.models import (
    ActionType,
    Agent,
    Host,
    Incident,
    IncidentType,
    RecoveryAction,
    RecoveryMode,
    RecoveryState,
    RecoveryExecution,
    VerificationResult,
    Service,
    ServiceKind,
)
from ghostops_api.state_machines import InvalidTransition


def _seed(session, org, action_type=ActionType.restart_container):
    s, org = session
    agent = Agent(org_id=org.id, name="a1", token_hash=f"h1-{uuid.uuid4()}")
    s.add(agent)
    s.flush()
    host = Host(org_id=org.id, agent_id=agent.id, hostname="h")
    s.add(host)
    svc = Service(org_id=org.id, host_id=host.id, name=f"demo-api",
                  kind=ServiceKind.docker_container, service_key=f"demo-api-{uuid.uuid4().hex[:8]}")
    s.add(svc)
    inc = Incident(org_id=org.id, service_id=svc.id, host_id=host.id,
                   type=IncidentType.container_stopped, summary="stopped")
    s.add(inc)
    s.commit()
    action = RecoveryAction(
        org_id=org.id, incident_id=inc.id, action_type=action_type,
        target_service_id=svc.id, state=RecoveryState.pending_approval,
        params={"container": "demo-api"},
    )
    s.add(action)
    s.commit()
    return action, agent, svc, inc


def _approve_and_dispatch(session, org, action, approver):
    approve_action(session[0], action, approver)
    session[0].commit()
    return dispatch_to_agent(session[0], action, _agent_of(session, org))


def _agent_of(session, org):
    return session[0].query(Agent).filter_by(org_id=org.id).first()


def test_invariant_1_unauthorized_never_executes(session):
    """An action that was never approved cannot reach EXECUTING."""
    action, agent, svc, inc = _seed(session, session[1])
    with pytest.raises(InvalidTransition):
        dispatch_to_agent(session[0], action, agent.id)  # pending_approval -> executing illegal
    assert action.state == RecoveryState.pending_approval
    assert session[0].query(RecoveryExecution).count() == 0


def test_invariant_2_unknown_actions_rejected(session):
    action, agent, svc, inc = _seed(session, session[1],
                                     action_type=ActionType.restart_service)  # P1, not allowlisted
    action.state = RecoveryState.proposed
    with pytest.raises(AllowlistViolation):
        propose_action(session[0], action, RecoveryMode.approval_required)
    # Even if state were forced past approval, dispatch re-checks the allowlist
    action.state = RecoveryState.authorized
    with pytest.raises(AllowlistViolation):
        dispatch_to_agent(session[0], action, _agent_of(session, session[1]).id)


def test_invariant_3_invalid_transitions_rejected(session):
    action, *_ = _seed(session, session[1])
    approve_action(session[0], action, uuid.uuid4())
    # A second approval (authorized -> authorized) is illegal, as is rejecting
    # an already-authorized action.
    with pytest.raises(InvalidTransition):
        approve_action(session[0], action, uuid.uuid4())
    with pytest.raises(InvalidTransition):
        reject_action(session[0], action, uuid.uuid4())


def test_invariant_4_idempotency(session):
    action, agent, svc, inc = _seed(session, session[1])
    approve_action(session[0], action, uuid.uuid4())
    ex1 = dispatch_to_agent(session[0], action, agent.id)
    session[0].commit()
    # A duplicated dispatch request (same attempt) must hit the unique
    # (action_id, attempt) + idempotency_key constraints — no second execution.
    action.state = RecoveryState.authorized
    action.attempts = 0  # simulate the duplicate request arriving twice
    with pytest.raises(Exception):
        dispatch_to_agent(session[0], action, agent.id)
        session[0].commit()
    session[0].rollback()
    count = session[0].query(RecoveryExecution).filter_by(action_id=action.id).count()
    assert count == 1


def test_invariant_5_success_requires_verification(session):
    action, agent, svc, inc = _seed(session, session[1])
    approve_action(session[0], action, uuid.uuid4())
    ex = dispatch_to_agent(session[0], action, agent.id)
    session[0].commit()
    # Agent reports failure of the app even though command exit was ok
    mark_verifying(session[0], action, ex, "ok", "container restarted")
    vr = VerificationResult(action_id=action.id, verified=False,
                            checks=[{"name": "http_health", "ok": False}],
                            detail="http_ok=False")
    complete_verification(session[0], action, vr)
    assert action.state == RecoveryState.failed
    session[0].commit()
    # happy: verified
    action2, *_ = _seed(session, session[1])
    approve_action(session[0], action2, uuid.uuid4())
    ex2 = dispatch_to_agent(session[0], action2, agent.id)
    mark_verifying(session[0], action2, ex2, "ok", "restarted")
    vr2 = VerificationResult(action_id=action2.id, verified=True,
                             checks=[{"name": "container_running", "ok": True},
                                     {"name": "http_health", "ok": True}],
                             detail="all ok")
    complete_verification(session[0], action2, vr2)
    assert action2.state == RecoveryState.succeeded


def test_invariant_6_retry_limits(session):
    from ghostops_api.config import get_settings
    action, agent, svc, inc = _seed(session, session[1])
    approve_action(session[0], action, uuid.uuid4())
    ex = dispatch_to_agent(session[0], action, agent.id)
    session[0].commit()
    action.state = RecoveryState.failed
    session[0].commit()
    # bump attempts beyond the limit then retry -> escalated
    action.attempts = get_settings().max_retries + 1
    retry_action(session[0], action)
    assert action.state == RecoveryState.escalated
    with pytest.raises((AllowlistViolation, InvalidTransition)):
        dispatch_to_agent(session[0], action, agent.id)  # escalated actions cannot execute


def test_invariant_7_circuit_breaker(session):
    s, org = session
    # Create prior failed actions for the same service
    action, agent, svc, inc = _seed(session, org)
    for _ in range(3):
        failed = RecoveryAction(
            org_id=org.id, incident_id=inc.id, action_type=ActionType.restart_container,
            target_service_id=svc.id, state=RecoveryState.failed,
        )
        s.add(failed)
    s.commit()
    approve_action(session[0], action, uuid.uuid4())
    with pytest.raises(CircuitOpen):
        dispatch_to_agent(session[0], action, agent.id)


def test_observe_only_blocks_approval_flow(session):
    s, org = session
    org.recovery_mode = RecoveryMode.observe_only
    s.commit()
    action, *_ = _seed(session, org)
    action.state = RecoveryState.proposed
    propose_action(s, action, RecoveryMode.observe_only)
    assert action.state == RecoveryState.proposed  # never advanced
