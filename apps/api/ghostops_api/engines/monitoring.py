"""Monitoring engine: threshold evaluation, consecutive-failure logic,
incident deduplication and cooldown handling.

The evaluation functions are pure (data in, verdicts out) so they can be
property-tested with Hypothesis.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from ..models import (
    HealthCheck,
    Host,
    HostStatus,
    Incident,
    IncidentType,
    Service,
    ServiceKind,
    ServiceState,
)


@dataclass
class Thresholds:
    cpu: float = 90.0
    mem: float = 90.0
    disk: float = 90.0
    consecutive_failures: int = 3
    consecutive_recoveries: int = 3
    cooldown_seconds: int = 300


@dataclass
class SignalState:
    """Mutable per-service failure/recovery counters."""
    fail_streak: int = 0
    ok_streak: int = 0
    @classmethod
    def fresh(cls) -> "SignalState":
        return cls()


def evaluate_metric_limits(cpu: float, mem: float, disk: float, t: Thresholds):
    """Return the set of resource incidents triggered by a single sample."""
    triggered: list[IncidentType] = []
    if cpu >= t.cpu:
        triggered.append(IncidentType.high_cpu)
    if mem >= t.mem:
        triggered.append(IncidentType.high_memory)
    if disk >= t.disk:
        triggered.append(IncidentType.high_disk)
    return triggered


def update_signal(st: SignalState, failing: bool) -> SignalState:
    """Update consecutive-failure/recovery streaks. The caller applies
    crossed_failure_threshold / crossed_recovery_threshold to decide outcomes."""
    if failing:
        st.fail_streak += 1
        st.ok_streak = 0
    else:
        st.ok_streak += 1
        st.fail_streak = 0
    return st


def crossed_failure_threshold(st: SignalState, t: Thresholds) -> bool:
    return st.fail_streak == t.consecutive_failures  # fires once per streak


def crossed_recovery_threshold(st: SignalState, t: Thresholds) -> bool:
    return st.ok_streak == t.consecutive_recoveries


def service_failure(incident_type: IncidentType, service: Service, st: SignalState,
                     t: Thresholds, active: Incident | None,
                     in_cooldown: bool) -> str:
    """Decide what to do with a failing signal. Returns:
    'open' | 'reopen' | 'none'."""
    if not crossed_failure_threshold(st, t):
        return "none"
    if active is not None and active.state != "resolved":
        return "none"  # dedup: incident already active for (service, type)
    if in_cooldown:
        return "reopen"
    return "open"


def classify_service_state(running: bool | None, http_ok: bool | None) -> ServiceState:
    """Container running vs application healthy — the Scenario 2 distinction."""
    if running is False:
        return ServiceState.offline
    if running is True and http_ok is False:
        return ServiceState.critical  # running container, failing app
    if running is None and http_ok is False:
        return ServiceState.critical
    if http_ok is True or running is True:
        return ServiceState.healthy
    return ServiceState.degraded


def incident_type_for_service(service: Service, running: bool | None, http_ok: bool | None) -> IncidentType:
    if service.kind == ServiceKind.docker_container and running is False:
        return IncidentType.container_stopped
    if http_ok is False:
        if service.kind == ServiceKind.http_endpoint:
            return IncidentType.endpoint_unreachable
        return IncidentType.application_unhealthy
    raise ValueError("no incident to classify")
