"""Demo bootstrap: create default org, admin user, and an enrollment token that
the GhostAgent picks up. Only runs when GHOSTOPS_BOOTSTRAP=1 (demo/CI)."""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from .models import EnrollmentToken, Membership, Organization, Role, User
from .security import hash_password, new_enrollment_token
from .db import get_engine, get_session


def run_bootstrap() -> None:
    import uuid
    gen = next(get_session())
    existing = gen.scalar(select(User).limit(1))
    if existing is not None:
        # ensure an enrollment token exists for the demo agent
        org = gen.scalar(select(Organization).limit(1))
        if gen.scalar(select(EnrollmentToken).where(EnrollmentToken.used_at.is_(None))) is None:
            _issue_token(gen, org.id)
        gen.close()
        return

    org = Organization(name="GhostOps Demo", slug="default")
    gen.add(org)
    gen.flush()
    admin = User(
        email=os.environ.get("GHOSTOPS_DEMO_EMAIL", "ghost@ghostops.local"),
        password_hash=hash_password(
            os.environ.get("GHOSTOPS_DEMO_PASSWORD", "ghostops-demo-2026")),
        name="Ghost Admin",
    )
    gen.add(admin)
    gen.flush()
    gen.add(Membership(user_id=admin.id, org_id=org.id, role=Role.admin))
    gen.commit()

    token = _issue_token(gen, org.id)
    _write_token_for_agent(token)
    gen.close()


def _issue_token(session, org_id) -> str:
    plaintext, token_hash = new_enrollment_token()
    session.add(EnrollmentToken(
        org_id=org_id, token_hash=token_hash,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
    ))
    session.commit()
    return plaintext


def _write_token_for_agent(token: str) -> None:
    path = os.environ.get("GHOSTOPS_ENROLLMENT_OUT", "/data/enrollment-token")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(token)
        print(f"[bootstrap] enrollment token written to {path}")
    except OSError as exc:
        print(f"[bootstrap] could not write enrollment token: {exc}")
