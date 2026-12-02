from fastapi import APIRouter, Depends
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from ...db import get_session
from ... import events
from ...models import EnrollmentToken, Organization, RecoveryMode
from ...security import AdminOnly, CurrentAuth, new_enrollment_token
from datetime import datetime, timedelta, timezone

router = APIRouter(prefix="/org", tags=["org"])


class RecoveryModeRequest(BaseModel):
    recovery_mode: RecoveryMode


class EnrollmentResponse(BaseModel):
    token: str
    expires_at: str


@router.get("")
def get_org(auth: CurrentAuth):
    return {"id": str(auth.org.id), "name": auth.org.name,
            "recovery_mode": auth.org.recovery_mode.value}


@router.put("/recovery-mode", response_model=RecoveryModeRequest)
def set_recovery_mode(body: RecoveryModeRequest, auth: AdminOnly,
                      session: Session = Depends(get_session)):
    auth.org.recovery_mode = body.recovery_mode
    session.commit()
    return body


@router.post("/enrollment-tokens", response_model=EnrollmentResponse)
def create_enrollment_token(auth: AdminOnly, session: Session = Depends(get_session)):
    plaintext, token_hash = new_enrollment_token()
    expires = datetime.now(timezone.utc) + timedelta(hours=1)
    session.add(EnrollmentToken(org_id=auth.org.id, token_hash=token_hash, expires_at=expires))
    session.commit()
    return EnrollmentResponse(token=plaintext, expires_at=expires.isoformat())
