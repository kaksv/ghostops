"""Durable diagnosis queue (PostgreSQL).

Jobs are claimed atomically with FOR UPDATE SKIP LOCKED so multiple workers
never process the same job; leases make crashed workers recoverable; no
database lock is ever held during AI inference (claim commits, then inference
runs with no open transaction).
"""
from __future__ import annotations

import random
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import DiagnosisJob, Incident, JobStatus


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def enqueue_ai_diagnosis(session: Session, incident: Incident,
                         evidence: list[dict]) -> DiagnosisJob | None:
    """Idempotent: if a pending/running job exists for this incident, do
    nothing. Returns the (new) job. Caller commits."""
    existing = session.query(DiagnosisJob).filter(
        DiagnosisJob.incident_id == incident.id,
        DiagnosisJob.status.in_([JobStatus.pending, JobStatus.running]),
    ).first()
    if existing is not None:
        return None
    job = DiagnosisJob(
        org_id=incident.org_id,
        incident_id=incident.id,
        evidence_snapshot=evidence,
        max_attempts=get_settings().job_max_attempts,
    )
    session.add(job)
    session.flush()
    return job


def claim_next_job(session: Session, worker_id: str) -> DiagnosisJob | None:
    """Atomically claim the oldest runnable job. On PostgreSQL this uses
    FOR UPDATE SKIP LOCKED (multi-worker safe). On SQLite (tests) a
    single-process select-then-update is equivalent."""
    s = get_settings()
    lease = timedelta(seconds=s.job_lease_seconds)
    now = _utcnow()
    lease_until = now + lease

    if session.bind.dialect.name == "postgresql":
        result = session.execute(text("""
            UPDATE diagnosis_jobs SET
                status = 'running',
                claimed_by = :worker,
                claimed_at = :now,
                lease_expires_at = :lease,
                updated_at = :now
            WHERE id = (
                SELECT id FROM diagnosis_jobs
                WHERE (status = 'pending'
                       AND (lease_expires_at IS NULL OR lease_expires_at < :now))
                   OR (status = 'running' AND lease_expires_at < :now)
                ORDER BY created_at ASC
                FOR UPDATE SKIP LOCKED
                LIMIT 1
            )
            RETURNING id
        """), {"worker": worker_id, "now": now, "lease": lease_until}).first()
        if result is None:
            return None
        return session.get(DiagnosisJob, result[0])

    # SQLite fallback (tests): claim inside the current transaction.
    from sqlalchemy import select
    job = session.execute(
        select(DiagnosisJob).where(
            ((DiagnosisJob.status == JobStatus.pending) &
             ((DiagnosisJob.lease_expires_at.is_(None)) |
              (DiagnosisJob.lease_expires_at < now))) |
            ((DiagnosisJob.status == JobStatus.running) &
             (DiagnosisJob.lease_expires_at < now))
        ).order_by(DiagnosisJob.created_at.asc()).limit(1)
    ).scalar_one_or_none()
    if job is None:
        return None
    job.status = JobStatus.running
    job.claimed_by = worker_id
    job.claimed_at = now
    job.lease_expires_at = lease_until
    return job


def complete_job(session: Session, job: DiagnosisJob, engine: str, model: str,
                 inference_ms: int) -> None:
    job.status = JobStatus.succeeded
    job.finished_at = _utcnow()
    job.engine = engine
    job.model = model
    job.inference_ms = inference_ms
    job.lease_expires_at = None


def skip_job(session: Session, job: DiagnosisJob, reason: str) -> None:
    job.status = JobStatus.skipped
    job.finished_at = _utcnow()
    job.fallback_reason = reason
    job.lease_expires_at = None


def fail_job(session: Session, job: DiagnosisJob, error: str) -> bool:
    """Record a failure. Returns True if the job may be retried, False if it
    is exhausted (then status becomes failed permanently)."""
    s = get_settings()
    job.attempts += 1
    job.error = error[:2000]
    if job.attempts >= job.max_attempts:
        job.status = JobStatus.failed
        job.finished_at = _utcnow()
        job.lease_expires_at = None
        return False
    # requeue with backoff: pending again, runnable after a delay encoded in
    # the lease (claim requires lease < now only for running; for pending we
    # gate via updated_at + backoff by setting lease in the future and using
    # it as a not-before marker)
    job.status = JobStatus.pending
    backoff = s.job_backoff_base_seconds * (2 ** (job.attempts - 1))
    backoff = backoff * (1 + random.random() * 0.25)  # jitter
    job.lease_expires_at = _utcnow() + timedelta(seconds=backoff)
    return True
