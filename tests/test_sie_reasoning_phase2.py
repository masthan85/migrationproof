import json
import pytest
from migrationproof.reasoning import SIEModel, ModelFailure, configured_reasoner
from migrationproof.orchestration import EngineeringAgent
from migrationproof.repository_tools import RepositoryTools
from test_orchestration_phase2 import MemoryVerifier


def response(action="sql", args=None, **changes):
    output = {"model": SIEModel.DEFAULT_MODEL,
              "choices": [{"finish_reason": "tool_calls", "message": {"role": "assistant", "content": None,
                  "tool_calls": [{"id": "call-test", "type": "function", "function": {
                      "name": action, "arguments": json.dumps(args if args is not None else {"sql": "SELECT 2"})}}]}}],
              "usage": {"prompt_tokens": 11, "completion_tokens": 5},
              "request": {"usage": {"credits_charged_decimal": "0.25"}}}
    output.update(changes)
    return output


class Client:
    def __init__(self, result=None):
        self.result, self.calls = result or response(), []

    def chat_completions(self, model, messages, **kwargs):
        self.calls.append((model, messages, kwargs))
        return self.result


def test_sdk_function_call_is_a_validated_proposal_with_usage():
    client = Client()
    model = SIEModel(client=client)
    reply = model.decide([{"role": "system", "content": "policy"}], max_tokens=256)
    assert reply.decision.action == "sql" and reply.decision.arguments == {"sql": "SELECT 2"}
    assert (reply.input_tokens, reply.output_tokens) == (11, 5)
    assert reply.provider_usage["credits_charged_decimal"] == "0.25"
    assert reply.latency_seconds is not None and reply.latency_seconds >= 0
    identity, messages, kwargs = client.calls[0]
    assert identity == "zai-org/GLM-5.3-Flash:relay"
    assert kwargs["max_completion_tokens"] == 256
    assert kwargs["extra_body"] == {"temperature": 0, "top_p": 1, "reasoning_effort": "low"}
    assert kwargs["parallel_tool_calls"] is False and kwargs["max_oom_retries"] == 0


def test_default_provider_reuses_only_sie_key(monkeypatch):
    import sie_sdk
    seen = {}
    def create(**kwargs):
        seen.update(kwargs)
        return Client()
    monkeypatch.setattr(sie_sdk, "SIEClient", create)
    monkeypatch.setenv("SIE_API_KEY", "test-placeholder-reused")
    monkeypatch.delenv("MIGRATIONPROOF_REASONING_PROVIDER", raising=False)
    monkeypatch.delenv("MIGRATIONPROOF_MODEL", raising=False)
    monkeypatch.delenv("MIGRATIONPROOF_MODEL_API_KEY", raising=False)
    model = configured_reasoner()
    assert isinstance(model, SIEModel) and seen["api_key"] == "test-placeholder-reused"


@pytest.mark.parametrize("action,args", [
    ("shell", {"command": "arbitrary"}), ("approve", {}),
    ("read", {"path": "source.py", "start_line": True}),
    ("sql", {"sql": "SELECT 2", "execute_without_checks": True}),
    ("patch", {"edits": [{"path": "code.py", "old": 1, "new": "2"}]})])
def test_invalid_or_unauthorized_native_tool_requests_fail_closed(action, args):
    model = SIEModel(client=Client(response(action, args)))
    with pytest.raises(ModelFailure):
        model.decide([], max_tokens=128)


def test_parallel_calls_and_duplicate_json_arguments_are_rejected():
    result = response()
    calls = result["choices"][0]["message"]["tool_calls"]
    calls.append(calls[0].copy())
    with pytest.raises(ModelFailure):
        SIEModel(client=Client(result)).decide([], max_tokens=128)
    result = response()
    result["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = '{"sql":"SELECT 1","sql":"SELECT 2"}'
    with pytest.raises(ModelFailure):
        SIEModel(client=Client(result)).decide([], max_tokens=128)


def test_text_decision_fallback_and_truncated_response():
    result = response()
    result["choices"][0] = {"finish_reason": "stop", "message": {
        "content": json.dumps({"action": "sql", "arguments": {"sql": "SELECT 2"}})}}
    assert SIEModel(client=Client(result)).decide([], max_tokens=128).decision.action == "sql"
    result["choices"][0]["finish_reason"] = "length"
    with pytest.raises(ModelFailure):
        SIEModel(client=Client(result)).decide([], max_tokens=128)


def test_native_call_passes_through_host_verifier():
    client = Client()
    result = EngineeringAgent(SIEModel(client=client), MemoryVerifier()).run({"task": "public fixture"})
    assert result["status"] == "verified_repair"
    tools = client.calls[0][2]["tools"]
    assert {t["function"]["name"] for t in tools} == {"sql", "verify", "stop"}
    event = next(e for e in result["actions"] if e["action"] == "model")
    assert event["input_tokens"] == 11 and event["seconds"] >= 0


def test_valid_native_patch_cannot_bypass_file_permissions(tmp_path):
    (tmp_path / "code.py").write_text("value = 1\n")
    (tmp_path / "test_code.py").write_text("assert True\n")
    tools = RepositoryTools(tmp_path, readable=["code.py", "test_code.py"], editable=["code.py"])
    client = Client(response("patch", {"edits": [{"path": "test_code.py", "old": "True", "new": "False"}]}))
    result = EngineeringAgent(SIEModel(client=client), MemoryVerifier(), repository=tools,
                               action_scope="repository").run({})
    assert result["status"] == "unresolved" and (tmp_path / "test_code.py").read_text() == "assert True\n"
    assert any(e.get("outcome") == "refused" for e in result["actions"])


def test_sdk_failure_never_exposes_raw_exception():
    class Failed:
        def chat_completions(self, *args, **kwargs):
            raise RuntimeError("sensitive provider exception")
    with pytest.raises(ModelFailure) as failure:
        SIEModel(client=Failed()).decide([], max_tokens=128)
    assert str(failure.value) == "sie_reasoning_request_failed"
