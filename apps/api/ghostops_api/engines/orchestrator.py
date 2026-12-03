"""Ingestion orchestrator: agent report → host/service state → incidents →
diagnosis. This is where GhostWatch, GhostBrain and the audit/SSE layers meet.
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import events
from ..config import get_settings
from ..models import (
    Agent,
    Evidence,
    HealthCheck,
    Host,
    HostStatus,
    Incident,
    IncidentState,
    IncidentType,
    Metric,
    Service,
    ServiceKind,
    ServiceState,
)
from .diagnosis import rule_diagnosis
from .queue import enqueue_ai_diagnosis
from .monitoring import (
    SignalState,
    classify_service_state,
    crossed_failure_threshold,
    crossed_recovery_threshold,
    evaluate_metric_limits,
    incident_type_for_service,
    update_signal,
)

log = logging.getLogger("ghostops.orchestrator")

# In-memory streaks: (org_id, subject_id, signal) -> SignalState
_streaks: dict[tuple, SignalState] = {}


def _streak(key: tuple) -> SignalState:
    if key not in _streaks:
        _streaks[key] = SignalState()
    return _streaks[key]


def _streak_reset(key: tuple) -> None:
    _streaks.pop(key, None)


def _ts(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def process_report(session: Session, agent: Agent, report: dict) -> dict:
    """Process one agent heartbeat/report. Returns summary of side effects."""
    settings = get_settings()
    org_id = agent.org_id
    now = datetime.now(timezone.utc)
    created_incidents: list[str] = []
    resolved_incidents: list[str] = []

    agent.last_heartbeat = now
    if report.get("agent_version"):
        agent.version = report["agent_version"]

    host = session.scalar(
        select(Host).where(Host.org_id == org_id, Host.agent_id == agent.id)
    )
    if host is None:
        host = Host(org_id=org_id, agent_id=agent.id, hostname=report.get("hostname", agent.name))
        session.add(host)
        session.flush()
    host.hostname = report.get("hostname", host.hostname)
    host.os_info = report.get("os", host.os_info)
    host.status = HostStatus.online
    host.cpu_percent = report.get("cpu_percent", host.cpu_percent)
    host.mem_percent = report.get("mem_percent", host.mem_percent)
    host.disk_percent = report.get("disk_percent", host.disk_percent)
    host.cpu_count = report.get("cpu_count", host.cpu_count)
    host.telemetry_psutil = bool(report.get("psutil_available", True))
    host.telemetry_docker = bool(report.get("docker_available", True))
    host.boot_time = _ts(report.get("boot_time")) or host.boot_time
    session.add(Metric(
        host_id=host.id,
        cpu_percent=host.cpu_percent,
        mem_percent=host.mem_percent,
        disk_percent=host.disk_percent,
        net_bytes_sent=int(report.get("net", {}).get("bytes_sent", 0)),
        net_bytes_recv=int(report.get("net", {}).get("bytes_recv", 0)),
    ))

    thresholds = {
        "cpu": settings.cpu_threshold,
        "mem": settings.mem_threshold,
        "disk": settings.disk_threshold,
    }
    # Host resource signals
    for kind, value in (("high_cpu", host.cpu_percent),
                         ("high_memory", host.mem_percent),
                         ("high_disk", host.disk_percent)):
        limit = thresholds["cpu" if kind == "high_cpu" else "mem" if kind == "high_memory" else "disk"]
        st = _streak((org_id, host.id, kind))
        update_signal(st, failing=value >= limit)
        itype = IncidentType(kind)
        active = _active_incident(session, org_id, host_id=host.id, itype=itype)
        if crossed_failure_threshold(st, _thresholds_cfg()) and active is None and not _in_cooldown(session, org_id, host, itype):
            inc = Incident(org_id=org_id, host_id=host.id, type=itype,
                           summary=f"{host.hostname}: {kind} at {value:.1f}%")
            session.add(inc)
            session.flush()
            created_incidents.append(str(inc.id))
            _diagnose(session, inc, host=host)
            _publish(org_id, "incident.opened", inc)
        elif crossed_recovery_threshold(st, _thresholds_cfg()) and active is not None:
            _resolve(session, active)
            resolved_incidents.append(str(active.id))
            _publish(org_id, "incident.resolved", active)

    # Container / endpoint services
    for c in report.get("containers", []):
        svc = _upsert_service(session, org_id, host, c["name"], ServiceKind.docker_container)
        _process_service(session, org_id, host, svc, c, created_incidents, resolved_incidents)

    for h in report.get("http_checks", []):
        key = h["url"]
        svc = _upsert_service(session, org_id, host, key, ServiceKind.http_endpoint, key)
        _process_service(session, org_id, host, svc, {"name": key, "http": h},
                         created_incidents, resolved_incidents)

    return {"incidents_opened": created_incidents, "incidents_resolved": resolved_incidents}


def _thresholds_cfg():
    from .monitoring import Thresholds
    s = get_settings()
    return Thresholds(
        cpu=s.cpu_threshold, mem=s.mem_threshold, disk=s.disk_threshold,
        consecutive_failures=s.consecutive_failures,
        consecutive_recoveries=s.consecutive_recoveries,
        cooldown_seconds=s.incident_cooldown_seconds,
    )


def _upsert_service(session, org_id, host, name, kind, service_key=None):
    svc = session.scalar(select(Service).where(
        Service.org_id == org_id,
        Service.kind == kind,
        Service.service_key == (service_key or name),
    ))
    if svc is None:
        svc = Service(org_id=org_id, host_id=host.id, name=name, kind=kind,
                     service_key=service_key or name)
        session.add(svc)
        session.flush()
    return svc


def _process_service(session, org_id, host, svc: Service, data: dict,
                     created: list, resolved: list) -> None:
    settings = get_settings()
    http = data.get("http")
    running = data.get("running")

    old_state = svc.state
    svc.restart_count = int(data.get("restart_count", svc.restart_count))
    svc.cpu_percent = data.get("cpu_percent")
    svc.telemetry_state = "reported" if data.get("telemetry_state") != "unavailable" else "unavailable"
    if http is not None:
        svc.http_ok = http.get("ok")
        svc.http_latency_ms = http.get("latency_ms")
        session.add(HealthCheck(
            service_id=svc.id, ok=bool(http.get("ok")),
            status_code=http.get("status"), latency_ms=http.get("latency_ms"),
            error=None if http.get("ok") else str(http.get("error", ""))[:500],
        ))
    svc.last_check = datetime.now(timezone.utc)

    failing = (running is False) or (http is not None and not http.get("ok", True))
    st = _streak((org_id, svc.id, "service"))
    update_signal(st, failing)
    svc.state = classify_service_state(running, svc.http_ok)
    if svc.state != old_state:
        _publish(svc.org_id, "service.state", svc)

    active = _active_incident_for_service(session, svc)
    if crossed_failure_threshold(st, _thresholds_cfg()) and active is None:
        itype = incident_type_for_service(svc, running, svc.http_ok)
        if not _in_cooldown(session, org_id, svc, itype):
            inc = Incident(
                org_id=org_id, service_id=svc.id, host_id=host.id, type=itype,
                summary=f"{svc.name}: {_summary_for(itype, running, svc.http_ok)}",
            )
            session.add(inc)
            session.flush()
            created.append(str(inc.id))
            _collect_evidence(session, inc, svc, data)
            _diagnose(session, inc, service=svc)
            _publish(org_id, "incident.opened", inc)
        else:
            if active is not None:
                pass  # handled below
    if crossed_recovery_threshold(st, _thresholds_cfg()) and active is not None:
        _resolve(session, active)
        resolved.append(str(active.id))
        _publish(org_id, "incident.resolved", active)
        _streak_reset((org_id, svc.id, "service"))


def _summary_for(itype, running, http_ok) -> str:
    if running is False:
        return "container is stopped"
    if http_ok is False:
        return "container running, HTTP health failing"
    return itype.value


def _collect_evidence(session, incident: Incident, svc: Service, data: dict) -> None:
    evidence = [
        ("container_state", f"running={data.get('running')} restarts={data.get('restart_count')}"),
        ("service_ref", str(svc.id)),
    ]
    if data.get("http"):
        evidence.append(("health_check",
                         f"ok={data['http'].get('ok')} status={data['http'].get('status')} "
                         f"latency={data['http'].get('latency_ms')}ms"))
    for line in data.get("logs", [])[:50]:
        evidence.append(("log", str(line)[:500]))
    for etype, obs in evidence:
        session.add(Evidence(incident_id=incident.id, type=etype, observation=obs))


def _diagnose(session, incident: Incident, host=None, service=None) -> None:
    """Synchronous, fast: rule-based provisional diagnosis + AI enrichment
    ENQUEUED (never run inline). The heartbeat path must never block on AI."""
    evidence = [
        {"type": e.type, "observation": e.observation}
        for e in session.scalars(
            select(Evidence).where(Evidence.incident_id == incident.id)
        ).all()
    ]
    if host is not None:
        evidence.append({"type": "host_ref", "name": host.hostname})
        evidence.append({"type": "metric",
                         "observation": f"cpu={host.cpu_percent:.1f}% mem={host.mem_percent:.1f}% "
                                        f"disk={host.disk_percent:.1f}%"})
    if service is not None:
        recent = session.scalars(
            select(HealthCheck).where(HealthCheck.service_id == service.id)
            .order_by(HealthCheck.ts.desc()).limit(10)
        ).all()
        for h in reversed(recent):
            evidence.append({"type": "health_check",
                             "observation": f"ok={h.ok} status={h.status_code} latency={h.latency_ms}ms"})
        evidence.append({"type": "service_ref", "observation": str(service.id),
                         "target_id": str(service.id), "name": service.name})
    try:
        rule_diagnosis(incident, evidence, session, provisional=True)
        incident.state = IncidentState.diagnosed
        # Always enqueue: the queue is durable. The worker skips with a
        # recorded reason when no AI provider is configured, and jobs
        # process when one becomes available.
        enqueue_ai_diagnosis(session, incident, evidence)
    except Exception:  # noqa: BLE001 — diagnosis failure must not break monitoring
        log.exception("diagnosis failed for incident %s", incident.id)
    _publish(incident.org_id, "diagnosis.created", incident)


def _active_incident_for_service(session, svc: Service) -> Incident | None:
    return session.scalar(
        select(Incident).where(
            Incident.org_id == svc.org_id,
            Incident.service_id == svc.id,
            Incident.state.in_([IncidentState.open, IncidentState.diagnosed,
                                IncidentState.recovering, IncidentState.escalated]),
        ).order_by(Incident.detected_at.desc())
    )


def _active_incident(session, org_id, host_id, itype) -> Incident | None:
    return session.scalar(
        select(Incident).where(
            Incident.org_id == org_id,
            Incident.host_id == host_id,
            Incident.type == itype,
            Incident.state != IncidentState.resolved,
        ).order_by(Incident.detected_at.desc())
    )


def _in_cooldown(session, org_id, subject, itype) -> bool:
    """A recently-resolved incident for the same subject+type means cooldown."""
    cooldown = timedelta(seconds=get_settings().incident_cooldown_seconds)
    since = datetime.now(timezone.utc) - cooldown
    q = select(Incident).where(
        Incident.org_id == org_id,
        Incident.resolved_at.is_not(None),
        Incident.resolved_at >= since,
    )
    if hasattr(subject, "service_key"):
        q = q.where(Incident.service_id == subject.id)
    else:
        q = q.where(Incident.host_id == subject.id, Incident.type == itype)
    return session.scalar(q) is not None


def _resolve(session: Session, incident: Incident) -> None:
    """Mark resolved with attribution: automated iff a recovery action for
    this incident reached succeeded, else manual restoration."""
    incident.resolved_at = datetime.now(timezone.utc)
    incident.state = IncidentState.resolved
    from ..models import RecoveryAction, RecoveryState
    succeeded = session.scalar(
        select(RecoveryAction).where(
            RecoveryAction.incident_id == incident.id,
            RecoveryAction.state == RecoveryState.succeeded,
        )
    )
    if succeeded is not None:
        incident.resolution_mode = "automated"
        incident.resolved_by = str(succeeded.id)
    else:
        incident.resolution_mode = "manual"
        incident.resolved_by = "manual"


def _publish(org_id, kind, obj) -> None:
    events.publish(str(org_id), {
        "type": kind,
        "at": datetime.now(timezone.utc).isoformat(),
        "payload": {"id": str(obj.id), "summary": getattr(obj, "summary", ""),
                    "state": getattr(getattr(obj, "state", None), "value", None) or getattr(obj, "state", None)},
    })
