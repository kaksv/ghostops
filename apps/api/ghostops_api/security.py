"""Authentication, RBAC and org-scoping utilities.

Trust model: JWTs for users, hashed bearer tokens for agents.
Agent tokens are stored only as SHA-256 hashes; the plaintext is shown once at enrollment.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_session
from .models import Agent, EnrollmentToken, Membership, Organization, Role, User

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def new_enrollment_token() -> tuple[str, str]:
    """Returns (plaintext, hash). Plaintext is shown once."""
    plaintext = "got_" + secrets.token_urlsafe(32)
    return plaintext, sha256(plaintext)


def new_agent_token() -> tuple[str, str]:
    plaintext = "gat_" + secrets.token_urlsafe(32)
    return plaintext, sha256(plaintext)


def create_access_token(user_id: str, org_id: str, role: str) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "org": org_id,
        "role": role,
        "iat": now,
        "exp": now + timedelta(seconds=settings.access_token_ttl_seconds),
        "type": "access",
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_refresh_token(user_id: str) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "iat": now,
        "exp": now + timedelta(seconds=settings.refresh_token_ttl_seconds),
        "type": "refresh",
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str, expected_type: str = "access") -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
        )
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token") from exc
    if payload.get("type") != expected_type:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token type")
    return payload


class AuthContext:
    def __init__(self, user: User, org: Organization, role: Role):
        self.user = user
        self.org = org
        self.role = role


def _auth_context(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: Annotated[Session, Depends(get_session)],
) -> AuthContext:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    payload = decode_token(creds.credentials)
    user = session.get(User, payload["sub"])
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    membership = session.scalar(
        select(Membership).where(Membership.user_id == user.id, Membership.org_id == payload["org"])
    )
    if membership is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No membership in organization")
    org = session.get(Organization, payload["org"])
    if org is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Organization not found")
    return AuthContext(user, org, membership.role)


CurrentAuth = Annotated[AuthContext, Depends(_auth_context)]


def require_roles(*roles: Role):
    def checker(auth: CurrentAuth) -> AuthContext:
        if auth.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient role")
        return auth

    return Depends(checker)


AdminOnly = Annotated[AuthContext, require_roles(Role.admin)]
OperatorOrAdmin = Annotated[AuthContext, require_roles(Role.admin, Role.operator)]


def authenticate_agent(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: Annotated[Session, Depends(get_session)],
) -> Agent:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Agent token required")
    agent = session.scalar(select(Agent).where(Agent.token_hash == sha256(creds.credentials)))
    if agent is None or agent.revoked:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid agent token")
    return agent


CurrentAgent = Annotated[Agent, Depends(authenticate_agent)]


def consume_enrollment_token(session: Session, plaintext: str) -> EnrollmentToken | None:
    """Atomically mark an enrollment token used. Returns None if invalid/expired/used."""
    token = session.scalar(
        select(EnrollmentToken).where(EnrollmentToken.token_hash == sha256(plaintext))
    )
    if token is None or token.used_at is not None:
        return None
    if token.expires_at < datetime.now(timezone.utc):
        return None
    token.used_at = datetime.now(timezone.utc)
    return token
