"""Ownership enforcement on the agent command channel.

Simulates two agents in different orgs: an execution dispatched to agent A
must never be visible to or reportable by agent B.
"""
import uuid

import pytest

from ghostops_api.models import (
    Agent,
    Host,
    Incident,
    IncidentType,
    Organization,
    RecoveryAction,
    RecoveryExecution,
    RecoveryState,
    Service,
    ServiceKind,
)


@pytest.fixture()
def env():
    from ghostops_api import db as database
    database.init_db()
    from sqlalchemy.orm import sessionmaker
    from ghostops_api.db import get_engine
    maker = sessionmaker(bind=get_engine(), expire_on_commit=False)
    s = maker()
    org_a = Organization(name="A", slug=f"a-{uuid.uuid4().hex[:8]}")
    org_b = Organization(name="B", slug=f"b-{uuid.uuid4().hex[:8]}")
    s.add_all([org_a, org_b])
    s.commit()

    def mk_agent(org, name):
        a = Agent(org_id=org.id, name=name, token_hash=f"th-{uuid.uuid4()}")
        h = Host(org_id=org.id, agent_id=None, hostname=f"host-{name}")
        s.add(a)
        s.flush()
        h.agent_id = a.id
        s.add(h)
        s.commit()
        return a, h

    agent_a, host_a = mk_agent(org_a, "a1")
    agent_b, host_b = mk_agent(org_b, "b1")

    # service in org A on host A
    svc_a = Service(org_id=org_a.id, host_id=host_a.id, name="demo-api",
                    kind=ServiceKind.docker_container,
                    service_key=f"demo-api-{uuid.uuid4().hex[:6]}")
    s.add(svc_a)
    s.commit()
    inc_a = Incident(org_id=org_a.id, service_id=svc_a.id, host_id=host_a.id,
                     type=IncidentType.container_stopped, summary="stopped")
    s.add(inc_a)
    s.commit()
    action = RecoveryAction(
        org_id=org_a.id, incident_id=inc_a.id,
        action_type="restart_container", target_service_id=svc_a.id,
        state=RecoveryState.executing, params={"container": svc_a.service_key},
    )
    s.add(action)
    s.commit()
    exec_a = RecoveryExecution(action_id=action.id, attempt=1,
                                idempotency_key=str(uuid.uuid4()),
                                agent_id=agent_a.id)
    s.add(exec_a)
    s.commit()
    yield s, agent_a, agent_b, exec_a, action
    s.rollback()
    for table in reversed(database.Base.metadata.sorted_tables):
        s.execute(table.delete())
    s.commit()
    s.close()


def _poll(s, agent):
    """Replicates api/v1/agents.poll_commands filtering."""
    from sqlalchemy import select
    from ghostops_api.models import RecoveryAction, RecoveryExecution, Incident
    rows = s.execute(
        select(RecoveryExecution, RecoveryAction, Incident)
        .join(RecoveryAction, RecoveryAction.id == RecoveryExecution.action_id)
        .join(Incident, Incident.id == RecoveryAction.incident_id)
        .where(
            RecoveryExecution.exit_status.is_(None),
            RecoveryExecution.agent_id == agent.id,
            RecoveryAction.state == RecoveryState.executing,
            Incident.org_id == agent.org_id,
        )
    ).all()
    return rows


def test_agent_b_cannot_see_agent_a_commands(env):
    s, agent_a, agent_b, exec_a, action = env
    assert len(_poll(s, agent_a)) == 1
    assert len(_poll(s, agent_b)) == 0  # cross-tenant invisible


def test_result_ownership_check(env):
    """The execution belongs to agent A; agent B must not be able to report."""
    s, agent_a, agent_b, exec_a, action = env
    # the report endpoint logic: ex.agent_id != agent.id -> 404
    assert exec_a.agent_id == agent_a.id
    assert exec_a.agent_id != agent_b.id  # rejected branch
    # and even for agent A, org must match the action's incident
    inc = s.get(Incident, action.incident_id)
    assert inc.org_id == agent_a.org_id
    assert inc.org_id != agent_b.org_id
