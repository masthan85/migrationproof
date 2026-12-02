import json
import pytest
from migrationproof.reasoning import configured_reasoner, ModelFailure, SIEModel
from migrationproof.orchestration import EngineeringAgent, AgentBudget
from test_sie_reasoning_phase2 import Client, response
from test_orchestration_phase2 import MemoryVerifier


def test_configured_timeout_reaches_sdk_and_keeps_generation_retry_disabled(monkeypatch):
    import sie_sdk
    client = Client()
    seen = {}
    def create(**kwargs):
        seen.update(kwargs)
        return client
    monkeypatch.setattr(sie_sdk, "SIEClient", create)
    monkeypatch.setenv("SIE_API_KEY", "test-placeholder")
    monkeypatch.setenv("MIGRATIONPROOF_REASONING_PROVIDER", "sie")
    monkeypatch.setenv("MIGRATIONPROOF_MODEL_TIMEOUT_SECONDS", "150")
    model = configured_reasoner()
    model.decide([], max_tokens=4096)
    assert seen["timeout_s"] == 150
    options = client.calls[0][2]
    assert options["read_timeout_s"] == options["provision_timeout_s"] == 150
    assert options["max_oom_retries"] == 0
    assert len(client.calls) == 1


@pytest.mark.parametrize("value", ["0", "601", "nan", "inf", "invalid"])
def test_invalid_timeout_refused_before_client_construction(monkeypatch, value):
    import sie_sdk
    monkeypatch.setenv("MIGRATIONPROOF_MODEL_TIMEOUT_SECONDS", value)
    monkeypatch.setenv("MIGRATIONPROOF_REASONING_PROVIDER", "sie")
    monkeypatch.setattr(sie_sdk, "SIEClient", lambda **kwargs: pytest.fail("client created"))
    with pytest.raises(ModelFailure, match="model_timeout"):
        configured_reasoner()


def test_agent_clamps_timeout_to_remaining_scheduling_budget():
    client = Client(response("stop", {}))
    model = SIEModel(client=client, timeout=150)
    EngineeringAgent(model, MemoryVerifier(), budget=AgentBudget(wall_seconds=10)).run({})
    assert 0 < client.calls[0][2]["read_timeout_s"] <= 10


def test_timeout_is_retried_once_and_has_safe_diagnostics():
    class TimeoutClient:
        calls = 0
        def chat_completions(self, *args, **kwargs):
            self.calls += 1
            raise TimeoutError("private endpoint details")
    client = TimeoutClient()
    report = EngineeringAgent(SIEModel(client=client, timeout=150), MemoryVerifier()).run({})
    assert client.calls == 2 and report["error"] == "model_request_failed"
    assert 0 < report["error_details"]["request_timeout_seconds"] <= 150
    assert "private endpoint" not in json.dumps(report)


def test_comparison_refuses_timeout_changes_with_same_model():
    from migrationproof.evaluation import compare
    from test_sie_reasoning_phase2 import Client, response
    def factory(case, mode, trial):
        model = SIEModel(client=Client(response('stop', {})), timeout=30 if trial == 0 else 150)
        return {'problem': {}, 'model': model, 'verifier': MemoryVerifier()}
    report = compare(['case'], factory, repeats=2, modes=('none',))
    assert report['trials'][1]['status'] == 'blocked'
    assert report['trials'][1]['success'] is None
