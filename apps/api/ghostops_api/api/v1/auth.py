from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...db import get_session
from ...models import Membership, Organization, Role, User
from ...security import (
    AuthContext,
    CurrentAuth,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from ..schemas import LoginRequest, RegisterRequest, TokenPair

router = APIRouter(prefix="/auth", tags=["auth"])


def issue_tokens(user: User, org_id: str, role: str) -> TokenPair:
    return TokenPair(
        access_token=create_access_token(str(user.id), org_id, role),
        refresh_token=create_refresh_token(str(user.id)),
    )


@router.post("/register", response_model=TokenPair, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, session: Session = Depends(get_session)):
    """First user bootstraps the default org as admin. After that, an admin
    token is required to register further users."""
    existing_count = session.scalar(select(func.count(User.id)))
    if existing_count:
        # bootstrap already happened; require an authenticated admin
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Registration is closed; ask an administrator")
    org = Organization(name="GhostOps Demo", slug="default")
    user = User(email=body.email, password_hash=hash_password(body.password), name=body.name)
    session.add_all([org, user])
    session.flush()
    session.add(Membership(user_id=user.id, org_id=org.id, role=Role.admin))
    session.commit()
    return issue_tokens(user, str(org.id), "admin")


@router.post("/login", response_model=TokenPair)
def login(body: LoginRequest, session: Session = Depends(get_session)):
    user = session.scalar(select(User).where(User.email == body.email))
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")
    membership = session.scalar(select(Membership).where(Membership.user_id == user.id))
    if membership is None or not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No active membership")
    return issue_tokens(user, str(membership.org_id), membership.role.value)


@router.post("/refresh", response_model=TokenPair)
def refresh(body: dict, session: Session = Depends(get_session)):
    token = body.get("refresh_token", "")
    payload = decode_token(token, expected_type="refresh")
    user = session.get(User, payload["sub"])
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token")
    membership = session.scalar(select(Membership).where(Membership.user_id == user.id))
    if membership is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No membership")
    return issue_tokens(user, str(membership.org_id), membership.role.value)


@router.get("/me")
def me(auth: CurrentAuth):
    return {
        "user": {"id": str(auth.user.id), "email": auth.user.email, "name": auth.user.name},
        "org": {"id": str(auth.org.id), "name": auth.org.name,
                "recovery_mode": auth.org.recovery_mode.value},
        "role": auth.role.value,
    }
