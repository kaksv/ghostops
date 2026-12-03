"""The heartbeat path must never invoke AI inference, and must stay fast."""
import time
import uuid

import pytest

from ghostops_api import db as database
from ghostops_api.db import get_engine, init_db
from ghostops_api.models import Agent


@pytest.fixture()
def session():
    database.init_db()
    from sqlalchemy.orm import sessionmaker
    maker = sessionmaker(bind=get_engine(), expire_on_commit=False)
    s = maker()
    agent = Agent(org_id=None, name="t", token_hash=f"th-{uuid.uuid4()}")
    # org needed: create via organization
    from ghostops_api.models import Organization
    org = Organization(name="T", slug=f"t-{uuid.uuid4().hex[:8]}")
    s.add(org)
    s.commit()
    agent.org_id = org.id
    s.add(agent)
    s.commit()
    yield s, agent
    s.rollback()
    for table in reversed(database.Base.metadata.sorted_tables):
        s.execute(table.delete())
    s.commit()
    s.close()


def test_process_report_never_calls_ai(session, monkeypatch):
    """Poison the AI provider: any call fails the test. The heartbeat must
    produce a rule-based provisional diagnosis and enqueue instead."""
    s, agent = session
    from ghostops_api.engines import orchestrator
    from ghostops_api.engines.diagnosis import OllamaProvider

    def poisoned_diagnose(self, incident, evidence):
        raise AssertionError("AI inference ran on the heartbeat path!")

    monkeypatch.setattr(OllamaProvider, "diagnose", poisoned_diagnose)
    monkeypatch.setattr("ghostops_api.engines.diagnosis.OllamaProvider.diagnose",
                        poisoned_diagnose)

    report = {
        "agent_version": "0.2.0",
        "hostname": "test-host",
        "os": "Linux test",
        "cpu_percent": 12.0,
        "mem_percent": 40.0,
        "disk_percent": 55.0,
        "cpu_count": 4,
        "docker_available": True,
        "net": {},
        "containers": [
            {"name": "demo-api", "running": False, "state": "stopped",
             "restart_count": 0, "cpu_percent": None,
             "http": {"url": "http://demo-api:8000/health", "ok": False,
                      "status": None, "latency_ms": None,
                      "error": "container not running"},
             "telemetry_state": "reported"},
        ],
        "http_checks": [],
    }

    start = time.monotonic()
    opened: list[str] = []
    # feed consecutive failing reports to cross the threshold
    for _ in range(4):
        result = orchestrator.process_report(s, agent, report)
        opened.extend(result["incidents_opened"])
        s.commit()
    elapsed = time.monotonic() - start

    assert elapsed < 2.0, f"heartbeat processing too slow: {elapsed:.2f}s"
    # An incident was opened (container stopped after 3 consecutive fails)
    assert len(opened) == 1
    inc_id = opened[0]
    # A rule-based provisional diagnosis exists, and an AI job is enqueued
    import uuid as _uuid
    from ghostops_api.models import Diagnosis, DiagnosisJob
    from sqlalchemy import select
    diag = s.scalar(select(Diagnosis).where(
        Diagnosis.incident_id == _uuid.UUID(inc_id)
    ))
    assert diag is not None, f"No diagnosis was created for incident {inc_id}"
    assert diag.engine.value == "rules"
    assert diag.provisional is True
    job = s.scalar(select(DiagnosisJob).where(
        DiagnosisJob.incident_id == _uuid.UUID(inc_id)
    ))
    assert job is not None
    assert job.status.value == "pending"
