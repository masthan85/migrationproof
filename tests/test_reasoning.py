"""Reasoning adapters: the SIE reasoner and the optional Chat Completions transport."""
import json

import pytest

from migrationproof.orchestration import EngineeringAgent
from migrationproof.reasoning import AnthropicModel, ChatModel, Decision, ModelFailure, SIEModel, configured_reasoner
from migrationproof.repository_tools import RepositoryTools

from helpers import Client, MemoryVerifier, Opener, ScriptedModel, response


# The optional Chat Completions transport.


def test_model_transport_normalizes_usage_and_decision():
    opener = Opener({"model": "provider/model", "choices": [{"message": {"content":
        json.dumps({"action": "stop", "arguments": {}, "evidence_ids": []})}}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 3}})
    model = ChatModel("https://example.com/v1/chat/completions", "provider/model", "test-placeholder", opener=opener)
    reply = model.decide([{"role": "user", "content": "public task"}], max_tokens=100)
    assert reply.decision.action == "stop"
    assert (reply.input_tokens, reply.output_tokens) == (12, 3)
    assert opener.request.get_header("Authorization") == "Bearer test-placeholder"


def test_provider_errors_are_redacted():
    model = ChatModel("https://example.com/chat", "model", opener=Opener(fail=True))
    with pytest.raises(ModelFailure) as failure:
        model.decide([], max_tokens=100)
    assert str(failure.value) == "model_request_failed"
    assert "sensitive" not in str(failure.value)


@pytest.mark.parametrize("url", ["http://remote.example/chat", "https://key@example.com/chat",
                                  "https://example.com/chat?key=secret", "file:///tmp/model"])
def test_model_endpoint_refusal(url):
    with pytest.raises(ValueError):
        ChatModel(url, "model")


@pytest.mark.parametrize("value", ["not json", '{"action":"shell"}', '{"action":"stop","approval":true}',
                                    '{"action":"read","arguments":[]}', '{"action":"stop","evidence_ids":"fake"}'])
def test_untrusted_decision_validation(value):
    with pytest.raises(ModelFailure):
        Decision.parse(value)


def test_missing_model_configuration_is_explicit(monkeypatch):
    monkeypatch.delenv("MIGRATIONPROOF_MODEL_ENDPOINT", raising=False)
    with pytest.raises(ModelFailure, match="not_configured"):
        ChatModel.from_environment()


# The SIE reasoner: native tool calls, validation and safe errors.


def test_sdk_function_call_is_a_validated_proposal_with_usage():
    client = Client()
    model = SIEModel(client=client)
    reply = model.decide([{"role": "system", "content": "policy"}], max_tokens=256)
    assert reply.decision.action == "sql" and reply.decision.arguments == {"sql": "SELECT 2"}
    assert (reply.input_tokens, reply.output_tokens) == (11, 5)
    assert reply.provider_usage["credits_charged_decimal"] == "0.25"
    assert reply.latency_seconds is not None and reply.latency_seconds >= 0
    identity, messages, kwargs = client.calls[0]
    assert identity == "deepseek-ai/DeepSeek-V4.1-Flash-1017"
    assert kwargs["max_completion_tokens"] == 256
    assert kwargs["extra_body"] == {"temperature": 0, "top_p": 1}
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


# SIE output headroom and request-token settings.


def test_sie_request_reserves_room_for_private_reasoning():
    client = Client()
    SIEModel("zai-org/GLM-5.3-Flash:relay", client=client, request_max_tokens=32768).decide([], max_tokens=4096)
    assert client.calls[0][2]["max_completion_tokens"] == 32768


def test_sie_headroom_never_shrinks_the_decision_budget():
    client = Client()
    SIEModel(client=client, request_max_tokens=1024).decide([], max_tokens=4096)
    assert client.calls[0][2]["max_completion_tokens"] == 4096


def _sie_environment(monkeypatch, create):
    import sie_sdk
    monkeypatch.setattr(sie_sdk, "SIEClient", create)
    monkeypatch.setenv("SIE_API_KEY", "test-placeholder")
    monkeypatch.setenv("MIGRATIONPROOF_REASONING_PROVIDER", "sie")


def test_configured_sie_reasoner_reads_request_headroom(monkeypatch):
    client = Client()
    _sie_environment(monkeypatch, lambda **kwargs: client)
    monkeypatch.setenv("MIGRATIONPROOF_SIE_REQUEST_MAX_TOKENS", "32768")
    configured_reasoner().decide([], max_tokens=4096)
    assert client.calls[0][2]["max_completion_tokens"] == 32768


@pytest.mark.parametrize("value", ["0", "32769", "lots"])
def test_invalid_sie_request_headroom_is_refused_before_client_construction(monkeypatch, value):
    _sie_environment(monkeypatch, lambda **kwargs: pytest.fail("client created"))
    monkeypatch.setenv("MIGRATIONPROOF_SIE_REQUEST_MAX_TOKENS", value)
    with pytest.raises(ModelFailure, match="sie_request_max_tokens"):
        configured_reasoner()


def test_a_reasoning_step_may_wait_up_to_ten_minutes(monkeypatch):
    seen = {}
    def create(**kwargs):
        seen.update(kwargs)
        return Client()
    _sie_environment(monkeypatch, create)
    monkeypatch.setenv("MIGRATIONPROOF_MODEL_TIMEOUT_SECONDS", "600")
    configured_reasoner()
    assert seen["timeout_s"] == 600
    AnthropicModel(api_key="test-placeholder", timeout=600)


def test_provider_sampling_leaves_temperature_to_the_model_profile():
    client = Client()
    SIEModel("zai-org/GLM-5.3-Flash:relay", client=client, sampling="provider").decide([], max_tokens=4096)
    body = client.calls[0][2]["extra_body"]
    assert "temperature" not in body and "top_p" not in body


def test_deterministic_sampling_stays_the_default():
    client = Client()
    SIEModel(client=client).decide([], max_tokens=4096)
    assert client.calls[0][2]["extra_body"]["temperature"] == 0


def test_configured_sie_reasoner_reads_sampling(monkeypatch):
    client = Client()
    _sie_environment(monkeypatch, lambda **kwargs: client)
    monkeypatch.setenv("MIGRATIONPROOF_SIE_SAMPLING", "provider")
    model = configured_reasoner()
    model.decide([], max_tokens=4096)
    assert "temperature" not in client.calls[0][2]["extra_body"]
    assert model.settings["sampling"] == "provider"


def test_unknown_sie_sampling_is_refused_before_client_construction(monkeypatch):
    _sie_environment(monkeypatch, lambda **kwargs: pytest.fail("client created"))
    monkeypatch.setenv("MIGRATIONPROOF_SIE_SAMPLING", "creative")
    with pytest.raises(ModelFailure, match="sie_sampling"):
        configured_reasoner()


# Reasoning-effort handling: only gateway-supported fields are sent.


def test_glm_profile_uses_only_gateway_supported_fields():
    client = Client()
    model = SIEModel(client=client)
    model.decide([], max_tokens=4096)
    body = client.calls[0][2]["extra_body"]
    assert "reasoning_effort" not in body and "thinking" not in body
    assert client.calls[0][2]["max_completion_tokens"] == 4096


def test_other_models_keep_provider_defaults_and_override_is_explicit():
    client = Client()
    SIEModel("other-provider/other-model", client=client).decide([], max_tokens=128)
    assert "reasoning_effort" not in client.calls[0][2]["extra_body"]
    client = Client()
    SIEModel(client=client, reasoning_effort="provider_default").decide([], max_tokens=128)
    assert "reasoning_effort" not in client.calls[0][2]["extra_body"]
    with pytest.raises(ValueError):
        SIEModel(client=client, reasoning_effort="disabled")
    with pytest.raises(ModelFailure, match="gateway_reasoning_effort_unsupported"):
        SIEModel(client=client, reasoning_effort="low")


def test_truncated_reasoning_is_counted_without_logging_reasoning_text():
    value = response(usage={"prompt_tokens": 50, "completion_tokens": 4096})
    value["choices"][0] = {"finish_reason": "length", "message": {
        "content": "", "reasoning_content": "private reasoning text", "tool_calls": []}}
    report = EngineeringAgent(SIEModel(client=Client(value)), MemoryVerifier()).run({})
    assert report["error_details"]["reasoning_chars"] == len("private reasoning text")
    assert report["error_details"]["reasoning_effort"] == "provider_default"
    # A reply cut off at the output limit is retried once; both calls are counted.
    assert report["metrics"]["model_calls"] == 2 and report["metrics"]["model_output_tokens"] == 8192
    assert "private reasoning text" not in json.dumps(report)


def test_installed_sdk_request_omits_unsupported_effort_field():
    import httpx
    from sie_sdk import SIEClient
    captured = {}
    def handler(request):
        captured.update(json.loads(request.content))
        if "reasoning_effort" in captured:
            return httpx.Response(400, json={"error": {"code": "unsupported_field",
                "message": "Unsupported field", "param": "reasoning_effort"}}, request=request)
        return httpx.Response(200, json=response(), request=request)
    http = httpx.Client(base_url="https://example.invalid", transport=httpx.MockTransport(handler))
    client = SIEClient(api_key="test-placeholder", base_url="https://example.invalid", http_client=http)
    try:
        reply = SIEModel(client=client).decide([], max_tokens=4096)
        assert "reasoning_effort" not in captured
        assert reply.decision.action == "sql"
    finally:
        http.close()


def test_gateway_field_rejection_has_safe_actionable_diagnostics():
    from sie_sdk import RequestError
    class Client:
        def chat_completions(self, *args, **kwargs):
            raise RequestError("private provider message", code="unsupported_field", status_code=400, param="reasoning_effort")
    with pytest.raises(ModelFailure) as error:
        SIEModel(client=Client()).decide([], max_tokens=4096)
    assert error.value.details["provider_code"] == "unsupported_field"
    assert error.value.details["parameter"] == "reasoning_effort"
    assert "private provider message" not in json.dumps(error.value.details)


def test_evaluation_rejects_effort_changes_with_same_model_id():
    from migrationproof.evaluation import compare
    from migrationproof.reasoning import Decision
    def factory(case, mode, trial):
        model = ScriptedModel([Decision("sql", {"sql": "SELECT 2"})])
        model.settings = {"reasoning_effort": "low" if trial == 0 else "high"}
        return {"problem": {}, "model": model, "verifier": MemoryVerifier()}
    report = compare(["case"], factory, repeats=2, modes=("none",))
    assert report["trials"][1]["status"] == "blocked"
