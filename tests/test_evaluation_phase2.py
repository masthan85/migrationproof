from migrationproof.evaluation import compare
from migrationproof.orchestration import Verification
from migrationproof.reasoning import Decision
from test_orchestration_phase2 import ScriptedModel, MemoryVerifier


def test_blocked_conditions_not_fabricated_as_measurements():
    def unavailable(*args):
        raise RuntimeError("missing model configuration")
    report = compare(["case"], unavailable, modes=("none", "sie_rerank"), repeats=2)
    assert len(report["trials"]) == 4
    assert report["summary"]["none"]["sample_size"] == 0
    assert report["summary"]["sie_rerank"]["success_rate"] is None


def test_repeated_trials_get_fresh_state_and_fixed_controls():
    calls = []
    def factory(case, mode, trial):
        calls.append((case, mode, trial))
        return {"problem": {"source": "same input"}, "verifier": MemoryVerifier(),
                "model": ScriptedModel([Decision("sql", {"sql": "SELECT 2"})]),
                "controls": {"editable": [], "tool_policy": "same"}}
    report = compare(["case"], factory, modes=("none",), repeats=2)
    assert report["summary"]["none"]["sample_size"] == 2
    assert report["summary"]["none"]["successes"] == 2
    assert len(calls) == 2 and report["qualifying_repository_cases"] == 0


def test_changed_problem_is_rejected_between_trials():
    def factory(case, mode, trial):
        return {"problem": {"changed": trial}, "verifier": MemoryVerifier(),
                "model": ScriptedModel([Decision("sql", {"sql": "SELECT 2"})])}
    report = compare(["case"], factory, modes=("none",), repeats=2)
    assert report["trials"][1]["status"] == "blocked"
