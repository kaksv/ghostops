from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db import get_session
from ...models import AuditEvent
from ...security import CurrentAuth

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("")
def list_events(auth: CurrentAuth, session: Session = Depends(get_session),
                limit: int = 100, offset: int = 0):
    rows = session.scalars(
        select(AuditEvent).where(AuditEvent.org_id == auth.org.id)
        .order_by(AuditEvent.ts.desc()).limit(min(limit, 500)).offset(offset)
    ).all()
    return [
        {"id": str(r.id), "ts": r.ts.isoformat(), "actor": r.actor, "action": r.action,
         "target": r.target, "before_state": r.before_state, "after_state": r.after_state,
         "detail": r.detail}
        for r in rows
    ]
