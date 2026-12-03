from types import SimpleNamespace

import migrationproof.provider_contract as contract
from migrationproof.reasoning import AnthropicModel, SIEModel
from test_sie_reasoning_phase2 import Client


def test_contract_uses_the_configured_reasoner_when_one_is_set(monkeypatch):
    import sie_sdk
    monkeypatch.setattr(sie_sdk, "SIEClient", lambda **kwargs: Client())
    monkeypatch.setenv("SIE_API_KEY", "test-placeholder")
    monkeypatch.setenv("MIGRATIONPROOF_REASONING_PROVIDER", "sie")
    monkeypatch.setenv("MIGRATIONPROOF_MODEL", "deepseek-ai/DeepSeek-V4.1-Flash-1017")
    model = contract._contract_model()
    assert isinstance(model, SIEModel) and model.identity == "deepseek-ai/DeepSeek-V4.1-Flash-1017"


def test_contract_defaults_to_claude(monkeypatch):
    monkeypatch.delenv("MIGRATIONPROOF_REASONING_PROVIDER", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-placeholder")
    assert isinstance(contract._contract_model(), AnthropicModel)


def test_contract_takes_its_wall_budget_from_the_caller_and_names_the_provider(tmp_path, monkeypatch):
    seen = {}

    class RecordingAgent:
        def __init__(self, model, verifier, *, repository, budget, action_scope):
            seen["budget"] = budget

        def run(self, problem):
            return {"actions": [], "metrics": {}, "baseline": {}, "status": "unresolved"}

    monkeypatch.setattr(contract, "EngineeringAgent", RecordingAgent)
    monkeypatch.setattr(contract, "_contract_model",
                        lambda: SimpleNamespace(identity="zai-org/GLM-5.3-Flash:relay", settings={"provider": "sie"}))
    report = contract.run_contract("sha256:" + "0" * 64, str(tmp_path), output=str(tmp_path / "report.json"),
                                   wall_seconds=1800)
    assert seen["budget"].wall_seconds == 1800
    assert report["provider"] == "sie"
