"""The command-line entry point, python -m migrationproof.phase2."""
import json
from dataclasses import asdict
from pathlib import Path

import pytest

from migrationproof.orchestration import EngineeringAgent
from migrationproof.phase2 import main
from migrationproof.reasoning import Decision
from migrationproof.repository_tools import Edit, RepositoryTools

from helpers import MemoryVerifier, ScriptedModel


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


@pytest.mark.parametrize("scenario", ["pass", "forged_diff", "forged_edits", "forged_proof"])
def test_cli_rechecks_reviewed_diff_and_verification_before_writing(tmp_path, monkeypatch, scenario):
    from types import SimpleNamespace
    from migrationproof import phase2 as cli
    from migrationproof.orchestration import Verification
    from migrationproof.repository_tools import digest

    checkout = tmp_path / "target"
    checkout.mkdir()
    source = checkout / "code.py"
    source.write_text("value = 1\n")
    case = SimpleNamespace(readable=("code.py",), editable=("code.py",),
                           revision="a"*40, repository="https://example.invalid/repo")
    monkeypatch.setattr(cli.RepositoryCase, "load", lambda _: case)
    monkeypatch.setattr(cli, "validate_checkout", lambda *args: None)
    monkeypatch.setattr(cli, "_runtime_paths", lambda _: ["code.py"])
    class Verifier:
        events = []
        def __init__(self, root, *args):
            self.root = root
        def set_deadline(self, deadline):
            pass
        def verify(self):
            assert source.read_text() == "value = 1\n"
            assert (self.root / "code.py").read_text() == "value = 2\n"
            passed = scenario != "forged_proof"
            return Verification(passed, passed, int(passed), 1, "result")
    monkeypatch.setattr(cli, "DockerVerifier", Verifier)
    candidate_dir = tmp_path / "candidate"
    candidate_dir.mkdir()
    (candidate_dir / "code.py").write_text(source.read_text())
    candidate = RepositoryTools(candidate_dir, readable=case.readable, editable=case.editable)
    edits = [Edit("code.py", "value = 1", "value = 2")]
    candidate.apply(edits)
    diff = candidate.diff()
    proposal = tmp_path / "proposal.json"
    report_edits = [Edit("code.py", "value = 1", "value = 3")] if scenario == "forged_edits" else edits
    proposal.write_text(json.dumps({"status": "verified_repair", "revision": case.revision,
        "target_fingerprint": candidate.initial_fingerprint, "patch": diff, "edits": [asdict(edit) for edit in report_edits]}))
    output = tmp_path / "result.json"
    code = cli.main(["apply-reviewed", "--case", "unused", "--checkout", str(checkout),
                     "--workspace", str(tmp_path/"work"), "--image", "sha256:"+"b"*64,
                     "--approve-shared-change", "--proposal", str(proposal),
                     "--reviewed-diff-sha256", digest(diff+"changed") if scenario == "forged_diff" else digest(diff),
                     "--output", str(output)])
    report = json.loads(output.read_text())
    if scenario == "pass":
        assert code == 0 and report["verification"]["independent_passed"]
        assert source.read_text() == "value = 2\n"
    else:
        expected = {"forged_diff": "reviewed_diff_digest_mismatch",
                    "forged_edits": "proposal_edits_do_not_match_reviewed_diff",
                    "forged_proof": "reviewed_patch_reverification_failed"}[scenario]
        assert code == 2 and report["diagnostic"] == expected
        assert source.read_text() == "value = 1\n"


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


@pytest.mark.parametrize("scenario", ["pass", "baseline_unavailable", "invalid_probe", "source_timeout", "unrelated_target_error"])
def test_verify_saved_proposal_replays_baseline_and_patch_without_mutating_checkout(tmp_path, monkeypatch, scenario):
    from types import SimpleNamespace
    from migrationproof import phase2 as cli
    from migrationproof.orchestration import Verification
    from migrationproof.repository_tools import digest

    checkout = tmp_path / "checkout"
    checkout.mkdir()
    source = checkout / "code.py"
    source.write_text("value = 1\n")
    case = SimpleNamespace(id="sqlglot-8541", readable=("code.py",), editable=("code.py",),
                           revision="a"*40, repository="https://github.com/example/repo",
                           issue="https://github.com/example/repo/issues/1")
    monkeypatch.setattr(cli.RepositoryCase, "load", lambda _: case)
    monkeypatch.setattr(cli, "validate_checkout", lambda *args: None)
    monkeypatch.setattr(cli, "_runtime_paths", lambda _: ["code.py"])

    candidate_dir = tmp_path / "candidate"
    candidate_dir.mkdir()
    (candidate_dir / "code.py").write_text(source.read_text())
    candidate = RepositoryTools(candidate_dir, readable=case.readable, editable=case.editable)
    edits = [Edit("code.py", "value = 1", "value = 2")]
    candidate.apply(edits)
    proposal = tmp_path / "proposal.json"
    proposal.write_text(json.dumps({
        "status": "verified_repair", "revision": case.revision,
        "repository": case.repository, "issue": case.issue,
        "target_fingerprint": candidate.initial_fingerprint,
        "patch": candidate.diff(), "diff_sha256": digest(candidate.diff()),
        "edits": [asdict(edit) for edit in edits],
    }))

    class Verifier:
        calls = 0
        events = []
        def __init__(self, root, *args):
            self.root = Path(root)
        def set_deadline(self, deadline):
            pass
        def verify(self):
            self.calls += 1
            assert source.read_text() == "value = 1\n"
            if self.calls == 1:
                assert (self.root / "code.py").read_text() == "value = 1\n"
                if scenario == "baseline_unavailable":
                    return Verification(False, False, 0, 1, "container_verifier_unavailable", available=False)
                if scenario in {"invalid_probe", "source_timeout", "unrelated_target_error"}:
                    diagnostic = {"invalid_probe": "invalid_independent_probe_output",
                                  "source_timeout": "source_timeout",
                                  "unrelated_target_error": "target_execution_error"}[scenario]
                    return Verification(False, False, 1, 1, diagnostic,
                                        details={"queries": [{"checks": [{"target_error": "execution_error",
                                                                          "target_error_type": "PermissionError"}]}]},
                                        regression_policy_satisfied=True)
                return Verification(False, False, 1, 1, "typed_results_differ",
                                    details={"queries": [{"checks": [{"passed": False}]}]},
                                    regression_policy_satisfied=True)
            assert (self.root / "code.py").read_text() == "value = 2\n"
            return Verification(True, True, 1, 1, "equivalent_on_supplied_fixtures")
    monkeypatch.setattr(cli, "DockerVerifier", Verifier)
    output = tmp_path / "verification.json"
    code = cli.main(["verify-proposal", "--case", "unused", "--checkout", str(checkout),
                     "--workspace", str(tmp_path / "work"), "--image", "sha256:"+"b"*64,
                     "--proposal", str(proposal), "--output", str(output)])
    report = json.loads(output.read_text())
    expected = "verified_repair" if scenario == "pass" else "unverified_proposal"
    assert code == 0 and report["status"] == expected
    assert report["baseline_reproduced"] is (scenario == "pass")
    assert report["pinned_checkout_modified"] is False
    assert source.read_text() == "value = 1\n"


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


def test_unexpected_json_error_excludes_input_content(tmp_path):
    problem = tmp_path / "broken.json"
    problem.write_text("SECRET_SENTINEL")
    output = tmp_path / "result.json"
    assert main(["run-sql", "--problem", str(problem), "--workspace", str(tmp_path),
                 "--output", str(output)]) == 2
    text = output.read_text()
    report = json.loads(text)
    assert report["diagnostic"] == "invalid_json_input" and report["line"] == 1
    assert report["command"] == "run-sql" and "SECRET_SENTINEL" not in text
