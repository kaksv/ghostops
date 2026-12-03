import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def gen_uuid() -> uuid.UUID:
    return uuid.uuid4()


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class Role(str, enum.Enum):
    admin = "admin"
    operator = "operator"
    viewer = "viewer"


class RecoveryMode(str, enum.Enum):
    observe_only = "observe_only"
    approval_required = "approval_required"
    controlled_autopilot = "controlled_autopilot"


class HostStatus(str, enum.Enum):
    online = "online"
    offline = "offline"


class ServiceKind(str, enum.Enum):
    docker_container = "docker_container"
    http_endpoint = "http_endpoint"
    system_service = "system_service"


class ServiceState(str, enum.Enum):
    healthy = "healthy"
    degraded = "degraded"
    critical = "critical"
    offline = "offline"
    recovering = "recovering"


class IncidentType(str, enum.Enum):
    container_stopped = "container_stopped"
    container_crash_loop = "container_crash_loop"
    application_unhealthy = "application_unhealthy"
    endpoint_unreachable = "endpoint_unreachable"
    high_cpu = "high_cpu"
    high_memory = "high_memory"
    high_disk = "high_disk"
    host_offline = "host_offline"


class IncidentState(str, enum.Enum):
    open = "open"
    diagnosed = "diagnosed"
    recovering = "recovering"
    resolved = "resolved"
    escalated = "escalated"


class DiagnosisEngine(str, enum.Enum):
    ai_ollama = "ai_ollama"
    ai_openai = "ai_openai"
    rules = "rules"


class RecoveryState(str, enum.Enum):
    proposed = "proposed"
    pending_approval = "pending_approval"
    authorized = "authorized"
    rejected = "rejected"
    executing = "executing"
    verifying = "verifying"
    succeeded = "succeeded"
    failed = "failed"
    escalated = "escalated"


class ActionType(str, enum.Enum):
    restart_container = "restart_container"
    start_container = "start_container"
    run_health_check = "run_health_check"
    collect_evidence = "collect_evidence"
    # P1, disabled in MVP:
    restart_service = "restart_service"
    validate_nginx = "validate_nginx"


ALLOWED_ACTION_TYPES_MVP = {
    ActionType.restart_container,
    ActionType.start_container,
    ActionType.run_health_check,
    ActionType.collect_evidence,
}


class Organization(Base, TimestampMixin):
    __tablename__ = "organizations"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    name: Mapped[str] = mapped_column(String(200))
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    recovery_mode: Mapped[str] = mapped_column(
        Enum(RecoveryMode), default=RecoveryMode.approval_required
    )


class User(Base, TimestampMixin):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    name: Mapped[str] = mapped_column(String(200), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Membership(Base, TimestampMixin):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("user_id", "org_id"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    role: Mapped[Role] = mapped_column(Enum(Role), default=Role.viewer)


class EnrollmentToken(Base, TimestampMixin):
    __tablename__ = "enrollment_tokens"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Agent(Base, TimestampMixin):
    __tablename__ = "agents"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    token_hash: Mapped[str] = mapped_column(String(128), unique=True)
    version: Mapped[str] = mapped_column(String(50), default="")
    hostname: Mapped[str] = mapped_column(String(255), default="")
    last_heartbeat: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_interval: Mapped[int] = mapped_column(Integer, default=10)  # seconds
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class Host(Base, TimestampMixin):
    __tablename__ = "hosts"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    agent_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agents.id"), index=True)
    hostname: Mapped[str] = mapped_column(String(255))
    os_info: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[HostStatus] = mapped_column(Enum(HostStatus), default=HostStatus.online)
    boot_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cpu_percent: Mapped[float] = mapped_column(Float, default=0.0)
    mem_percent: Mapped[float] = mapped_column(Float, default=0.0)
    disk_percent: Mapped[float] = mapped_column(Float, default=0.0)
    # V2 additions
    cpu_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    telemetry_psutil: Mapped[bool] = mapped_column(Boolean, default=True)
    telemetry_docker: Mapped[bool] = mapped_column(Boolean, default=True)


class Service(Base, TimestampMixin):
    __tablename__ = "services"
    __table_args__ = (UniqueConstraint("org_id", "service_key", "kind"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    host_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("hosts.id"), index=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[ServiceKind] = mapped_column(Enum(ServiceKind))
    service_key: Mapped[str] = mapped_column(String(255))  # container name or URL
    state: Mapped[ServiceState] = mapped_column(Enum(ServiceState), default=ServiceState.healthy)
    restart_count: Mapped[int] = mapped_column(Integer, default=0)
    last_check: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    http_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    http_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    # V2 additions
    cpu_percent: Mapped[float | None] = mapped_column(Float, nullable=True)  # per-container
    telemetry_state: Mapped[str | None] = mapped_column(String(20), nullable=True)  # reported | unavailable


class Metric(Base):
    __tablename__ = "metrics"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    host_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("hosts.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    cpu_percent: Mapped[float]
    mem_percent: Mapped[float]
    disk_percent: Mapped[float]
    net_bytes_sent: Mapped[int] = mapped_column(Integer, default=0)
    net_bytes_recv: Mapped[int] = mapped_column(Integer, default=0)


Index("ix_metrics_host_ts", Metric.host_id, Metric.ts)


class HealthCheck(Base):
    __tablename__ = "health_checks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    service_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("services.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ok: Mapped[bool]
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class Incident(Base, TimestampMixin):
    __tablename__ = "incidents"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    service_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("services.id"), index=True)
    host_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("hosts.id"), index=True)
    type: Mapped[IncidentType]
    state: Mapped[IncidentState] = mapped_column(Enum(IncidentState), default=IncidentState.open)
    summary: Mapped[str] = mapped_column(Text, default="")
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reopenings: Mapped[int] = mapped_column(Integer, default=0)
    # V2 additions
    resolution_mode: Mapped[str | None] = mapped_column(String(20), nullable=True)  # automated | manual
    resolved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)


Index("ix_incidents_org_state", Incident.org_id, Incident.state)


class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    type: Mapped[str] = mapped_column(String(50))  # container_state | health_check | log | metric | restart_history
    observation: Mapped[str] = mapped_column(Text)


class Diagnosis(Base, TimestampMixin):
    __tablename__ = "diagnoses"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id"), index=True)
    engine: Mapped[DiagnosisEngine]
    model_name: Mapped[str] = mapped_column(String(100), default="")
    summary: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(20))  # critical | high | medium | low
    probable_root_cause: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    evidence: Mapped[list] = mapped_column(JSON, default=list)
    alternative_causes: Mapped[list] = mapped_column(JSON, default=list)
    recommended_actions: Mapped[list] = mapped_column(JSON, default=list)
    verification_steps: Mapped[list] = mapped_column(JSON, default=list)
    raw_output: Mapped[str | None] = mapped_column(Text, nullable=True)  # for audit of AI output
    # V2 additions
    provisional: Mapped[bool] = mapped_column(Boolean, default=False)  # rule-based placeholder
    fallback_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    inference_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)


class RecoveryAction(Base, TimestampMixin):
    __tablename__ = "recovery_actions"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id"), index=True)
    diagnosis_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("diagnoses.id"), nullable=True)
    action_type: Mapped[ActionType]
    target_service_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("services.id"))
    state: Mapped[RecoveryState] = mapped_column(Enum(RecoveryState), default=RecoveryState.proposed)
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    risk_level: Mapped[str] = mapped_column(String(20), default="low")
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=True)
    proposed_by: Mapped[str | None] = mapped_column(String(50), default="diagnosis_engine")
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)


class RecoveryExecution(Base, TimestampMixin):
    __tablename__ = "recovery_executions"
    __table_args__ = (UniqueConstraint("action_id", "attempt"),)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    action_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("recovery_actions.id"), index=True)
    attempt: Mapped[int]
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
    agent_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("agents.id"))
    dispatched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    exit_status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    output: Mapped[str | None] = mapped_column(Text, nullable=True)
    timed_out: Mapped[bool] = mapped_column(Boolean, default=False)


class VerificationResult(Base, TimestampMixin):
    __tablename__ = "verification_results"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    action_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("recovery_actions.id"), index=True)
    verified: Mapped[bool]
    checks: Mapped[list] = mapped_column(JSON, default=list)
    detail: Mapped[str] = mapped_column(Text, default="")
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Policy(Base, TimestampMixin):
    __tablename__ = "policies"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    key: Mapped[str] = mapped_column(String(100))
    value: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (UniqueConstraint("org_id", "key"),)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    actor: Mapped[str] = mapped_column(String(100))  # user:<id> | agent:<id> | system
    action: Mapped[str] = mapped_column(String(100))
    target: Mapped[str | None] = mapped_column(String(255), nullable=True)
    before_state: Mapped[str | None] = mapped_column(String(50), nullable=True)
    after_state: Mapped[str | None] = mapped_column(String(50), nullable=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)


class ChaosExperiment(Base, TimestampMixin):
    __tablename__ = "chaos_experiments"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    scenario: Mapped[str] = mapped_column(String(50))
    target_resource: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(30), default="running")  # running | completed | failed | rejected
    result: Mapped[dict] = mapped_column(JSON, default=dict)


class JobStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    succeeded = "succeeded"
    failed = "failed"
    skipped = "skipped"


class DiagnosisJob(Base, TimestampMixin):
    """Durable AI enrichment queue. One pending job per incident at a time.
    Claimed atomically with SELECT ... FOR UPDATE SKIP LOCKED; leases make
    crashed workers recoverable."""
    __tablename__ = "diagnosis_jobs"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    incident_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("incidents.id"), index=True)
    status: Mapped[JobStatus] = mapped_column(Enum(JobStatus), default=JobStatus.pending, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    claimed_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_snapshot: Mapped[list] = mapped_column(JSON, default=list)
    # Result attribution (real model/engine, actual durations)
    engine: Mapped[str | None] = mapped_column(String(30), nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    inference_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fallback_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)


Index("ix_dj_claim", DiagnosisJob.status, DiagnosisJob.created_at)
