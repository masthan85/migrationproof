"""The optional Anthropic reasoner."""
import io
import json
from email.message import Message
from urllib.error import HTTPError

import pytest

from migrationproof.measurements import summarize
from migrationproof.orchestration import AgentBudget, EngineeringAgent, Verification
from migrationproof.reasoning import AnthropicModel, InvalidToolArguments, ModelFailure, configured_reasoner
from migrationproof.repository_tools import RepositoryTools


def tool_response(name, arguments):
    return {"model": "claude-sonnet-5-5", "stop_reason": "tool_use",
            "content": [{"type": "tool_use", "id": "toolu_test", "name": name, "input": arguments}],
            "usage": {"input_tokens": 10, "output_tokens": 10}}


class Opener:
    def __init__(self, response=None, fail=False):
        self.response, self.fail, self.request, self.timeout = response, fail, None, None

    def open(self, request, timeout):
        self.request, self.timeout = request, timeout
        if self.fail:
            raise RuntimeError("secret and private prompt contents")
        return io.BytesIO(json.dumps(self.response).encode())


def response(name="read", arguments=None, *, stop_reason="tool_use"):
    return {"id": "msg_test", "type": "message", "role": "assistant", "model": "claude-sonnet-5-5",
            "content": [{"type": "tool_use", "id": "toolu_test", "name": name,
                         "input": arguments if arguments is not None else {"path": "src.py"}}],
            "stop_reason": stop_reason, "usage": {"input_tokens": 1200, "output_tokens": 80}}


def test_anthropic_native_tool_call_normalizes_usage_cost_and_wire_format():
    opener = Opener(response())
    model = AnthropicModel(api_key="local-test-secret", opener=opener)
    model.set_capabilities({"read", "stop"})
    reply = model.decide([{"role": "system", "content": "policy"},
                          {"role": "user", "content": "task"},
                          {"role": "user", "content": "state"}], max_tokens=2048)
    sent = json.loads(opener.request.data)
    assert opener.request.full_url == AnthropicModel.ENDPOINT
    assert opener.request.get_header("X-api-key") == "local-test-secret"
    assert opener.request.get_header("Anthropic-version") == AnthropicModel.API_VERSION
    assert sent["model"] == AnthropicModel.DEFAULT_MODEL and sent["max_tokens"] >= 16_000
    assert "temperature" not in sent and "top_p" not in sent
    assert sent["system"] == "policy" and len(sent["messages"]) == 1
    assert sent["messages"][0]["content"] == "task\n\nstate"
    assert sent["tool_choice"] == {"type": "auto", "disable_parallel_tool_use": True}
    assert sent["tools"][0]["name"] == "read" and "input_schema" in sent["tools"][0]
    assert reply.decision.action == "read" and reply.decision.arguments == {"path": "src.py"}
    assert (reply.model, reply.input_tokens, reply.output_tokens) == ("claude-sonnet-5-5", 1200, 80)
    assert reply.cost == pytest.approx(0.0032)
    assert reply.latency_seconds >= 0
    assert reply.provider_usage == {"provider": "anthropic", "cost_currency": "USD", "cost_usd": 0.0032,
                                    "cost_basis": "published_list_rate_estimate"}


def test_anthropic_rejected_tool_arguments_are_recoverable_and_redacted():
    opener = Opener(response("find", {"path": "src.py", "query": "x"*121}))
    model = AnthropicModel(api_key="local-test-secret", opener=opener)
    with pytest.raises(InvalidToolArguments) as error:
        model.decide([{"role": "user", "content": "test"}], max_tokens=4096)
    assert error.value.reason == "find_query_length_out_of_bounds"
    assert error.value.details["reported_usage"] == {
        "provider": "anthropic", "cost_currency": "USD", "model_id": "claude-sonnet-5-5",
        "cost_basis": "published_list_rate_estimate",
        "input_tokens": 1200, "output_tokens": 80, "cost_usd": 0.0032}
    assert "x"*121 not in json.dumps(error.value.details)


@pytest.mark.parametrize("payload", [response(stop_reason="max_tokens"),
                                       {"content": [{"type": "text", "text": "answer"}],
                                        "stop_reason": "end_turn", "usage": {}}])
def test_anthropic_truncation_or_text_only_response_fails_safely(payload):
    model = AnthropicModel(api_key="placeholder", opener=Opener(payload))
    if payload.get("content", [{}])[0].get("type") == "text":
        with pytest.raises(InvalidToolArguments) as error:
            model.decide([{"role": "user", "content": "test"}], max_tokens=1024)
        assert error.value.reason == "no_tool_call"
        assert "private prompt" not in json.dumps(error.value.details)
        return
    with pytest.raises(ModelFailure) as error:
        model.decide([{"role": "user", "content": "test"}], max_tokens=1024)
    assert str(error.value) == "anthropic_reasoning_request_failed"
    assert "private prompt" not in json.dumps(error.value.details)


def test_anthropic_transport_exception_is_redacted():
    model = AnthropicModel(api_key="placeholder", opener=Opener(fail=True))
    with pytest.raises(ModelFailure) as error:
        model.decide([{"role": "user", "content": "test"}], max_tokens=512)
    assert str(error.value) == "anthropic_reasoning_request_failed"
    assert "secret" not in str(error.value) + json.dumps(error.value.details)


def test_anthropic_http_error_reports_safe_provider_diagnostics_only():
    class ErrorOpener:
        def open(self, request, timeout):
            body = json.dumps({"type": "error", "error": {
                "type": "invalid_request_error",
                "message": "messages.0.content contains private prompt text and an api key sk-secret",
            }, "request_id": "req_ABC123"}).encode()
            raise HTTPError(request.full_url, 400, "Bad Request", {"request-id": "req_ABC123"}, io.BytesIO(body))

    model = AnthropicModel(api_key="sk-secret", opener=ErrorOpener())
    with pytest.raises(ModelFailure) as error:
        model.decide([{"role": "user", "content": "private prompt text"}], max_tokens=512)
    details = error.value.details
    assert details["http_status"] == 400
    assert details["provider_error_type"] == "invalid_request_error"
    assert details["rejected_field"] == "messages.0.content"
    assert details["provider_request_id"] == "req_ABC123"
    serialized = json.dumps(details)
    assert "private prompt" not in serialized and "sk-secret" not in serialized


def test_anthropic_is_independently_selectable_without_changing_sie_settings(monkeypatch):
    monkeypatch.setenv("MIGRATIONPROOF_REASONING_PROVIDER", "anthropic")
    monkeypatch.setenv("SIE_API_KEY", "sie-placeholder")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "anthropic-placeholder")
    monkeypatch.delenv("MIGRATIONPROOF_ANTHROPIC_MODEL", raising=False)
    model = configured_reasoner()
    assert isinstance(model, AnthropicModel) and model.identity == "claude-sonnet-5-5"
    assert model._key == "anthropic-placeholder"
    assert model.settings["provider"] == "anthropic"


def test_anthropic_native_calls_recover_from_safe_refusal_and_verify_patch(tmp_path):
    (tmp_path / "calculator.py").write_text("def add(left, right):\n    return left - right\n", encoding="utf-8")
    (tmp_path / "test_calculator.py").write_text(
        "from calculator import add\nassert add(19, 23) == 42\n", encoding="utf-8")
    tools = RepositoryTools(tmp_path, readable=("calculator.py", "test_calculator.py"),
                            editable=("calculator.py",))

    class SequenceOpener:
        def __init__(self):
            self.calls = []
            self.responses = [
                tool_response("read", {"path": "calculator.py"}),
                tool_response("find", {"path": "calculator.py", "query": "def add"}),
                tool_response("verify", {}),
                tool_response("patch", {"edits": [{"path": "calculator.py", "old": "return left - right",
                                                     "new": "return left + right"}]}),
            ]

        def open(self, request, timeout):
            self.calls.append(json.loads(request.data))
            return io.BytesIO(json.dumps(self.responses[len(self.calls)-1]).encode())

    class FixtureVerifier:
        def verify(self, candidate_sql=None):
            passed = tools.read("calculator.py").splitlines()[-1].strip() == "return left + right"
            return Verification(passed, passed, int(passed), 1,
                                "fixture_check_passed" if passed else "fixture_check_failed",
                                details={"checks": [{"name": "unchanged", "passed": passed}]})

    opener = SequenceOpener()
    model = AnthropicModel(api_key="test-placeholder", opener=opener)
    result = EngineeringAgent(model, FixtureVerifier(), repository=tools,
                              budget=AgentBudget(max_steps=10, max_attempts=2, context_chars=8_000),
                              action_scope="repository").run({"objective": "Repair the seeded addition bug."})
    assert result["status"] == "verified_repair"
    assert result["metrics"]["model_calls"] == 4
    assert result["metrics"]["cost_currency"] == "USD"
    assert result["metrics"]["cost_usd"] == pytest.approx(0.00048)
    assert [tool["name"] for tool in opener.calls[0]["tools"]]
    refused = next(event for event in result["actions"]
                   if event.get("tool") == "verify" and event.get("outcome") == "refused")
    assert refused["diagnostic"] == "no_candidate_to_verify"
    assert "no_candidate_to_verify" in opener.calls[3]["messages"][-1]["content"]
    assert "-    return left - right" in result["patch"]
    assert result["verification"]["passed"] is True
    assert result["verification"]["independent_passed"] is True


def test_anthropic_call_cost_is_summarized_in_usd():
    report = {"actions": [{"action": "model", "input_tokens": 1200, "output_tokens": 80,
                           "cost": 0.0032, "provider_usage": {"provider": "anthropic",
                           "cost_currency": "USD", "cost_usd": 0.0032,
                           "cost_basis": "published_list_rate_estimate"}}]}
    metrics = summarize(report)
    assert metrics["provider_reported_cost"] == pytest.approx(0.0032)
    assert metrics["cost_currency"] == "USD" and metrics["cost_usd"] == pytest.approx(0.0032)


class ErrorOpener:
    def __init__(self, status, body, request_id="req_011CZtest"):
        self.status, self.body, self.request_id = status, body, request_id

    def open(self, request, timeout):
        headers = Message()
        headers["request-id"] = self.request_id
        raw = self.body if isinstance(self.body, bytes) else json.dumps(self.body).encode()
        raise HTTPError(request.full_url, self.status, "error", headers, io.BytesIO(raw))


def _failure_details(opener):
    model = AnthropicModel(api_key="local-test-secret", opener=opener)
    model.set_capabilities({"read", "stop"})
    with pytest.raises(ModelFailure) as caught:
        model.decide([{"role": "user", "content": "task"}], max_tokens=2048)
    return caught.value.details


def test_anthropic_http_error_names_a_credit_refusal_without_copying_the_message():
    body = {"type": "error", "error": {"type": "invalid_request_error",
            "message": "Your credit balance is too low to access the Anthropic API. key sk-ant-api03-AbC_123-xyz"}}
    details = _failure_details(ErrorOpener(400, body))
    assert details["http_status"] == 400
    assert details["provider_error_type"] == "invalid_request_error"
    assert details["provider_error_reason"] == "credit_balance_too_low"
    assert details["provider_request_id"] == "req_011CZtest"
    serialized = json.dumps(details)
    assert "too low to access" not in serialized and "provider_error_message" not in details
    assert "sk-ant-" not in serialized and "local-test-secret" not in serialized


def test_anthropic_http_error_with_unparseable_body_keeps_only_the_status():
    details = _failure_details(ErrorOpener(400, b"<html>bad gateway</html>"))
    assert details["http_status"] == 400
    assert "provider_error_type" not in details and "provider_error_message" not in details


def test_a_reply_without_a_tool_call_is_a_recoverable_no_tool_call():
    text_only = {"id": "msg_test", "type": "message", "role": "assistant", "model": "claude-sonnet-5-5",
                 "content": [{"type": "text", "text": "I will look at the parser next."}],
                 "stop_reason": "end_turn", "usage": {"input_tokens": 900, "output_tokens": 12}}
    model = AnthropicModel(api_key="local-test-secret", opener=Opener(text_only))
    model.set_capabilities({"read", "stop"})
    with pytest.raises(InvalidToolArguments) as caught:
        model.decide([{"role": "user", "content": "task"}], max_tokens=2048)
    assert caught.value.reason == "no_tool_call"
    assert "exactly one" in caught.value.rule
