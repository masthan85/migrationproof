"""Hard limits on model calls, timeouts and scheduling budgets."""
import json
import time

import pytest

from migrationproof.orchestration import AgentBudget, EngineeringAgent
from migrationproof.reasoning import ModelFailure, SIEModel, configured_reasoner

from helpers import Client, MemoryVerifier, response


# Each model call is abandoned at its limit and retried at most once.


class ScriptedClient:
    """Sleeps the given number of seconds on each call, then answers with a stop decision."""
    def __init__(self, delays):
        self.delays, self.calls = list(delays), 0

    def chat_completions(self, model, messages, **kwargs):
        self.calls += 1
        time.sleep(self.delays.pop(0) if self.delays else 0)
        return response("stop", {})


def _run(client, **budget):
    started = time.monotonic()
    report = EngineeringAgent(SIEModel(client=client, timeout=150), MemoryVerifier(),
                              budget=AgentBudget(**budget)).run({})
    return report, time.monotonic() - started


def test_a_hung_model_call_is_abandoned_at_the_call_limit_and_retried_once():
    client = ScriptedClient([5, 0])
    report, elapsed = _run(client, wall_seconds=30, model_call_seconds=0.3)
    assert client.calls == 2 and elapsed < 3
    assert report.get("error") != "model_request_failed"
    retried = [a for a in report["actions"] if a["action"] == "model_failure" and a["outcome"] == "retried"]
    assert len(retried) == 1 and retried[0]["details"]["error_type"] == "ModelCallTimeout"


def test_a_second_timeout_on_the_same_step_ends_the_run():
    client = ScriptedClient([5, 5])
    report, elapsed = _run(client, wall_seconds=30, model_call_seconds=0.3)
    assert client.calls == 2 and elapsed < 3
    assert report["error"] == "model_request_failed"
    assert report["error_details"]["error_type"] == "ModelCallTimeout"


def test_no_model_call_outlasts_the_wall_budget():
    client = ScriptedClient([10, 10])
    report, elapsed = _run(client, wall_seconds=1, model_call_seconds=600)
    assert elapsed < 3 and report["error"] == "model_request_failed"
    assert report["error_details"]["error_type"] == "ModelCallTimeout"


def test_a_refused_request_is_not_retried():
    class Refusing:
        calls = 0
        def chat_completions(self, *args, **kwargs):
            self.calls += 1
            raise ValueError("bad request")
    client = Refusing()
    report, _ = _run(client, wall_seconds=30)
    assert client.calls == 1 and report["error"] == "model_request_failed"


def test_the_call_limit_is_part_of_the_budget_contract():
    for value in (0, 601):
        try:
            AgentBudget(model_call_seconds=value)
        except ValueError:
            continue
        raise AssertionError(f"model_call_seconds={value} accepted")


class CutOffThenStop:
    """First reply spends the whole output allowance on private reasoning; the second decides."""
    def __init__(self, cut_offs=1):
        self.cut_offs, self.calls = cut_offs, 0

    def chat_completions(self, model, messages, **kwargs):
        self.calls += 1
        if self.calls <= self.cut_offs:
            return {"model": SIEModel.DEFAULT_MODEL,
                    "choices": [{"finish_reason": "length", "message": {"role": "assistant", "content": ""}}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 32768}}
        return response("stop", {})


def test_a_reply_cut_off_at_the_output_limit_is_retried_once_and_its_usage_counted():
    client = CutOffThenStop()
    report, _ = _run(client, wall_seconds=30)
    assert client.calls == 2 and report.get("error") != "model_request_failed"
    retried = [a for a in report["actions"] if a["action"] == "model_failure" and a["outcome"] == "retried"]
    assert retried and retried[0]["details"]["validation_rule"] == "truncated_response"
    assert retried[0]["output_tokens"] == 32768


def test_a_second_cut_off_reply_ends_the_run():
    client = CutOffThenStop(cut_offs=2)
    report, _ = _run(client, wall_seconds=30)
    assert client.calls == 2 and report["error"] == "model_request_failed"


# Configured timeouts reach the SDK and are clamped to the remaining budget.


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
    def factory(case, mode, trial):
        model = SIEModel(client=Client(response('stop', {})), timeout=30 if trial == 0 else 150)
        return {'problem': {}, 'model': model, 'verifier': MemoryVerifier()}
    report = compare(['case'], factory, repeats=2, modes=('none',))
    assert report['trials'][1]['status'] == 'blocked'
    assert report['trials'][1]['success'] is None
