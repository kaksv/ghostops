"""GhostBrain AI enrichment worker.

A single-process loop (concurrency 1 per settings.ai_concurrency) that claims
diagnosis jobs atomically (FOR UPDATE SKIP LOCKED), runs Ollama inference
WITHOUT holding any database session or lock, and persists validated results.

Crash-safe: leases expire and a later pass reclaims the job.
"""
from __future__ import annotations

import logging
import signal
import time
from datetime import datetime, timezone

import sqlalchemy
from sqlalchemy.orm import sessionmaker

from .config import get_settings
from .db import get_engine, init_db
from . import events
from .engines.diagnosis import run_ai_diagnosis
from .engines.queue import claim_next_job, complete_job, fail_job, skip_job
from .models import DiagnosisJob, Evidence, Incident, IncidentState, Service

logging.basicConfig(level=logging.INFO,
                    format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}')
log = logging.getLogger("ghostops.worker")

_running = True


def _stop(*_):
    global _running
    _running = False
    log.info("shutdown requested")


def _gather_evidence(session, incident: Incident) -> list[dict]:
    rows = session.scalars(
        sqlalchemy.select(Evidence).where(Evidence.incident_id == incident.id)
        .order_by(Evidence.ts.desc()).limit(50)
    ).all()
    evidence = [{"type": e.type, "observation": e.observation} for e in reversed(rows)]
    if incident.service_id:
        svc = session.get(Service, incident.service_id)
        if svc is not None:
            evidence.append({"type": "service_ref", "target_id": str(svc.id),
                             "name": svc.name})
    return evidence


def process_next_job(maker, worker_id: str) -> bool:
    """Claim one job, enrich it, persist. Returns True if a job was claimed."""
    settings = get_settings()

    # Phase 1: atomic claim in its own transaction
    s = maker()
    job = claim_next_job(s, worker_id)
    if job is None:
        s.close()
        return False
    s.commit()
    job_id = job.id

    # Phase 2: check incident state; skip stale jobs
    s = maker()
    job = s.get(DiagnosisJob, job_id)
    incident = s.get(Incident, job.incident_id)
    if incident is None:
        skip_job(s, job, "incident_deleted")
        s.commit()
        s.close()
        return True
    if incident.state == IncidentState.resolved:
        skip_job(s, job, "incident_resolved")
        s.commit()
        s.close()
        log.info("job %s skipped: incident already resolved", job_id)
        return True
    incident_id = incident.id
    org_id = incident.org_id
    s.close()

    # AI disabled? Record the reason on the job, monitoring unaffected.
    if settings.ai_provider == "none":
        s = maker()
        job = s.get(DiagnosisJob, job_id)
        if job is not None:
            skip_job(s, job, "ai_provider_disabled")
            s.commit()
        s.close()
        log.info("job %s skipped: no AI provider configured", job_id)
        return True

    # Phase 3: inference — NO session held during the AI call
    t0 = time.monotonic()
    inference_error: Exception | None = None
    diag = None
    try:
        from .engines.diagnosis import OllamaProvider
        # Build a detached incident-like object so the provider needs no session
        class DetachedIncident:
            pass
        det = DetachedIncident()
        det.id = incident_id
        det.type = _incident_type_value(incident_id)
        det.summary = _incident_summary(incident_id)
        evidence = _evidence_for(incident_id, maker)
        result = OllamaProvider().diagnose(det, evidence)
    except Exception as exc:  # noqa: BLE001
        inference_error = exc
        result = None

    inference_ms = int((time.monotonic() - t0) * 1000)

    # Phase 4: persist outcome in its own transaction
    s = maker()
    job = s.get(DiagnosisJob, job_id)
    incident = s.get(Incident, incident_id)
    try:
        if inference_error is not None:
            raise inference_error
        if incident is None or incident.state == IncidentState.resolved:
            skip_job(s, job, "incident_resolved")
            s.commit()
            s.close()
            return True
        evidence = _gather_evidence(s, incident)
        diag = run_ai_diagnosis(s, job, incident, evidence)
        complete_job(s, job, "ai_ollama", settings.ollama_model,
                     diag.inference_ms or inference_ms)
        s.commit()
        events.publish(str(org_id), {
            "type": "diagnosis.ai_completed",
            "at": datetime.now(timezone.utc).isoformat(),
            "payload": {"incident_id": str(incident_id),
                        "model": settings.ollama_model,
                        "inference_ms": diag.inference_ms or inference_ms},
        })
        log.info("AI diagnosis for incident %s completed in %dms",
                 incident_id, diag.inference_ms or inference_ms)
    except Exception as exc:  # noqa: BLE001 — record and retry
        s.rollback()
        s = maker()
        job = s.get(DiagnosisJob, job_id)
        if job is not None:
            retryable = fail_job(s, job, f"{type(exc).__name__}: {exc}")
            s.commit()
            log.info("job %s failed (retryable=%s attempts=%d)",
                     job_id, retryable, job.attempts)
        s.close()
        return True
    s.close()
    return True


# helpers that read small facts without holding long sessions ---------------

def _incident_type_value(incident_id) -> str:
    maker = _get_maker()
    s = maker()
    inc = s.get(Incident, incident_id)
    val = inc.type.value if inc and inc.type else ""
    s.close()
    return val


def _incident_summary(incident_id) -> str:
    maker = _get_maker()
    s = maker()
    inc = s.get(Incident, incident_id)
    val = inc.summary if inc else ""
    s.close()
    return val


def _evidence_for(incident_id, maker) -> list[dict]:
    s = maker()
    inc = s.get(Incident, incident_id)
    ev = _gather_evidence(s, inc) if inc else []
    s.close()
    return ev


_maker: sessionmaker | None = None


def _get_maker() -> sessionmaker:
    global _maker
    if _maker is None:
        _maker = sessionmaker(bind=get_engine(), expire_on_commit=False)
    return _maker


def run() -> None:
    settings = get_settings()
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    init_db()
    maker = sessionmaker(bind=get_engine(), expire_on_commit=False)
    log.info("worker %s started (provider=%s model=%s timeout=%ds)",
             settings.worker_id, settings.ai_provider, settings.ollama_model,
             settings.ai_timeout_seconds)
    while _running:
        try:
            claimed = process_next_job(maker, settings.worker_id)
            if not claimed:
                time.sleep(settings.worker_poll_seconds)
        except Exception:  # noqa: BLE001 — the loop must survive anything
            log.exception("worker loop error")
            time.sleep(2)


if __name__ == "__main__":
    run()
