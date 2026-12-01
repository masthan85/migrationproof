import json
import pytest
from migrationproof.reasoning import SIEModel, ModelFailure
from migrationproof.orchestration import EngineeringAgent
from test_orchestration_phase2 import MemoryVerifier
from test_sie_reasoning_phase2 import Client, response


def test_glm_profile_uses_low_without_disabling_thinking():
    client = Client()
    model = SIEModel(client=client)
    model.decide([], max_tokens=4096)
    body = client.calls[0][2]["extra_body"]
    assert body["reasoning_effort"] == "low" and "thinking" not in body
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


def test_truncated_reasoning_is_counted_without_logging_reasoning_text():
    value = response(usage={"prompt_tokens": 50, "completion_tokens": 4096})
    value["choices"][0] = {"finish_reason": "length", "message": {
        "content": "", "reasoning_content": "private reasoning text", "tool_calls": []}}
    report = EngineeringAgent(SIEModel(client=Client(value)), MemoryVerifier()).run({})
    assert report["error_details"]["reasoning_chars"] == len("private reasoning text")
    assert report["error_details"]["reasoning_effort"] == "low"
    assert report["metrics"]["model_output_tokens"] == 4096
    assert "private reasoning text" not in json.dumps(report)


def test_installed_sdk_forwards_effort_through_extra_body_without_network():
    import httpx
    from sie_sdk import SIEClient
    captured = {}
    def handler(request):
        captured.update(json.loads(request.content))
        return httpx.Response(200, json=response(), request=request)
    http = httpx.Client(base_url="https://example.invalid", transport=httpx.MockTransport(handler))
    client = SIEClient(api_key="test-placeholder", base_url="https://example.invalid", http_client=http)
    try:
        reply = SIEModel(client=client).decide([], max_tokens=4096)
        assert captured["reasoning_effort"] == "low"
        assert reply.decision.action == "sql"
    finally:
        http.close()


def test_evaluation_rejects_effort_changes_with_same_model_id():
    from migrationproof.evaluation import compare
    from migrationproof.reasoning import Decision
    from test_orchestration_phase2 import ScriptedModel
    def factory(case, mode, trial):
        model = ScriptedModel([Decision("sql", {"sql": "SELECT 2"})])
        model.settings = {"reasoning_effort": "low" if trial == 0 else "high"}
        return {"problem": {}, "model": model, "verifier": MemoryVerifier()}
    report = compare(["case"], factory, repeats=2, modes=("none",))
    assert report["trials"][1]["status"] == "blocked"
