import pytest
from migrationproof.reasoning import AnthropicModel, ModelFailure, SIEModel, configured_reasoner
from test_sie_reasoning_phase2 import Client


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
