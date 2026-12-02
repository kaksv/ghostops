import uuid

from hypothesis import given, settings as hsettings
from hypothesis import strategies as st

from ghostops_api.engines.monitoring import (
    Thresholds,
    SignalState,
    classify_service_state,
    crossed_failure_threshold,
    crossed_recovery_threshold,
    evaluate_metric_limits,
    incident_type_for_service,
    update_signal,
)
from ghostops_api.models import IncidentType, Service, ServiceKind, ServiceState


class FakeService(Service):
    def __init__(self, kind):
        self.kind = kind


def test_evaluate_metric_limits():
    t = Thresholds(cpu=90, mem=90, disk=90)
    assert evaluate_metric_limits(50, 60, 70, t) == []
    out = evaluate_metric_limits(95, 60, 70, t)
    assert out == [IncidentType.high_cpu]
    out = evaluate_metric_limits(95, 96, 99, t)
    assert set(out) == {IncidentType.high_cpu, IncidentType.high_memory, IncidentType.high_disk}


def test_consecutive_failures_fire_once():
    t = Thresholds(consecutive_failures=3, consecutive_recoveries=3)
    st = SignalState()
    fires = []
    for sample in [True, True, True, True, True, False, False, False, False]:
        update_signal(st, sample)
        fires.append(crossed_failure_threshold(st, t))
    # fires exactly once at the 3rd consecutive failure
    assert fires == [False, False, True, False, False, False, False, False, False]
    resolves = [
        crossed_recovery_threshold(SignalState(), t)
    ]
    st2 = SignalState()
    for _ in range(3):
        update_signal(st2, False)
    assert crossed_recovery_threshold(st2, t)


def test_streak_reset_on_recovery():
    t = Thresholds(consecutive_failures=3, consecutive_recoveries=3)
    st = SignalState()
    for _ in range(2):
        update_signal(st, True)
    update_signal(st, False)  # reset
    update_signal(st, True)
    assert not crossed_failure_threshold(st, t)
    update_signal(st, True)
    update_signal(st, True)
    assert crossed_failure_threshold(st, t)


@hsettings(max_examples=100)
@given(cpu=st.floats(0, 100), mem=st.floats(0, 100), disk=st.floats(0, 100))
def test_metric_evaluation_monotone(cpu, mem, disk):
    t = Thresholds(cpu=90, mem=90, disk=90)
    result = evaluate_metric_limits(cpu, mem, disk, t)
    assert (IncidentType.high_cpu in result) == (cpu >= 90)
    assert (IncidentType.high_memory in result) == (mem >= 90)
    assert (IncidentType.high_disk in result) == (disk >= 90)


def test_classify_running_vs_unhealthy():
    # Scenario 2 distinction: running container with failing app is NOT offline
    assert classify_service_state(False, None) == ServiceState.offline
    assert classify_service_state(True, False) == ServiceState.critical
    assert classify_service_state(True, True) == ServiceState.healthy


def test_incident_type_classification():
    svc = FakeService(ServiceKind.docker_container)
    assert incident_type_for_service(svc, running=False, http_ok=None) == IncidentType.container_stopped
    assert incident_type_for_service(svc, running=True, http_ok=False) == IncidentType.application_unhealthy
    http_svc = FakeService(ServiceKind.http_endpoint)
    assert incident_type_for_service(http_svc, running=None, http_ok=False) == IncidentType.endpoint_unreachable
