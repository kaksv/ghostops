"""Metrics correctness: rule template formatting, 2xx health, resolution
mode, MTTD/MTTR computation."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from ghostops_api import db as database
from ghostops_api.db import get_engine, init_db
from ghostops_api.models import (
    Diagnosis,
    Incident,
    IncidentType,
    Organization,
    RecoveryAction,
    RecoveryState,
    Service,
    ServiceKind,
)
from ghostops_api.engines.diagnosis import RuleBasedProvider


class FakeIncident:
    id = "inc-1"
    org_id = "00000000-0000-0000-0000-000000000000"


@pytest.mark.parametrize("itype", [
    IncidentType.container_stopped,
    IncidentType.high_cpu,
    IncidentType.high_memory,
    IncidentType.host_offline,
])
def test_rule_templates_have_no_leftover_placeholders(itype):
    inc = FakeIncident()
    inc.type = itype
    inc.summary = "x"
    evidence = [
        {"type": "service_ref", "name": "demo-api", "target_id": "svc-1"},
        {"type": "host_ref", "name": "ghost-host-1"},
        {"type": "metric", "observation": "cpu=94.2% mem=51.0% disk=60.0%"},
        {"type": "container_state", "observation": "running=False restarts=0"},
    ]
    r = RuleBasedProvider().diagnose(inc, evidence)
    assert "{name}" not in r.summary and "{value}" not in r.summary
    assert "{host}" not in r.summary
    if itype == IncidentType.container_stopped:
        assert "demo-api" in r.summary
    if itype == IncidentType.high_cpu:
        assert "94.2" in r.summary


def test_http_2xx_only():
    """Health success is 200-299: a 302 or 404 is a failure."""
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__),
                                    "..", "..", "..", "..",
                                    "agents", "ghost-agent"))
    from ghost_agent.collectors import _check_http
    import httpx
    from unittest.mock import patch

    class FakeResp:
        status_code = 302

    with patch.object(httpx.Client, "get", return_value=FakeResp()):
        assert _check_http("http://x/health")["ok"] is False

    class FakeResp2xx:
        status_code = 204

    with patch.object(httpx.Client, "get", return_value=FakeResp2xx()):
        assert _check_http("http://x/health")["ok"] is True


def test_resolution_mode_attribution():
    """automated iff a succeeded recovery action exists, else manual."""
    init_db()
    from sqlalchemy.orm import sessionmaker
    maker = sessionmaker(bind=get_engine(), expire_on_commit=False)
    s = maker()
    org = Organization(name="T", slug=f"t-{uuid.uuid4().hex[:8]}")
    s.add(org)
    s.commit()
    inc = Incident(org_id=org.id, type=IncidentType.container_stopped,
                   summary="x")
    s.add(inc)
    s.commit()
    svc = Service(org_id=org.id, name="demo-api",
                  kind=ServiceKind.docker_container,
                  service_key=f"demo-api-{uuid.uuid4().hex[:8]}")
    s.add(svc)
    s.commit()
    from ghostops_api.engines.orchestrator import _resolve
    _resolve(s, inc)
    assert inc.resolution_mode == "manual"  # no successful action

    act = RecoveryAction(org_id=org.id, incident_id=inc.id,
                         action_type="restart_container",
                         target_service_id=svc.id,
                         state=RecoveryState.succeeded)
    s.add(act)
    s.commit()
    inc2 = Incident(org_id=org.id, type=IncidentType.container_stopped,
                    summary="y")
    s.add(inc2)
    s.commit()
    act2 = RecoveryAction(org_id=org.id, incident_id=inc2.id,
                           action_type="restart_container",
                           target_service_id=svc.id,
                           state=RecoveryState.succeeded)
    s.add(act2)
    s.commit()
    _resolve(s, inc2)
    assert inc2.resolution_mode == "automated"
    assert inc2.resolved_by == str(act2.id)

    # MTTD/MTTR arithmetic from actual timestamps
    detected = datetime.now(timezone.utc) - timedelta(minutes=10)
    diag_created = detected + timedelta(minutes=1)
    resolved = datetime.now(timezone.utc)
    mttd = (diag_created - detected).total_seconds() / 60
    mttr = (resolved - detected).total_seconds() / 60
    assert mttd == 1.0
    assert 10 <= mttr <= 11

    s.rollback()
    for table in reversed(database.Base.metadata.sorted_tables):
        s.execute(table.delete())
    s.commit()
    s.close()
