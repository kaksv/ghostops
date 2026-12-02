import pytest

from ghostops_api.models import IncidentState, RecoveryState
from ghostops_api.state_machines import (
    INCIDENT_TRANSITIONS,
    RECOVERY_TRANSITIONS,
    can_transition,
)

ALL_RECOVERY_STATES = [s.value for s in RecoveryState]
ALL_INCIDENT_STATES = [s.value for s in IncidentState]


def test_happy_path_recovery():
    path = ["proposed", "pending_approval", "authorized", "executing",
            "verifying", "succeeded"]
    for a, b in zip(path, path[1:]):
        assert can_transition(a, b, RECOVERY_TRANSITIONS)


def test_invariant_invalid_transitions_rejected():
    # From succeeded, nothing is reachable
    for target in ALL_RECOVERY_STATES:
        assert not can_transition("succeeded", target, RECOVERY_TRANSITIONS)
    # skipping approval
    assert not can_transition("proposed", "authorized", RECOVERY_TRANSITIONS)
    assert not can_transition("proposed", "executing", RECOVERY_TRANSITIONS)
    assert not can_transition("pending_approval", "executing", RECOVERY_TRANSITIONS)
    # direct success without verifying
    assert not can_transition("executing", "succeeded", RECOVERY_TRANSITIONS)
    assert not can_transition("authorized", "succeeded", RECOVERY_TRANSITIONS)
    # incident: cannot resolve from open
    assert not can_transition("open", "resolved", INCIDENT_TRANSITIONS)


def test_execute_failure_path_allowed():
    assert can_transition("executing", "failed", RECOVERY_TRANSITIONS)
    assert can_transition("failed", "authorized", RECOVERY_TRANSITIONS)


def test_incident_paths():
    assert can_transition("open", "diagnosed", INCIDENT_TRANSITIONS)
    assert can_transition("recovering", "resolved", INCIDENT_TRANSITIONS)
    assert can_transition("resolved", "open", INCIDENT_TRANSITIONS)
    assert not can_transition("diagnosed", "resolved", INCIDENT_TRANSITIONS)
