import json
from pathlib import Path
import pytest
from migrationproof.case_runner import RepositoryCase, DockerVerifier
from migrationproof.repository_tools import ToolRefusal


def case():
    return RepositoryCase("sqlglot-8541", "https://github.com/tobymao/sqlglot", "a"*40,
                          "MIT", "https://github.com/tobymao/sqlglot/issues/8541",
                          ("sqlglot/source.py",), ("sqlglot/source.py",),
                          ("tests.dialects.test_sqlite",), "Migration returns wrong values")


def test_unpinned_container_image_refused(tmp_path):
    with pytest.raises(ToolRefusal):
        DockerVerifier(tmp_path, tmp_path.parent, case(), "python:latest")


def test_container_failure_is_unverified(tmp_path, monkeypatch):
    verifier = DockerVerifier(tmp_path, tmp_path.parent, case(), "sha256:"+"a"*64)
    monkeypatch.setattr(verifier, "_run", lambda command: (None, "daemon unavailable"))
    result = verifier.verify()
    assert not result.accepted and not result.independent_passed


def test_untrusted_process_assertion_is_not_proof(tmp_path, monkeypatch):
    verifier = DockerVerifier(tmp_path, tmp_path.parent, case(), "sha256:"+"a"*64)
    monkeypatch.setattr(verifier, "_run", lambda command: (0, json.dumps({"passed": True})))
    result = verifier.verify()
    assert not result.accepted


def test_repository_verifier_disallows_sql_bypass(tmp_path):
    verifier = DockerVerifier(tmp_path, tmp_path.parent, case(), "sha256:"+"a"*64)
    with pytest.raises(ToolRefusal):
        verifier.verify("SELECT 1")


def test_sandbox_command_has_resource_limits_and_no_keys(tmp_path, monkeypatch):
    import io
    import migrationproof.case_runner as module
    captured = {}
    class Process:
        def __init__(self, argv, **kwargs):
            captured.update(argv=argv, **kwargs)
            self.stdout = io.BytesIO(b"bounded output")
        def wait(self, timeout):
            return 0
        def kill(self):
            captured["killed"] = True
    monkeypatch.setenv("SIE_API_KEY", "test-only-never-forward")
    monkeypatch.setenv("MIGRATIONPROOF_MODEL_API_KEY", "test-only-never-forward")
    monkeypatch.setattr(module.subprocess, "Popen", Process)
    monkeypatch.setattr(module.subprocess, "run", lambda *args, **kwargs: None)
    verifier = DockerVerifier(tmp_path, tmp_path.parent, case(), "sha256:"+"a"*64)
    assert verifier._run(["python", "/evaluator/probe.py", "sqlglot-8541"])[0] == 0
    argv = captured["argv"]
    assert argv[argv.index("--network")+1] == "none"
    assert argv[argv.index("--memory")+1] == "512m"
    assert argv[argv.index("--pull")+1] == "never"
    assert "--read-only" in argv and captured["shell"] is False
    assert "SIE_API_KEY" not in captured["env"] and "MIGRATIONPROOF_MODEL_API_KEY" not in captured["env"]


def test_oversized_container_output_is_terminated(tmp_path, monkeypatch):
    import io
    import migrationproof.case_runner as module
    killed = []
    class Process:
        def __init__(self, argv, **kwargs):
            self.stdout = io.BytesIO(b"x"*300_000)
        def wait(self, timeout):
            return 0
        def kill(self):
            killed.append(True)
    monkeypatch.setattr(module.subprocess, "Popen", Process)
    monkeypatch.setattr(module.subprocess, "run", lambda *args, **kwargs: None)
    verifier = DockerVerifier(tmp_path, tmp_path.parent, case(), "sha256:"+"a"*64)
    assert verifier._run(["python", "test.py"])[0] is None
    assert killed
