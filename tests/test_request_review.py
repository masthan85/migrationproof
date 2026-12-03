import json
from pathlib import Path
from unittest.mock import patch
from migrationproof.measurements import summarize
from migrationproof.orchestration import EngineeringAgent, SQLVerifier, Verification
from migrationproof.phase2 import _runtime_paths
from migrationproof.repository_tools import RepositoryTools
from migrationproof.reasoning import Decision
from test_orchestration_phase2 import ScriptedModel, MemoryVerifier


def test_initial_retrieval_is_used_before_first_model_decision():
    class Retriever:
        events = []
        def search(self, query):
            return [{"id": "source-context", "text": "public context"}]
    model = ScriptedModel([Decision("sql", {"sql": "SELECT 2"}, ("source-context",))])
    report = EngineeringAgent(model, MemoryVerifier(), retriever=Retriever()).run({"source_sql": "SELECT 2"})
    assert report["status"] == "verified_repair"
    assert "public context" in model.calls[0][-1]["content"]


def test_failed_initial_retrieval_does_not_spend_model_calls():
    class Retriever:
        events = []
        def search(self, query):
            raise RuntimeError("sensitive provider failure")
    model = ScriptedModel([])
    report = EngineeringAgent(model, MemoryVerifier(), retriever=Retriever()).run({})
    assert report["status"] == "blocked" and not model.calls
    assert "sensitive" not in json.dumps(report)


def test_private_verification_sql_stays_out_of_model_context_and_actions():
    model = ScriptedModel([Decision("stop")])
    report = EngineeringAgent(model, SQLVerifier("SELECT 5/2", "SELECT 5/2")).run({})
    detail = report["baseline"]["details"]
    assert detail["source_sql"] == "SELECT 5/2" and detail["checks"][0]["missing_count"] == 1
    assert "typed_results_differ" in model.calls[0][-1]["content"]
    assert "SELECT 5/2" not in model.calls[0][-1]["content"]
    assert "SELECT 5/2" in json.dumps(report["baseline"]["details"])
    assert "SELECT 5/2" not in json.dumps(report["actions"])


def test_usage_aggregation_keeps_unknown_charges_unknown():
    report = {"actions": [
        {"action": "model", "input_tokens": 10, "output_tokens": 3, "seconds": 0.1,
         "provider_usage": {"credits_debited_decimal": "0.25"}},
        {"action": "model_failure", "input_tokens": None, "output_tokens": None, "seconds": 0.2}],
        "retrieval_events": [{"action": "embed", "cache_hit": False, "usage": {"input_tokens": 4,
                              "credits_charged_decimal": "0.125"}},
                             {"action": "embed", "cache_hit": True, "usage": {"credits_charged": 99}}]}
    result = summarize(report)
    assert result["model_input_tokens"] is None and result["sie_credits"] is None
    assert result["observed_sie_credits"] == "0.375"
    assert result["retrieval_provider_calls"] == 1 and result["cost_usd"] is None


def test_binary_runtime_files_can_be_fingerprinted(tmp_path):
    (tmp_path / "asset.bin").write_bytes(b"\xff\x00\xfe")
    tools = RepositoryTools(tmp_path, readable=["asset.bin"])
    assert len(tools.fingerprint()) == 64


def test_tracked_submodule_directory_is_not_copied_as_a_file(tmp_path):
    (tmp_path / "source.py").write_text("pass\n")
    (tmp_path / "submodule").mkdir()
    class Result:
        stdout = b"source.py\x00submodule\x00"
    with patch("migrationproof.phase2.subprocess.run", return_value=Result()):
        assert _runtime_paths(tmp_path) == ["source.py"]


def test_expired_retrieval_deadline_prevents_provider_calls(tmp_path):
    import time
    import pytest
    from migrationproof.context import ContextRetriever, index_repository
    from migrationproof.repository_tools import ToolRefusal
    from test_context_phase2 import Service
    (tmp_path / "code.py").write_text("# division\n")
    evidence = index_repository(tmp_path, ["code.py"], repository="https://github.com/example/repo", revision="a"*40)
    service = Service()
    retriever = ContextRetriever(evidence, mode="sie_embeddings", service=service)
    retriever.set_deadline(time.monotonic()-1)
    with pytest.raises(ToolRefusal, match="time_budget"):
        retriever.search("division")
    assert service.encodes == 0


def test_failed_provider_call_has_unknown_usage_not_zero(tmp_path):
    from migrationproof.context import ContextRetriever, index_repository
    class Failed:
        def encode(self, text):
            raise RuntimeError("provider request failed")
    (tmp_path / "code.py").write_text("# division\n")
    evidence = index_repository(tmp_path, ["code.py"], repository="https://github.com/example/repo", revision="a"*40)
    retriever = ContextRetriever(evidence, mode="sie_embeddings", service=Failed())
    report = EngineeringAgent(ScriptedModel([]), MemoryVerifier(), retriever=retriever).run({})
    assert report["status"] == "blocked"
    assert report["metrics"]["retrieval_provider_calls"] == 1
    assert report["metrics"]["retrieval_input_tokens"] is None
    assert report["metrics"]["sie_credits"] is None
    assert report["metrics"]["retrieval_latency_seconds"] > 0
