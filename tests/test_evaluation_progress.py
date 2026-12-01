import json
import pytest
from migrationproof.evaluation import compare
from migrationproof.reasoning import ModelFailure, SIEModel
from migrationproof.orchestration import EngineeringAgent
from test_orchestration_phase2 import MemoryVerifier


class FailedModel:
    identity = "fixture-model"
    def decide(self, *args, **kwargs):
        raise ModelFailure("sie_reasoning_request_failed", details={"stage": "request", "http_status": 400})


def test_repeated_model_errors_stop_and_checkpoint_with_progress():
    events, snapshots = [], []
    def factory(*args):
        return {"problem": {}, "model": FailedModel(), "verifier": MemoryVerifier()}
    result = compare(["case"], factory, repeats=3, modes=("none",), max_model_failures=2,
                     progress=events.append, checkpoint=snapshots.append)
    assert len(result["trials"]) == 2 and result["aborted"]["reason"] == "repeated_model_request_failures"
    assert result["complete"] is False and result["summary"]["none"]["not_run"] == 1
    assert len(snapshots) == 2 and snapshots[0]["complete"] is False
    assert [e["state"] for e in events] == ["starting", "measured", "starting", "measured"]
    assert events[-1]["error_details"]["http_status"] == 400


def test_safe_sdk_failure_diagnostics_do_not_include_body_or_keys():
    class APIError(Exception):
        status_code = 400
        code = "UNSUPPORTED_PARAMETER"
        param = "parallel_tool_calls"
    class Client:
        def chat_completions(self, *args, **kwargs):
            raise APIError("sensitive message and request headers")
    report = EngineeringAgent(SIEModel(client=Client()), MemoryVerifier()).run({})
    assert report["error_details"] == {"stage": "request", "error_type": "APIError", "reasoning_effort": "provider_default",
        "http_status": 400, "provider_code": "UNSUPPORTED_PARAMETER", "parameter": "parallel_tool_calls",
        "request_timeout_seconds": 30}
    assert "sensitive message" not in json.dumps(report)


def test_response_diagnostic_identifies_truncation_without_content():
    class Client:
        def chat_completions(self, *args, **kwargs):
            return {"choices": [{"finish_reason": "length", "message": {"content": "private text"}}]}
    with pytest.raises(ModelFailure) as error:
        SIEModel(client=Client()).decide([], max_tokens=128)
    assert error.value.details["finish_reason"] == "length"
    assert "private text" not in json.dumps(error.value.details)


def test_null_optional_usage_does_not_discard_valid_native_call():
    from test_sie_reasoning_phase2 import Client, response
    result = response(usage=None, request=None, model=None)
    reply = SIEModel(client=Client(result)).decide([], max_tokens=128)
    assert reply.decision.action == "sql"
    assert reply.input_tokens is None and reply.provider_usage == {}
    assert reply.model == SIEModel.DEFAULT_MODEL


def test_cli_checkpoints_and_returns_nonzero_when_model_circuit_opens(tmp_path, monkeypatch, capsys):
    import migrationproof.phase2 as cli
    class Retriever:
        events = []
        def __init__(self, mode):
            self.mode = mode
        def search(self, query):
            return []
    def setup(problem, mode, corpus, cache):
        return {"problem": problem, "verifier": MemoryVerifier(), "model": FailedModel(),
                "retriever": None if mode == "none" else Retriever(mode)}
    monkeypatch.setattr(cli, "sql_setup", setup)
    problem, output = tmp_path / "problem.json", tmp_path / "report.json"
    problem.write_text('{"source_sql":"SELECT 1","target_sql":"SELECT 2"}')
    code = cli.main(["evaluate-sql", "--problem", str(problem), "--output", str(output),
                     "--workspace", str(tmp_path / "work"), "--repeats", "3"])
    report = json.loads(output.read_text())
    assert code == 3 and report["aborted"] and len(report["trials"]) == 2
    assert report["complete"] is False
    assert "starting" in capsys.readouterr().out
