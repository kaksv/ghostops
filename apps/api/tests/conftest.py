import os
import uuid

os.environ.setdefault("GHOSTOPS_DATABASE_URL", "sqlite:////tmp/ghostops-test.db")
os.environ.setdefault("GHOSTOPS_AI_PROVIDER", "none")

import pytest
from sqlalchemy.orm import sessionmaker

from ghostops_api import db as database
from ghostops_api.models import (
    Organization,
    RecoveryMode,
    Service,
    ServiceKind,
)


@pytest.fixture()
def session():
    database.init_db()
    maker = sessionmaker(bind=database.get_engine(), expire_on_commit=False)
    s = maker()
    org = Organization(name="Test Org", slug="test", recovery_mode=RecoveryMode.approval_required)
    s.add(org)
    s.commit()
    yield s, org
    s.rollback()
    for table in reversed(database.Base.metadata.sorted_tables):
        s.execute(table.delete())
    s.commit()
    s.close()


@pytest.fixture()
def make_service(session):
    def _make(org_id, name="demo-api", kind=ServiceKind.docker_container, key="demo-api"):
        svc = Service(org_id=org_id, name=name, kind=kind, service_key=key)
        session[0].add(svc)
        session[0].commit()
        return svc
    return _make
