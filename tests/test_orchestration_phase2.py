import json
import pytest
from migrationproof.orchestration import EngineeringAgent, SQLVerifier, AgentBudget, ActionHistory, Verification
from migrationproof.reasoning import Decision, ModelReply
from migrationproof.repository_tools import RepositoryTools, ToolRefusal


class ScriptedModel:
    identity = "scripted-test-double"

    def __init__(self, decisions):
        self.decisions, self.calls = iter(decisions), []

    def decide(self, messages, *, max_tokens):
        self.calls.append(messages)
        return ModelReply(next(self.decisions), self.identity)


class MemoryVerifier:
    def verify(self, candidate_sql=None):
        passed = candidate_sql == "SELECT 2"
        return Verification(passed, passed, int(passed), 1, "ok" if passed else "wrong_result")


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
