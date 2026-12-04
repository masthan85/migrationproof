"""The bounded agent loop: decisions, verifier feedback, investigation limits and audit history."""
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from migrationproof.measurements import summarize
from migrationproof.orchestration import ActionHistory, AgentBudget, EngineeringAgent, SQLVerifier, Verification
from migrationproof.phase2 import _runtime_paths
from migrationproof.reasoning import Decision, SIEModel
from migrationproof.repository_tools import RepositoryTools, ToolRefusal

from helpers import Client, MemoryVerifier, ScriptedModel, Service, repository, response


# Decisions, retries, hidden verifier details and the audit hash chain.


def test_retry_observes_failure_and_requires_verification():
    model = ScriptedModel([Decision("sql", {"sql": "SELECT 3"}), Decision("sql", {"sql": "SELECT 2"})])
    result = EngineeringAgent(model, MemoryVerifier()).run({"task": "repair"})
    assert result["status"] == "verified_repair" and result["attempts"] == 2
    assert "wrong_result" in json.dumps(model.calls[-1])
    assert ActionHistory.valid(result["actions"])
    assert result["usage"]["input_tokens"] is None


def test_hidden_verifier_details_stay_out_of_model_context_but_in_report():
    class DetailedVerifier:
        def verify(self, candidate_sql=None):
            return Verification(False, False, None, 2, details={
                "queries": [{"source_sql": "SECRET_HIDDEN_PROBE_SQL", "target_sql": "SELECT secret"}],
                "schema": {"expected_secret_column": "hidden"},
                "failed_tests": [{"test": "SECRET_ASSERTION", "assertion": "secret fixture value"}],
            }, regression_suite_status="failed", regression_failures=1,
               diagnostic="secret assertion from a private probe")

    model = ScriptedModel([Decision("sql", {"sql": "SELECT 1"}), Decision("stop")])
    result = EngineeringAgent(model, DetailedVerifier()).run({"task": "repair"})
    prompts = json.dumps(model.calls)
    assert "SECRET_HIDDEN_PROBE_SQL" not in prompts
    assert "expected_secret_column" not in prompts and "SECRET_ASSERTION" not in prompts
    assert "secret assertion from a private probe" not in prompts
    assert "verification_failed" in prompts
    assert "SECRET_HIDDEN_PROBE_SQL" in json.dumps(result["verification"]["details"])
    assert result["verification"]["regression_suite_status"] == "failed"


def test_end_to_end_sql_uses_real_independent_engines():
    model = ScriptedModel([Decision("sql", {"sql": "SELECT 5 // NULLIF(2,0)"})])
    result = EngineeringAgent(model, SQLVerifier("SELECT 5/2", "SELECT 5/2")).run(
        {"source_sql": "SELECT 5/2", "target_sql": "SELECT 5/2"})
    assert result["status"] == "verified_repair"
    assert result["verification"]["independent_passed"]


def test_asserted_success_never_overrides_failed_verification():
    model = ScriptedModel([Decision("stop", {"claim": "fixed"})])
    result = EngineeringAgent(model, MemoryVerifier()).run({"task": "repair"})
    assert result["status"] == "unresolved" and result["attempts"] == 0


def test_unsafe_tool_action_is_audited_and_refused():
    model = ScriptedModel([Decision("shell", {"command": "delete files"}), Decision("stop")])
    result = EngineeringAgent(model, MemoryVerifier()).run({"task": "repair"})
    assert result["status"] == "unresolved"
    assert any(e.get("outcome") == "refused" for e in result["actions"])
    assert "delete files" not in json.dumps(result["actions"])


def test_retry_budget_stops_unsuccessful_agent():
    model = ScriptedModel([Decision("sql", {"sql": "SELECT 3"})]*3)
    result = EngineeringAgent(model, MemoryVerifier(), budget=AgentBudget(max_attempts=2)).run({})
    assert result["attempts"] == 2 and len(model.calls) == 2
    assert result["status"] == "unresolved"


def test_model_failure_is_sanitized():
    class Failed:
        identity = "unavailable-model"
        def decide(self, *args, **kwargs):
            raise RuntimeError("private provider data")
    result = EngineeringAgent(Failed(), MemoryVerifier()).run({})
    assert result["error"] == "model_request_failed"
    assert "private provider data" not in json.dumps(result)


def test_repository_patch_verification_and_test_protection(tmp_path):
    path = tmp_path / "code.py"
    path.write_text("value = 1\n")
    tools = RepositoryTools(tmp_path, readable=["code.py"], editable=["code.py"])
    class FileVerifier:
        def verify(self, candidate_sql=None):
            passed = path.read_text() == "value = 2\n"
            return Verification(passed, passed, int(passed), 1, "fixture-only verifier")
    model = ScriptedModel([Decision("read", {"path": "code.py"}),
                           Decision("patch", {"edits": [{"path": "code.py", "old": "1", "new": "2"}]})])
    result = EngineeringAgent(model, FileVerifier(), repository=tools, action_scope="repository").run({})
    assert result["status"] == "verified_repair" and "+value = 2" in result["patch"]


def test_failed_repository_patch_schedules_correction_before_more_investigation(tmp_path):
    (tmp_path / "code.py").write_text("value = 1\n")
    tools = RepositoryTools(tmp_path, readable=["code.py"], editable=["code.py"])

    class FailedFileVerifier:
        def verify(self, candidate_sql=None):
            return Verification(False, False, None, 1, "upstream_regressions_failed",
                                regression_suite_status="failed", regression_failures=1)

    class CapabilityRecordingModel(ScriptedModel):
        def __init__(self, decisions):
            super().__init__(decisions)
            self.capabilities = []

        def set_capabilities(self, capabilities):
            self.capabilities.append(set(capabilities))

    model = CapabilityRecordingModel([
        Decision("read", {"path": "code.py"}),
        Decision("patch", {"edits": [{"path": "code.py", "old": "1", "new": "2"}]}),
        Decision("stop"),
    ])
    result = EngineeringAgent(model, FailedFileVerifier(), repository=tools,
                              action_scope="repository",
                              budget=AgentBudget(max_steps=5, max_attempts=2)).run({})

    assert result["status"] == "unresolved"
    assert result["attempts"] == 1
    assert len(model.calls) == 3
    assert model.capabilities[-1] == {"patch", "stop"}
    task = json.loads(model.calls[2][1]["content"])
    state = json.loads(model.calls[2][2]["content"])
    assert "independent verifier rejected" in task["next_step_guidance"]
    assert state["observations"][-1]["verification"]["regression_failures"] == 1
    followup = json.dumps(model.calls[2])
    assert "failed_test_ids" not in followup and "source_sql" not in followup
    assert any(event.get("reason") == "candidate_verification_failed"
               for event in result["actions"])


def test_agent_cannot_receive_shared_workspace(tmp_path):
    (tmp_path / "code.py").write_text("pass\n")
    tools = RepositoryTools(tmp_path, readable=["code.py"], shared=True)
    with pytest.raises(ToolRefusal):
        EngineeringAgent(ScriptedModel([]), MemoryVerifier(), repository=tools)


def test_fabricated_evidence_cannot_authorize_patch():
    model = ScriptedModel([Decision("sql", {"sql": "SELECT 2"}, ("fabricated",)), Decision("stop")])
    result = EngineeringAgent(model, MemoryVerifier()).run({})
    assert result["status"] == "unresolved" and result["attempts"] == 0


def test_hash_chain_detects_modification():
    history = ActionHistory()
    history.add("tool", outcome="refused")
    assert ActionHistory.valid(history.events)
    history.events[0]["outcome"] = "approved"
    assert not ActionHistory.valid(history.events)


def test_model_context_is_bounded():
    model = ScriptedModel([Decision("stop")])
    budget = AgentBudget(context_chars=3000)
    result = EngineeringAgent(model, MemoryVerifier(), budget=budget).run({"task": "a"*10000})
    assert result["error"] == "task_context_budget_exceeded" and not model.calls


# Read-before-patch and the single-decision investigation probe.


def test_patch_requires_source_inspection_for_all_providers(tmp_path):
    (tmp_path / "code.py").write_text("value = 1\n")
    tools = RepositoryTools(tmp_path, readable=["code.py"], editable=["code.py"])
    model = ScriptedModel([Decision("patch", {"edits": [{"path": "code.py", "old": "1", "new": "2"}]}), Decision("stop")])
    report = EngineeringAgent(model, MemoryVerifier(), repository=tools, action_scope="repository").run({})
    assert report["attempts"] == 0 and not report["source_inspected"]
    assert tools.read("code.py") == "value = 1\n"
    assert "source_inspection_required" in model.calls[1][-1]["content"]


def test_native_patch_capability_unlocks_only_after_editable_read(tmp_path):
    (tmp_path / "code.py").write_text("value = 1\n")
    tools = RepositoryTools(tmp_path, readable=["code.py"], editable=["code.py"])
    class Client:
        def __init__(self):
            self.calls = []
        def chat_completions(self, model, messages, **kwargs):
            self.calls.append({t["function"]["name"] for t in kwargs["tools"]})
            return response("read", {"path": "code.py"}) if len(self.calls) == 1 else response("stop", {})
    client = Client()
    report = EngineeringAgent(SIEModel(client=client), MemoryVerifier(), repository=tools, action_scope="repository").run({})
    assert "patch" not in client.calls[0] and "patch" in client.calls[1]
    assert report["source_inspected"]


def test_readonly_probe_makes_one_reasoning_call_and_no_patch(tmp_path, monkeypatch):
    import migrationproof.phase2 as cli
    (tmp_path / "code.py").write_text("value = 1\n")
    tools = RepositoryTools(tmp_path, readable=["code.py"], editable=["code.py"])
    model = ScriptedModel([Decision("read", {"path": "code.py"})])
    monkeypatch.setattr(cli, "repository_setup", lambda *args: {"model": model, "repository": tools,
        "verifier": MemoryVerifier(), "retriever": None, "problem": {}})
    manifest = Path(__file__).parents[1] / "cases/repository/sqlglot-8541.json"
    output = tmp_path / "probe.json"
    code = cli.main(["probe-repository", "--case", str(manifest), "--checkout", str(tmp_path),
                     "--image", "sha256:"+"a"*64, "--output", str(output), "--workspace", str(tmp_path/"work")])
    report = json.loads(output.read_text())
    assert code == 0 and report["status"] == "investigation_ready" and report["probe_only"]
    assert len(model.calls) == 1 and report["attempts"] == 0 and tools.diff() == ""


# Step budgets, find identity and repeated-investigation limits.


def test_find_returns_request_identity_and_remaining_budget(tmp_path):
    model = ScriptedModel([Decision("find", {"path": "code.py", "query": "missing"}), Decision("stop")])
    EngineeringAgent(model, MemoryVerifier(), repository=repository(tmp_path), action_scope="repository").run({})
    data = json.loads(model.calls[1][-1]["content"])
    result = data["observations"][-1]
    assert result == {"action": "find", "path": "code.py", "query": "missing", "matches": []}
    assert data["step"] == 2 and data["remaining_steps"] == 10


def test_identical_investigation_stops_after_three_calls(tmp_path):
    model = ScriptedModel([Decision("find", {"path": "code.py", "query": "missing"})]*12)
    report = EngineeringAgent(model, MemoryVerifier(), repository=repository(tmp_path), action_scope="repository").run({})
    assert report["error"] == "repeated_investigation_without_progress"
    assert report["attempts"] == 0 and report["patch"] == "" and len(model.calls) == 3
    assert "identical_investigation_repeated" in model.calls[2][-1]["content"]


def test_distinct_actions_exhaust_steps_with_explicit_diagnostic(tmp_path):
    model = ScriptedModel([Decision("find", {"path": "code.py", "query": q}) for q in ("value", "other")])
    report = EngineeringAgent(model, MemoryVerifier(), repository=repository(tmp_path), action_scope="repository",
        budget=AgentBudget(max_steps=2, max_attempts=1)).run({})
    assert report["status"] == "unresolved" and report["error"] == "step_budget_exhausted"
    assert len(model.calls) == 2 and report["attempts"] == 0


def test_completed_inspection_is_not_requested_again_and_patch_can_verify(tmp_path):
    from migrationproof.orchestration import Verification
    tools = repository(tmp_path)
    class Verifier:
        def verify(self, candidate_sql=None):
            passed = tools.read('code.py') == 'value = 2\n'
            return Verification(passed, passed, int(passed), 1, 'ok' if passed else 'wrong_result')
    model = ScriptedModel([Decision('read', {'path': 'code.py'}),
        Decision('patch', {'edits': [{'path': 'code.py', 'old': 'value = 1', 'new': 'value = 2'}]})])
    report = EngineeringAgent(model, Verifier(), repository=tools, action_scope='repository').run({})
    assert 'required_first_step' in json.loads(model.calls[0][1]['content'])
    next_task = json.loads(model.calls[1][1]['content'])
    assert 'required_first_step' not in next_task and 'next_step_guidance' in next_task
    assert report['status'] == 'verified_repair' and report['attempts'] == 1
    assert report['verification']['independent_passed'] and 'error' not in report


def test_repeated_refused_actions_stop_without_writing(tmp_path):
    tools = repository(tmp_path)
    model = ScriptedModel([Decision('read', {'path': '../outside.py'})]*12)
    report = EngineeringAgent(model, MemoryVerifier(), repository=tools, action_scope='repository').run({})
    assert report['error'] == 'repeated_tool_refusal' and len(model.calls) == 3
    assert tools.diff() == '' and report['attempts'] == 0


def test_real_sdk_multiturn_read_find_patch_preserves_protocol_and_verification(tmp_path):
    import httpx
    from sie_sdk import SIEClient
    from migrationproof.reasoning import SIEModel
    from migrationproof.orchestration import Verification
    tools = repository(tmp_path)
    requests = []
    replies = [response('read', {'path': 'code.py'}),
               response('find', {'path': 'code.py', 'query': 'value'}),
               response('patch', {'edits': [{'path': 'code.py', 'old': 'value = 1', 'new': 'value = 2'}]})]
    def handler(request):
        body = json.loads(request.content)
        requests.append(body)
        assert 'reasoning_effort' not in body and 'thinking' not in body
        assert body['max_completion_tokens'] == 4096
        return httpx.Response(200, json=replies[len(requests)-1], request=request)
    class Verifier:
        def verify(self, candidate_sql=None):
            passed = tools.read('code.py') == 'value = 2\n'
            return Verification(passed, passed, int(passed), 1, 'ok' if passed else 'wrong_result')
    with httpx.Client(base_url='https://example.invalid', transport=httpx.MockTransport(handler)) as http:
        client = SIEClient(api_key='test-placeholder', base_url='https://example.invalid', http_client=http)
        report = EngineeringAgent(SIEModel(client=client, timeout=150), Verifier(), repository=tools,
            action_scope='repository', budget=AgentBudget(max_output_tokens=4096)).run({})
    assert len(requests) == 3 and report['status'] == 'verified_repair'
    first_tools = {t['function']['name'] for t in requests[0]['tools']}
    second_tools = {t['function']['name'] for t in requests[1]['tools']}
    assert 'patch' not in first_tools and 'patch' in second_tools
    observations = json.loads(requests[2]['messages'][-1]['content'])['observations']
    assert observations[-1]['path'] == 'code.py' and observations[-1]['query'] == 'value'
    assert report['verification']['independent_passed'] and report['attempts'] == 1


def test_native_instruction_respects_completed_inspection(tmp_path):
    # The adapter's appended system instruction must not reintroduce the
    # investigation-only instruction removed by the orchestrator's phase switch.
    from migrationproof.reasoning import SIEModel
    client = Client(response('stop', {}))
    SIEModel(client=client).decide([{'role': 'system', 'content': 'policy'},
        {'role': 'user', 'content': 'Source inspection completed. Propose a patch when ready.'}], max_tokens=4096)
    system = client.calls[0][1][0]['content']
    assert 'current task phase' in system and 'Once source inspection is complete' in system
    assert 'retrieve context before planning' not in system


# Initial retrieval, private verification SQL, usage aggregation and runtime copies.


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
        stdout = b"100644 abc 0\tsource.py\x00160000 def 0\tsubmodule\x00120000 aaa 0\tlinked.py\x00"
    with patch("migrationproof.phase2.subprocess.run", return_value=Result()):
        assert _runtime_paths(tmp_path) == ["source.py"]


def test_expired_retrieval_deadline_prevents_provider_calls(tmp_path):
    import time
    import pytest
    from migrationproof.context import ContextRetriever, index_repository
    from migrationproof.repository_tools import ToolRefusal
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
