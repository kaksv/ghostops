"""Explicit state machines for recovery actions and incidents.

Invalid transitions are rejected (409 at the API layer). These tables are the
single source of truth; tests verify every (state, event) pair.
"""
from .models import IncidentState, RecoveryState

RECOVERY_TRANSITIONS: dict[RecoveryState, set[RecoveryState]] = {
    RecoveryState.proposed: {RecoveryState.pending_approval},
    RecoveryState.pending_approval: {
        RecoveryState.authorized,
        RecoveryState.rejected,
    },
    RecoveryState.authorized: {RecoveryState.executing},
    RecoveryState.executing: {RecoveryState.verifying, RecoveryState.failed},
    RecoveryState.verifying: {
        RecoveryState.succeeded,
        RecoveryState.failed,
        RecoveryState.escalated,
    },
    RecoveryState.failed: {RecoveryState.authorized},  # bounded retry -> re-execute
    RecoveryState.rejected: set(),
    RecoveryState.succeeded: set(),
    RecoveryState.escalated: set(),
}

INCIDENT_TRANSITIONS: dict[IncidentState, set[IncidentState]] = {
    IncidentState.open: {IncidentState.diagnosed, IncidentState.escalated},
    IncidentState.diagnosed: {IncidentState.recovering, IncidentState.escalated},
    IncidentState.recovering: {
        IncidentState.resolved,
        IncidentState.escalated,
        IncidentState.open,  # re-trigger during cooldown reopens context
    },
    IncidentState.resolved: {IncidentState.open},  # reopen within cooldown
    IncidentState.escalated: {IncidentState.recovering, IncidentState.resolved},
}


def _as_key(table: dict, current: str):
    if current in table:
        return current
    # table keys may be enums; current may be a plain string
    for k in table:
        if getattr(k, "value", None) == current:
            return k
    return None


def can_transition(current: str, target: str, table: dict) -> bool:
    key = _as_key(table, current)
    if key is None:
        return False
    allowed = table[key]
    return target in allowed or target in {getattr(a, "value", a) for a in allowed}


class InvalidTransition(Exception):
    def __init__(self, current: str, target: str):
        self.current = current
        self.target = target
        super().__init__(f"Illegal transition {current!r} -> {target!r}")
