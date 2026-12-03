from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...db import get_session
from ...models import (
    Agent,
    Diagnosis,
    Evidence,
    HealthCheck,
    Host,
    Incident,
    Metric,
    RecoveryAction,
    RecoveryState,
    Service,
    ServiceState,
)
from ...security import CurrentAuth

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("")
def dashboard(auth: CurrentAuth, session: Session = Depends(get_session)):
    org = auth.org.id
    now = datetime.now(timezone.utc)

    hosts = session.scalars(select(Host).where(Host.org_id == org)).all()
    services = session.scalars(select(Service).where(Service.org_id == org)).all()
    incidents = session.scalars(select(Incident).where(Incident.org_id == org)).all()
    actions = session.scalars(select(RecoveryAction).where(RecoveryAction.org_id == org)).all()

    open_incidents = [i for i in incidents if i.state not in ("resolved",)]
    resolved_with_recovery = [
        i for i in incidents
        if i.resolved_at is not None
        and any(a.state == RecoveryState.succeeded for a in actions if a.incident_id == i.id)
    ]

    # MTTD: time from detection to diagnosis; MTTR: detection to resolved
    def mean(vals):
        return round(sum(vals) / len(vals), 1) if vals else None

    mttd, mttr = [], []
    for inc in incidents:
        diag = session.scalar(
            select(Diagnosis).where(Diagnosis.incident_id == inc.id)
            .order_by(Diagnosis.created_at.desc())
        )
        if diag:
            mttd.append((diag.created_at - inc.detected_at).total_seconds() / 60)
        if inc.resolved_at:
            mttr.append((inc.resolved_at - inc.detected_at).total_seconds() / 60)

    # CPU/mem trends (last 30 samples per host, averaged)
    trends = []
    for h in hosts:
        samples = session.scalars(
            select(Metric).where(Metric.host_id == h.id)
            .order_by(Metric.ts.desc()).limit(30)
        ).all()
        for m in reversed(samples):
            trends.append({"ts": m.ts.isoformat(), "cpu": m.cpu_percent,
                           "mem": m.mem_percent, "disk": m.disk_percent})

    return {
        "hosts_total": len(hosts),
        "hosts_online": sum(1 for h in hosts if h.status == "online"),
        "services_total": len(services),
        "services_healthy": sum(1 for s in services if s.state == ServiceState.healthy),
        "open_incidents": len(open_incidents),
        "incidents_total": len(incidents),
        "pending_approvals": sum(1 for a in actions if a.state == RecoveryState.pending_approval),
        "successful_recoveries": sum(1 for a in actions if a.state == RecoveryState.succeeded),
        "failed_recoveries": sum(1 for a in actions if a.state in (RecoveryState.failed, RecoveryState.escalated)),
        "mttd_minutes": mean(mttd),
        "mttr_minutes": mean(mttr),
        "trends": trends,
        "services": [
            {"id": str(s.id), "name": s.name, "kind": s.kind.value, "state": s.state.value,
             "http_ok": s.http_ok, "latency_ms": s.http_latency_ms,
             "restarts": s.restart_count}
            for s in services
        ],
        "hosts": [
            {"id": str(h.id), "hostname": h.hostname, "status": h.status.value,
             "cpu": h.cpu_percent, "mem": h.mem_percent, "disk": h.disk_percent,
             "os": h.os_info,
             "telemetry_psutil": h.telemetry_psutil,
             "telemetry_docker": h.telemetry_docker,
             "last_heartbeat": (
                 session.get(Agent, h.agent_id).last_heartbeat.isoformat()
                 if h.agent_id and session.get(Agent, h.agent_id) and
                    session.get(Agent, h.agent_id).last_heartbeat else None)}
            for h in hosts
        ],
    }
