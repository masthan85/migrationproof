import json
import os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest

from migrationproof import artifacts, doctor, phase2
from migrationproof.orchestration import ActionHistory, EngineeringAgent
from migrationproof.reasoning import SIEModel
from migrationproof.repository_tools import isolated_copy, RepositoryTools, Edit
from helpers import MemoryVerifier


@pytest.mark.parametrize("status", [401, 403, 429, 503])
def test_provider_refusal_stops_without_revealing_credentials(status, monkeypatch):
    secret = "SENTINEL_PRIVATE_TOKEN"
    monkeypatch.setenv("SIE_API_KEY", secret)
    error = RuntimeError("Authorization: Bearer " + secret)
    error.status_code = status
    client = Mock()
    client.chat_completions.side_effect = error
    report = EngineeringAgent(SIEModel(client=client), MemoryVerifier()).run({})
    assert report["error"] == "model_request_failed"
    assert report["error_details"]["http_status"] == status
    assert client.chat_completions.call_count == 1
    assert secret not in json.dumps(report)


def test_doctor_exposes_only_credential_presence(tmp_path, monkeypatch):
    monkeypatch.setenv("SIE_API_KEY", "secret-only-in-environment")
    monkeypatch.setattr(doctor, "command_ok", lambda cmd: "")
    report = doctor.inspect(tmp_path/"w", tmp_path/"e", "absent-image")
    assert not report["ready"] and report["sie_credential_present"]
    assert report["checks"]["workspace_writable"] and not report["checks"]["image_available"]
    assert "secret-only-in-environment" not in json.dumps(report)


def test_atomic_report_preserves_previous_result_on_disk_error(tmp_path, monkeypatch):
    report = tmp_path/"record.json"
    artifacts.atomic_text(report, '{"trial":1}')
    def full(*args):
        raise OSError("disk full")
    monkeypatch.setattr(artifacts.os, "fsync", full)
    with pytest.raises(OSError):
        artifacts.atomic_text(report, '{"trial":2}')
    assert json.loads(report.read_text()) == {"trial": 1}
    assert list(tmp_path.iterdir()) == [report]


def test_private_runs_are_isolated_and_cache_replacements_are_complete(tmp_path):
    source = tmp_path/"source"
    source.mkdir()
    (source/"file.py").write_text("one\n")
    def worker(number):
        root = isolated_copy(source, tmp_path, ["file.py"])
        repo = RepositoryTools(root, readable=["file.py"], editable=["file.py"])
        repo.apply([Edit("file.py", "one", str(number))])
        history = ActionHistory()
        history.add("run", index=number)
        artifacts.atomic_text(tmp_path/"cache.json", json.dumps(history.events))
        return root, history.events
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(worker, range(2)))
    assert results[0][0] != results[1][0]
    assert (source/"file.py").read_text() == "one\n"
    assert ActionHistory.valid(json.loads((tmp_path/"cache.json").read_text()))
    for n,(root, history) in enumerate(results):
        assert (root/"file.py").read_text() == str(n)+"\n" and ActionHistory.valid(history)
        if os.name == "posix":
            assert root.parent.stat().st_mode & 0o777 == 0o700
            assert root.stat().st_mode & 0o005 == 0o005
            assert (root/"file.py").stat().st_mode & 0o004


def test_interrupted_run_has_no_approval_and_retains_partial_chain(tmp_path, monkeypatch):
    def interrupted(*args, **kwargs):
        class Agent:
            def run(self, problem):
                history = ActionHistory(kwargs["audit_checkpoint"])
                history.add("baseline")
                raise KeyboardInterrupt
        return Agent()
    monkeypatch.setattr(phase2, "EngineeringAgent", interrupted)
    monkeypatch.setattr(phase2, "repository_setup", lambda *args: dict.fromkeys(
        ("model", "verifier", "repository", "retriever", "problem")))
    path = tmp_path/"result.json"
    code = phase2.main(["run-repository", "--case", "cases/repository/sqlglot-8541.json",
                        "--checkout", str(tmp_path), "--workspace", str(tmp_path), "--image", "unused",
                        "--output", str(path)])
    report = json.loads(path.read_text())
    assert code == 130 and report["status"] == "interrupted"
    assert ActionHistory.valid(report["actions"]) and len(report["actions"]) == 1
    assert "patch" not in report


@pytest.mark.skipif(os.name != "posix", reason="POSIX mode bits")
def test_restrictive_umask_keeps_private_parent_and_readable_patch(tmp_path):
    source = tmp_path / "original"
    (source / "sub").mkdir(parents=True)
    (source / "sub/x").write_text("old")
    previous = os.umask(0o077)
    try:
        root = isolated_copy(source, tmp_path, ["sub/x"])
        repo = RepositoryTools(root, readable=["sub/x"], editable=["sub/x"])
        repo.apply([Edit("sub/x", "old", "new")])
    finally:
        os.umask(previous)
    assert root.parent.stat().st_mode & 0o077 == 0
    assert (root/"sub").stat().st_mode & 0o005 == 0o005
    assert (root/"sub/x").stat().st_mode & 0o007 == 0o004


def test_interrupt_during_approval_verification_preserves_target(tmp_path, monkeypatch):
    import hashlib
    from types import SimpleNamespace
    from dataclasses import asdict
    checkout = tmp_path/"checkout"
    checkout.mkdir()
    (checkout/"x").write_text("old")
    case = SimpleNamespace(readable=["x"], editable=["x"], revision="a"*40)
    monkeypatch.setattr(phase2.RepositoryCase, "load", lambda _: case)
    monkeypatch.setattr(phase2, "validate_checkout", lambda *args: None)
    monkeypatch.setattr(phase2, "_runtime_paths", lambda _: ["x"])
    candidate = isolated_copy(checkout, tmp_path, ["x"])
    tools = RepositoryTools(candidate, readable=["x"], editable=["x"])
    edit = Edit("x", "old", "new")
    tools.apply([edit])
    patch = tools.diff()
    proposal = tmp_path/"proposal.json"
    proposal.write_text(json.dumps({"status":"verified_repair", "revision":case.revision, "patch":patch,
                                    "edits":[asdict(edit)], "target_fingerprint":tools.initial_fingerprint}))
    verifier = Mock()
    verifier.verify.side_effect = KeyboardInterrupt
    monkeypatch.setattr(phase2, "DockerVerifier", lambda *args: verifier)
    output = tmp_path/"approval.json"
    rc = phase2.main(["apply-reviewed","--case","fixture","--checkout",str(checkout),
                      "--workspace",str(tmp_path),"--image","fixture","--proposal",str(proposal),
                      "--approve-shared-change","--reviewed-diff-sha256",hashlib.sha256(patch.encode()).hexdigest(),
                      "--output",str(output)])
    assert rc == 130 and json.loads(output.read_text())["status"] == "interrupted"
    assert (checkout/"x").read_text() == "old"
