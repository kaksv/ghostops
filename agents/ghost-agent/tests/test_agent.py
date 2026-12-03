from hypothesis import given, settings as hsettings
from hypothesis import strategies as st

from ghost_agent.agent import AgentRuntime, ALLOWED
from ghost_agent.config import AgentConfig


def test_agent_allowlist_is_mvp_set():
    assert ALLOWED == {"restart_container", "start_container",
                       "run_health_check", "collect_evidence"}


def test_unknown_action_rejected_without_docker():
    rt = AgentRuntime(AgentConfig())
    rt._docker = object()  # sentinel; must not be used for unknown types
    result = rt.execute({"execution_id": "e1", "idempotency_key": "k",
                         "action_type": "exec_shell", "params": {"cmd": "rm -rf /"}})
    assert result["exit_status"] == "error"
    assert "not allowlisted" in result["output"]


def test_container_name_injection_rejected():
    rt = AgentRuntime(AgentConfig())
    class FakeDocker:
        def __getattr__(self, name):
            raise AssertionError("docker must not be touched for invalid names")
    rt._docker = FakeDocker()
    for evil in ["x; rm -rf /", "a && b", "$(reboot)", "../etc", "a b"]:
        result = rt.execute({"execution_id": "e", "idempotency_key": "k",
                             "action_type": "restart_container",
                             "params": {"container": evil}})
        assert result["exit_status"] == "error"


@hsettings(max_examples=200)
@given(attempt=st.integers(min_value=0, max_value=30))
def test_backoff_bounded(attempt):
    rt = AgentRuntime(AgentConfig())
    delay = rt.backoff(attempt)
    assert 0 <= delay <= rt.config.max_backoff


def test_buffer_bounded():
    cfg = AgentConfig()
    cfg.buffer_capacity = 5
    rt = AgentRuntime(cfg)
    for i in range(20):
        rt.buffer.append({"i": i})
    assert len(rt.buffer) == 5
    assert list(rt.buffer)[-1]["i"] == 19  # newest kept, oldest dropped
