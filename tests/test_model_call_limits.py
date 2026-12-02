import json
import time

from migrationproof.orchestration import AgentBudget, EngineeringAgent
from migrationproof.reasoning import SIEModel
from test_orchestration_phase2 import MemoryVerifier
from test_sie_reasoning_phase2 import response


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
