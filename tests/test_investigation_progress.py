import json
from migrationproof.orchestration import EngineeringAgent, AgentBudget
from migrationproof.reasoning import Decision
from migrationproof.repository_tools import RepositoryTools
from test_orchestration_phase2 import ScriptedModel, MemoryVerifier


def repository(tmp_path):
    (tmp_path / "code.py").write_text("value = 1\n")
    return RepositoryTools(tmp_path, readable=["code.py"], editable=["code.py"])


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
