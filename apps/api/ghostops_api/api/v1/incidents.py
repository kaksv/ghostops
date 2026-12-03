from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db import get_session
from ...models import (
    Diagnosis,
    DiagnosisJob,
    Evidence,
    Incident,
    IncidentState,
    RecoveryAction,
)
from ...security import CurrentAuth

router = APIRouter(prefix="/incidents", tags=["incidents"])


def _serialize(inc: Incident, diag, evidence, actions, job=None) -> dict:
    ai_status = None
    if job is not None:
        ai_status = {
            "status": job.status.value if hasattr(job.status, "value") else job.status,
            "model": job.model,
            "engine": job.engine,
            "inference_ms": job.inference_ms,
            "fallback_reason": job.fallback_reason,
            "attempts": job.attempts,
            "max_attempts": job.max_attempts,
            "error": job.error,
        }
    return {
        "id": str(inc.id),
        "type": inc.type.value if inc.type else None,
        "state": inc.state.value,
        "summary": inc.summary,
        "severity": diag.severity if diag else None,
        "detected_at": inc.detected_at.isoformat(),
        "resolved_at": inc.resolved_at.isoformat() if inc.resolved_at else None,
        "resolution_mode": inc.resolution_mode,
        "resolved_by": inc.resolved_by,
        "service_id": str(inc.service_id) if inc.service_id else None,
        "host_id": str(inc.host_id) if inc.host_id else None,
        "ai_status": ai_status,
        "diagnosis": {
            "id": str(diag.id),
            "engine": diag.engine.value,
            "model": diag.model_name,
            "provisional": bool(diag.provisional),
            "fallback_reason": diag.fallback_reason,
            "inference_ms": diag.inference_ms,
            "summary": diag.summary,
            "severity": diag.severity,
            "probable_root_cause": diag.probable_root_cause,
            "confidence": diag.confidence,
            "evidence": diag.evidence,
            "alternative_causes": diag.alternative_causes,
            "recommended_actions": diag.recommended_actions,
            "verification_steps": diag.verification_steps,
        } if diag else None,
        "evidence": [{"type": e.type, "observation": e.observation, "ts": e.ts.isoformat()}
                     for e in evidence],
        "recovery_actions": [
            {"id": str(a.id), "action_type": a.action_type.value, "state": a.state.value,
             "risk_level": a.risk_level, "requires_approval": a.requires_approval}
            for a in actions
        ],
    }


@router.get("")
def list_incidents(auth: CurrentAuth, session: Session = Depends(get_session),
                   state: str | None = None, limit: int = 50, offset: int = 0):
    q = select(Incident).where(Incident.org_id == auth.org.id)
    if state:
        q = q.where(Incident.state == state)
    q = q.order_by(Incident.detected_at.desc()).limit(limit).offset(offset)
    rows = session.scalars(q).all()
    out = []
    for inc in rows:
        diag = session.scalar(
            select(Diagnosis).where(Diagnosis.incident_id == inc.id)
            .order_by(Diagnosis.created_at.desc())
        )
        evidence = session.scalars(
            select(Evidence).where(Evidence.incident_id == inc.id)
            .order_by(Evidence.ts.desc()).limit(50)
        ).all()
        actions = session.scalars(
            select(RecoveryAction).where(RecoveryAction.incident_id == inc.id)
        ).all()
        job = session.scalar(
            select(DiagnosisJob).where(DiagnosisJob.incident_id == inc.id)
            .order_by(DiagnosisJob.created_at.desc())
        )
        out.append(_serialize(inc, diag, evidence, actions, job))
    return out


@router.get("/{incident_id}")
def get_incident(incident_id: str, auth: CurrentAuth, session: Session = Depends(get_session)):
    from fastapi import HTTPException, status
    inc = session.get(Incident, incident_id)
    if inc is None or inc.org_id != auth.org.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    diag = session.scalar(
        select(Diagnosis).where(Diagnosis.incident_id == inc.id)
        .order_by(Diagnosis.created_at.desc())
    )
    evidence = session.scalars(
        select(Evidence).where(Evidence.incident_id == inc.id).order_by(Evidence.ts.desc())
    ).all()
    actions = session.scalars(
        select(RecoveryAction).where(RecoveryAction.incident_id == inc.id)
    ).all()
    job = session.scalar(
        select(DiagnosisJob).where(DiagnosisJob.incident_id == inc.id)
        .order_by(DiagnosisJob.created_at.desc())
    )
    return _serialize(inc, diag, evidence, actions, job)
