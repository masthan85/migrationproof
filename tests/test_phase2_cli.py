import json
from dataclasses import asdict
from pathlib import Path
import pytest
from migrationproof.phase2 import main
from migrationproof.repository_tools import RepositoryTools, Edit
from migrationproof.orchestration import EngineeringAgent, AgentBudget
from migrationproof.reasoning import Decision
from test_orchestration_phase2 import ScriptedModel, MemoryVerifier


def test_cli_missing_model_writes_redacted_blocker(tmp_path, monkeypatch):
    monkeypatch.delenv("MIGRATIONPROOF_MODEL_ENDPOINT", raising=False)
    monkeypatch.delenv("SIE_API_KEY", raising=False)
    monkeypatch.setenv("MIGRATIONPROOF_REASONING_PROVIDER", "sie")
    problem, output = tmp_path / "problem.json", tmp_path / "result.json"
    problem.write_text(json.dumps({"source_sql": "SELECT 5/2", "target_sql": "SELECT 5/2"}))
    assert main(["run-sql", "--problem", str(problem), "--output", str(output),
                 "--workspace", str(tmp_path / "work")]) == 2
    report = json.loads(output.read_text())
    assert report["status"] == "blocked" and report["diagnostic"] == "reasoning_sie_key_unavailable"


def test_cli_human_approval_flag_is_required(tmp_path):
    output = tmp_path / "refusal.json"
    manifest = Path(__file__).parents[1] / "cases/repository/sqlglot-8541.json"
    assert main(["apply-reviewed", "--case", str(manifest), "--output", str(output),
                 "--workspace", str(tmp_path / "work")]) == 2
    assert json.loads(output.read_text())["diagnostic"] == "explicit_approval_proposal_and_target_required"


def test_review_proposal_round_trips_exact_changes(tmp_path):
    source, target = tmp_path / "source", tmp_path / "target"
    source.mkdir()
    target.mkdir()
    original = "def calculate():\n    return 1\n"
    for directory in (source, target):
        (directory / "code.py").write_text(original)
    source_tools = RepositoryTools(source, readable=["code.py"], editable=["code.py"])
    source_tools.apply([Edit("code.py", "return 1", "return 2")])
    proposal = source_tools.review_edits()
    target_tools = RepositoryTools(target, readable=["code.py"], editable=["code.py"])
    target_tools.apply(proposal)
    assert source_tools.read("code.py") == target_tools.read("code.py")


def test_registered_cases_are_pinned_and_not_qualified():
    from migrationproof.case_runner import RepositoryCase
    manifests = list((Path(__file__).parents[1] / "cases/repository").glob("*.json"))
    assert len(manifests) == 3
    for manifest in manifests:
        case = RepositoryCase.load(manifest)
        assert len(case.revision) == 40 and case.licence == "MIT" and not case.qualified
        assert all(not path.startswith("tests/") for path in case.editable)


def test_line_read_and_literal_find_without_retrieval(tmp_path):
    (tmp_path / "code.py").write_text("first\ndef divide():\n    return 1\n")
    tools = RepositoryTools(tmp_path, readable=["code.py"])
    model = ScriptedModel([Decision("find", {"path": "code.py", "query": "divide"}),
                           Decision("read", {"path": "code.py", "start_line": 2, "end_line": 3}), Decision("stop")])
    result = EngineeringAgent(model, MemoryVerifier(), repository=tools).run({})
    assert '"line": 2' in model.calls[1][-1]["content"]
    assert "def divide" in json.dumps(model.calls[2]) and result["status"] == "unresolved"
