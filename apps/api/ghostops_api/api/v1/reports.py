from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db import get_session
from ...models import (
    Diagnosis,
    Evidence,
    Incident,
    RecoveryAction,
    RecoveryExecution,
    VerificationResult,
)
from ...security import CurrentAuth

router = APIRouter(prefix="/reports", tags=["reports"])


def _build_report(inc: Incident, diag, evidence, actions, execs, verifs) -> str:
    lines = [
        f"# Incident Report {inc.id}",
        "",
        f"- **Type:** {inc.type.value}",
        f"- **Summary:** {inc.summary}",
        f"- **Detected:** {inc.detected_at.isoformat()}",
        f"- **Resolved:** {inc.resolved_at.isoformat() if inc.resolved_at else 'not resolved'}",
        "",
    ]
    if diag:
        lines += [
            "## Diagnosis",
            f"- **Engine:** {diag.engine.value} ({diag.model_name})",
            f"- **Severity:** {diag.severity}",
            f"- **Probable root cause:** {diag.probable_root_cause}",
            f"- **Confidence:** {diag.confidence} (heuristic)",
            "",
        ]
    if evidence:
        lines += ["## Evidence", ""]
        for e in evidence:
            lines.append(f"- `[{e.type}]` {e.observation}")
        lines.append("")
    if actions:
        lines += ["## Recovery actions", ""]
        for a in actions:
            v = next((x for x in verifs if x.action_id == a.id), None)
            lines.append(
                f"- {a.action_type.value} → {a.state.value}"
                + (f" (verified: {v.verified}, {v.detail})" if v else "")
            )
        lines.append("")
    return "\n".join(lines)


@router.get("/{incident_id}.md", response_class=PlainTextResponse)
def markdown_report(incident_id: str, auth: CurrentAuth,
                    session: Session = Depends(get_session)):
    data = _collect(incident_id, auth, session)
    return _build_report(**data)


@router.get("/{incident_id}.json")
def json_report(incident_id: str, auth: CurrentAuth, session: Session = Depends(get_session)):
    d = _collect(incident_id, auth, session)
    return {
        "incident": {"id": str(d["inc"].id), "type": d["inc"].type.value,
                     "state": d["inc"].state.value, "summary": d["inc"].summary,
                     "detected_at": d["inc"].detected_at.isoformat(),
                     "resolved_at": d["inc"].resolved_at.isoformat() if d["inc"].resolved_at else None},
        "diagnosis": ({"engine": d["diag"].engine.value, "model": d["diag"].model_name,
                       "severity": d["diag"].severity,
                       "probable_root_cause": d["diag"].probable_root_cause,
                       "confidence": d["diag"].confidence,
                       "recommended_actions": d["diag"].recommended_actions}
                      if d["diag"] else None),
        "evidence": [{"type": e.type, "observation": e.observation} for e in d["evidence"]],
        "recovery": [{"action_type": a.action_type.value, "state": a.state.value,
                      "attempts": a.attempts} for a in d["actions"]],
    }


def _collect(incident_id: str, auth, session: Session):
    inc = session.get(Incident, incident_id)
    if inc is None or inc.org_id != auth.org.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    diag = session.scalar(
        select(Diagnosis).where(Diagnosis.incident_id == inc.id)
        .order_by(Diagnosis.created_at.desc())
    )
    evidence = session.scalars(
        select(Evidence).where(Evidence.incident_id == inc.id).order_by(Evidence.ts)
    ).all()
    actions = session.scalars(
        select(RecoveryAction).where(RecoveryAction.incident_id == inc.id)
    ).all()
    execs = []
    verifs = []
    for a in actions:
        execs += session.scalars(
            select(RecoveryExecution).where(RecoveryExecution.action_id == a.id)
        ).all()
        verifs += session.scalars(
            select(VerificationResult).where(VerificationResult.action_id == a.id)
        ).all()
    return {"inc": inc, "diag": diag, "evidence": evidence,
            "actions": actions, "execs": execs, "verifs": verifs}
