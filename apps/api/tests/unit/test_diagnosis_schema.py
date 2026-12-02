import json

import pytest

from ghostops_api.engines.diagnosis import (
    DiagnosisResult,
    MalformedAiOutput,
    RuleBasedProvider,
    parse_ai_output,
)


def valid_output():
    return {
        "summary": "API unavailable",
        "severity": "critical",
        "probable_root_cause": "Container stopped",
        "confidence": 0.9,
        "evidence": [{"type": "container_state", "observation": "stopped"}],
        "alternative_causes": [],
        "recommended_actions": [
            {"action_type": "start_container", "target_id": "abc-123",
             "risk_level": "low", "requires_approval": True}
        ],
        "verification_steps": ["Container running", "Health 200"],
    }


def test_valid_output_parses():
    r = parse_ai_output(json.dumps(valid_output()))
    assert r.recommended_actions[0].action_type.value == "start_container"


def test_invariant_ai_cannot_propose_unknown_actions():
    bad = valid_output()
    bad["recommended_actions"][0]["action_type"] = "restart_service"  # P1, not allowlisted
    with pytest.raises(MalformedAiOutput):
        parse_ai_output(json.dumps(bad))
    worse = valid_output()
    worse["recommended_actions"][0]["action_type"] = "run_shell_command"
    with pytest.raises(MalformedAiOutput):
        parse_ai_output(json.dumps(worse))


def test_invariant_extra_fields_rejected():
    bad = valid_output()
    bad["surprise"] = "x"
    with pytest.raises(MalformedAiOutput):
        parse_ai_output(json.dumps(bad))


def test_shell_metacharacter_targets_rejected():
    bad = valid_output()
    bad["recommended_actions"][0]["target_id"] = "x; rm -rf /"
    with pytest.raises(MalformedAiOutput):
        parse_ai_output(json.dumps(bad))
    bad["recommended_actions"][0]["target_id"] = "../../etc/passwd"
    with pytest.raises(MalformedAiOutput):
        parse_ai_output(json.dumps(bad))


def test_non_json_rejected():
    with pytest.raises(MalformedAiOutput):
        parse_ai_output("I think the container is broken, please restart everything")
    with pytest.raises(MalformedAiOutput):
        parse_ai_output("<script>alert(1)</script>")


def test_confidence_bounds():
    bad = valid_output()
    bad["confidence"] = 1.5
    with pytest.raises(MalformedAiOutput):
        parse_ai_output(json.dumps(bad))


def test_rule_provider_output_is_valid_schema():
    class FakeIncident:
        id = "inc-1"
        type = "container_stopped"
        summary = "demo-api stopped"
        org_id = "00000000-0000-0000-0000-000000000000"
    r = RuleBasedProvider().diagnose(FakeIncident(), [
        {"type": "service_ref", "target_id": "abc-123"},
    ])
    assert r.severity == "critical"
    assert r.recommended_actions[0].action_type.value == "start_container"
    DiagnosisResult.model_validate(r.model_dump())
