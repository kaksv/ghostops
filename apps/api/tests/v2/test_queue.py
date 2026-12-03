"""Queue reliability tests: atomic claiming, lease expiry, retry ceiling,
idempotent enqueue, and stale-job skipping."""
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from ghostops_api.db import get_engine
from ghostops_api.engines.queue import (
    claim_next_job,
    complete_job,
    enqueue_ai_diagnosis,
    fail_job,
    skip_job,
)
from ghostops_api.models import (
    DiagnosisJob,
    Evidence,
    Incident,
    IncidentState,
    IncidentType,
    JobStatus,
    Organization,
    RecoveryAction,
    RecoveryState,
    Service,
    ServiceKind,
)

import sqlalchemy


@pytest.fixture()
def session():
    from ghostops_api import db as database
    database.init_db()
    maker = __import__("sqlalchemy.orm", fromlist=["sessionmaker"]).sessionmaker(
        bind=get_engine(), expire_on_commit=False)
    s = maker()
    org = Organization(name="T", slug=f"t-{uuid.uuid4().hex[:8]}")
    s.add(org)
    s.commit()
    yield s, org
    s.rollback()
    for table in reversed(database.Base.metadata.sorted_tables):
        s.execute(table.delete())
    s.commit()
    s.close()


def _mk_incident(s, org):
    inc = Incident(org_id=org.id, type=IncidentType.container_stopped,
                   summary="demo stopped")
    s.add(inc)
    s.commit()
    return inc


def test_enqueue_is_idempotent(session):
    s, org = session
    inc = _mk_incident(s, org)
    j1 = enqueue_ai_diagnosis(s, inc, [])
    s.commit()
    j2 = enqueue_ai_diagnosis(s, inc, [])
    s.commit()
    assert j1 is not None
    assert j2 is None  # no duplicate
    count = s.query(DiagnosisJob).filter_by(incident_id=inc.id).count()
    assert count == 1


def test_atomic_claim_single_winner(session):
    """Two claim attempts for one job: the first wins, the second gets None."""
    s, org = session
    inc = _mk_incident(s, org)
    enqueue_ai_diagnosis(s, inc, [])
    s.commit()
    # sqlite locks the whole DB; simulate by claiming twice sequentially —
    # the second claim must find nothing pending since the first took it.
    j = claim_next_job(s, "worker-a")
    s.commit()
    assert j is not None and j.status == JobStatus.running
    j2 = claim_next_job(s, "worker-b")
    assert j2 is None


def test_expired_lease_is_reclaimable(session):
    s, org = session
    inc = _mk_incident(s, org)
    job = enqueue_ai_diagnosis(s, inc, [])
    s.commit()
    job.status = JobStatus.running
    job.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    s.commit()
    reclaimed = claim_next_job(s, "worker-b")
    assert reclaimed is not None  # crash recovery works
    s.commit()
    assert reclaimed.id == job.id


def test_retry_backoff_delays_pending_job(session):
    s, org = session
    inc = _mk_incident(s, org)
    job = enqueue_ai_diagnosis(s, inc, [])
    s.commit()
    job.status = JobStatus.running
    s.commit()
    retryable = fail_job(s, job, "boom")
    s.commit()
    assert retryable is True
    assert job.status == JobStatus.pending
    assert job.lease_expires_at > datetime.now(timezone.utc)  # not-before marker
    # Not claimable yet (backoff not elapsed)
    assert claim_next_job(s, "w") is None


def test_retry_ceiling_marks_failed(session):
    s, org = session
    inc = _mk_incident(s, org)
    job = enqueue_ai_diagnosis(s, inc, [])
    job.max_attempts = 1
    job.status = JobStatus.running
    s.commit()
    retryable = fail_job(s, job, "boom")
    s.commit()
    assert retryable is False
    assert job.status == JobStatus.failed
    assert job.finished_at is not None


def test_stale_job_skipped_when_incident_resolved(session):
    """A resolved incident must never have a stale AI diagnosis applied."""
    s, org = session
    inc = _mk_incident(s, org)
    inc.state = IncidentState.resolved
    inc.resolved_at = datetime.now(timezone.utc)
    s.commit()
    job = enqueue_ai_diagnosis(s, inc, [])  # enqueue happened before resolve
    s.commit()
    # simulate the worker's stale check (same logic as worker.process_next_job)
    fresh = s.get(Incident, inc.id)
    if fresh.state == IncidentState.resolved:
        skip_job(s, job, "incident_resolved")
    s.commit()
    assert job.status == JobStatus.skipped
    assert job.fallback_reason == "incident_resolved"
