"""The two-file provider contract used to qualify a reasoning model."""
import subprocess
import sys
from types import SimpleNamespace

import migrationproof.provider_contract as contract
from migrationproof.provider_contract import _CHECK_RUNNER
from migrationproof.reasoning import SIEModel

from helpers import Client


# The contract's fixture check.


def _check(tmp_path, source):
    repo, evaluator = tmp_path / "repo", tmp_path / "evaluator"
    repo.mkdir()
    evaluator.mkdir()
    (repo / "calculator.py").write_text(source, encoding="utf-8")
    (repo / "test_calculator.py").write_text("from calculator import add\nassert add(19, 23) == 42\n",
                                             encoding="utf-8")
    (evaluator / "check.py").write_text(_CHECK_RUNNER.replace("/repo", repo.as_posix()), encoding="utf-8")
    done = subprocess.run([sys.executable, "-I", str(evaluator / "check.py")], cwd=repo,
                          capture_output=True, text=True, timeout=60)
    return done.returncode, done.stdout.strip().splitlines()


def test_fixture_check_passes_a_correct_repair(tmp_path):
    code, lines = _check(tmp_path, "def add(left, right):\n    return left + right\n")
    assert code == 0 and lines == ['{"fixture": "pass"}']


def test_fixture_check_fails_the_seeded_defect(tmp_path):
    code, lines = _check(tmp_path, "def add(left, right):\n    return left - right\n")
    assert code == 1 and lines == ['{"fixture": "fail"}']


# Which reasoner the contract uses.


def test_contract_uses_the_configured_reasoner_when_one_is_set(monkeypatch):
    import sie_sdk
    monkeypatch.setattr(sie_sdk, "SIEClient", lambda **kwargs: Client())
    monkeypatch.setenv("SIE_API_KEY", "test-placeholder")
    monkeypatch.setenv("MIGRATIONPROOF_REASONING_PROVIDER", "sie")
    monkeypatch.setenv("MIGRATIONPROOF_MODEL", "deepseek-ai/DeepSeek-V4.1-Flash-1017")
    model = contract.configured_reasoner()
    assert isinstance(model, SIEModel) and model.identity == "deepseek-ai/DeepSeek-V4.1-Flash-1017"


def test_contract_defaults_to_deepseek_through_sie(monkeypatch):
    import sie_sdk
    monkeypatch.delenv("MIGRATIONPROOF_REASONING_PROVIDER", raising=False)
    monkeypatch.delenv("MIGRATIONPROOF_MODEL", raising=False)
    monkeypatch.setenv("SIE_API_KEY", "test-placeholder")
    monkeypatch.setattr(sie_sdk, "SIEClient", lambda **kwargs: Client())
    model = contract.configured_reasoner()
    assert isinstance(model, SIEModel) and model.identity == "deepseek-ai/DeepSeek-V4.1-Flash-1017"


def test_contract_takes_its_wall_budget_from_the_caller_and_names_the_provider(tmp_path, monkeypatch):
    seen = {}

    class RecordingAgent:
        def __init__(self, model, verifier, *, repository, budget, action_scope):
            seen["budget"] = budget

        def run(self, problem):
            return {"actions": [], "metrics": {}, "baseline": {}, "status": "unresolved"}

    monkeypatch.setattr(contract, "EngineeringAgent", RecordingAgent)
    monkeypatch.setattr(contract, "configured_reasoner",
                        lambda: SimpleNamespace(identity="zai-org/GLM-5.3-Flash:relay", settings={"provider": "sie"}))
    report = contract.run_contract("sha256:" + "0" * 64, str(tmp_path), output=str(tmp_path / "report.json"),
                                   wall_seconds=1800)
    assert seen["budget"].wall_seconds == 1800
    assert report["provider"] == "sie"
