import io
import json
import pytest
from migrationproof.reasoning import ChatModel, Decision, ModelFailure


class Opener:
    def __init__(self, response=None, fail=False):
        self.response, self.fail, self.request = response, fail, None

    def open(self, request, timeout):
        self.request = request
        if self.fail:
            raise RuntimeError("sensitive provider diagnostic")
        return io.BytesIO(json.dumps(self.response).encode())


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
