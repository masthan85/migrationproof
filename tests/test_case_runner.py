"""Repository cases, the Docker verifier and upstream regression accounting."""
import json
from pathlib import Path

import pytest

from migrationproof.case_runner import DockerVerifier, RepositoryCase
from migrationproof.repository_tools import ToolRefusal


# Case manifests and the fail-closed Docker verifier.


def case_8541():
    return RepositoryCase("sqlglot-8541", "https://github.com/tobymao/sqlglot", "a"*40,
                          "MIT", "https://github.com/tobymao/sqlglot/issues/8541",
                          ("sqlglot/source.py",), ("sqlglot/source.py",),
                          ("tests.dialects.test_sqlite",), "Migration returns wrong values")


def test_unpinned_container_image_refused(tmp_path):
    with pytest.raises(ToolRefusal):
        DockerVerifier(tmp_path, tmp_path.parent, case_8541(), "python:latest")


def test_container_failure_is_unverified(tmp_path, monkeypatch):
    verifier = DockerVerifier(tmp_path, tmp_path.parent, case_8541(), "sha256:"+"a"*64)
    monkeypatch.setattr(verifier, "_run", lambda command: (None, "daemon unavailable"))
    result = verifier.verify()
    assert not result.accepted and not result.independent_passed


def test_untrusted_process_assertion_is_not_proof(tmp_path, monkeypatch):
    verifier = DockerVerifier(tmp_path, tmp_path.parent, case_8541(), "sha256:"+"a"*64)
    monkeypatch.setattr(verifier, "_run", lambda command: (0, json.dumps({"passed": True})))
    result = verifier.verify()
    assert not result.accepted


def test_repository_verifier_disallows_sql_bypass(tmp_path):
    verifier = DockerVerifier(tmp_path, tmp_path.parent, case_8541(), "sha256:"+"a"*64)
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
    verifier = DockerVerifier(tmp_path, tmp_path.parent, case_8541(), "sha256:"+"a"*64)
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
    verifier = DockerVerifier(tmp_path, tmp_path.parent, case_8541(), "sha256:"+"a"*64)
    assert verifier._run(["python", "test.py"])[0] is None
    assert killed


# Assertions that encoded the defect and that upstream itself rewrote in its fix must not make a
# correct repair unverifiable. Everything else in the suite must still pass.


MIN_ASSERTION = "tests.dialects.test_sqlite.TestSQLite.test_sqlite [postgres -> SELECT MIN(a, b) FROM t]"
MAX_ASSERTION = "tests.dialects.test_sqlite.TestSQLite.test_sqlite [postgres -> SELECT MAX(a, b) FROM t]"
def coalesced_extrema():
    names = ("a", "b", "c", "d", "e")
    translations = []
    for arity in range(2, 6):
        args = names[:arity]
        coalesced = ["COALESCE(" + ", ".join(args[offset:] + args[:offset]) + ")"
                     for offset in range(arity)]
        translations.extend(f"SELECT {fn}({', '.join(coalesced)}) FROM t" for fn in ("MAX", "MIN"))
    return translations


CORRECT = coalesced_extrema()


def case_8315(superseded=(MIN_ASSERTION, MAX_ASSERTION)):
    return RepositoryCase("sqlglot-8315", "https://github.com/tobymao/sqlglot", "a"*40, "MIT",
                          "https://github.com/tobymao/sqlglot/issues/8315",
                          ("sqlglot/generators/sqlite.py",), ("sqlglot/generators/sqlite.py",),
                          ("tests.dialects.test_sqlite",), "GREATEST/LEAST NULL semantics",
                          superseded_assertions=tuple(superseded),
                          superseded_by="https://github.com/tobymao/sqlglot/pull/8320")


def failure(kind, assertion):
    test_id, description = assertion.split(" [", 1)
    method = test_id.rsplit(".", 1)[1]
    return (f"{'='*70}\n{kind}: {method} ({test_id}) [{description}\n{'-'*70}\n"
            "Traceback (most recent call last):\nAssertionError: 'new' != 'old'\n\n")


def unittest_output(*failures):
    summary = "OK" if not failures else "FAILED (" + ", ".join(
        f"{name}={count}" for name, count in (("failures", sum(f[0] == "FAIL" for f in failures)),
                                              ("errors", sum(f[0] == "ERROR" for f in failures))) if count) + ")"
    return "".join(failure(*f) for f in failures) + f"{'-'*70}\nRan 13 tests in 0.103s\n\n{summary}\n"


def verifier(tmp_path, monkeypatch, regression_text, translations=CORRECT, the_case=None):
    instance = DockerVerifier(tmp_path / "repo", tmp_path / "evaluator", the_case or case_8315(), "sha256:"+"a"*64)

    def run(command):
        if command[1] == "/evaluator/probe.py":
            return 0, json.dumps({"translations": translations})
        return (0 if regression_text.rstrip().endswith("OK") else 1), regression_text

    monkeypatch.setattr(instance, "_run", run)
    return instance


def test_only_superseded_assertions_are_reported_as_explicit_exceptions(tmp_path, monkeypatch):
    text = unittest_output(("FAIL", MIN_ASSERTION), ("FAIL", MAX_ASSERTION))
    result = verifier(tmp_path, monkeypatch, text).verify()
    assert result.accepted and result.independent_passed, (result.diagnostic, result.details)
    assert result.regression_passed is None and result.regression_total == 13
    assert result.regression_suite_status == "passed_with_justified_exceptions"
    assert result.regression_failures == 0
    assert set(result.regression_exceptions) == {MIN_ASSERTION, MAX_ASSERTION}
    assert result.details["superseded_assertions_failed"] == sorted([MIN_ASSERTION, MAX_ASSERTION])


def test_any_other_failure_still_fails_the_regression_check(tmp_path, monkeypatch):
    other = "tests.dialects.test_sqlite.TestSQLite.test_sqlite [postgres -> SELECT ABS(a) FROM t]"
    text = unittest_output(("FAIL", MIN_ASSERTION), ("FAIL", other))
    result = verifier(tmp_path, monkeypatch, text).verify()
    assert not result.accepted and result.regression_passed is None
    assert result.regression_suite_status == "failed" and result.regression_failures == 1
    assert result.regression_exceptions == (MIN_ASSERTION,)


def test_an_error_is_never_treated_as_a_superseded_assertion(tmp_path, monkeypatch):
    text = unittest_output(("ERROR", MIN_ASSERTION))
    result = verifier(tmp_path, monkeypatch, text).verify()
    assert not result.accepted and result.regression_passed is None
    assert result.regression_suite_status == "failed" and result.regression_failures == 1


def test_without_superseded_assertions_the_same_failures_fail(tmp_path, monkeypatch):
    text = unittest_output(("FAIL", MIN_ASSERTION), ("FAIL", MAX_ASSERTION))
    result = verifier(tmp_path, monkeypatch, text, the_case=case_8315(superseded=())).verify()
    assert not result.accepted and result.regression_passed is None
    assert result.regression_failures == 2 and not result.regression_exceptions


def test_superseded_assertions_do_not_rescue_a_wrong_translation(tmp_path, monkeypatch):
    text = unittest_output(("FAIL", MIN_ASSERTION), ("FAIL", MAX_ASSERTION))
    result = verifier(tmp_path, monkeypatch, text,
                      translations=["SELECT MAX(a, b) FROM t", "SELECT MIN(a, b) FROM t"]).verify()
    assert not result.accepted and not result.independent_passed


def test_a_superseded_assertion_outside_the_regression_modules_is_refused(tmp_path):
    value = json.loads(Path("cases/repository/sqlglot-8315.json").read_text(encoding="utf-8"))
    value["superseded_assertions"] = ["tests.test_optimizer.TestOptimizer.test_qualify [x]"]
    path = tmp_path / "case.json"
    path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ToolRefusal):
        RepositoryCase.load(path)


def test_the_8315_case_supersedes_exactly_the_assertions_upstream_rewrote():
    loaded = RepositoryCase.load(Path("cases/repository/sqlglot-8315.json"))
    assert set(loaded.superseded_assertions) == {MIN_ASSERTION, MAX_ASSERTION}
    assert loaded.superseded_by == "https://github.com/tobymao/sqlglot/pull/8320"


SNOWFLAKE_ASSERTION = "tests.dialects.test_sqlite.TestSQLite.test_sqlite [snowflake -> MIN(x, y, z)]"


def test_failures_name_each_failing_case_with_its_error_and_say_which_are_allowed(tmp_path, monkeypatch):
    text = unittest_output(("FAIL", MIN_ASSERTION), ("FAIL", MAX_ASSERTION), ("FAIL", SNOWFLAKE_ASSERTION))
    result = verifier(tmp_path, monkeypatch, text).verify()
    assert not result.accepted
    failed = {entry["test"]: entry for entry in result.details["failed_tests"]}
    snowflake = failed["test_sqlite [snowflake -> MIN(x, y, z)]"]
    assert snowflake["allowed"] is False and snowflake["assertion"] == "AssertionError: 'new' != 'old'"
    assert failed["test_sqlite [postgres -> SELECT MIN(a, b) FROM t]"]["allowed"] is True


def test_an_error_is_never_marked_allowed(tmp_path, monkeypatch):
    text = unittest_output(("ERROR", MIN_ASSERTION))
    failed = verifier(tmp_path, monkeypatch, text).verify().details["failed_tests"]
    assert [entry["allowed"] for entry in failed] == [False]


def test_8315_probes_reject_a_fix_that_only_handles_two_arguments(tmp_path, monkeypatch):
    # From the sqlglot-8315 run with retrieval (benchmarks/20261203-004805-*): right for two
    # arguments, plain MAX/MIN for three, which still returns NULL whenever one argument is NULL.
    two_only = ["SELECT COALESCE(MAX(a, b), a, b) FROM t", "SELECT COALESCE(MIN(a, b), a, b) FROM t"]
    two_only.extend(f"SELECT {fn}({', '.join(('a','b','c','d','e')[:arity])}) FROM t"
                    for arity in range(3, 6) for fn in ("MAX", "MIN"))
    result = verifier(tmp_path, monkeypatch, unittest_output(), translations=two_only).verify()
    assert not result.independent_passed and not result.accepted


def test_the_8315_probe_script_and_host_contract_agree_on_the_upstream_fix(tmp_path, monkeypatch):
    import subprocess, sys
    probe = Path(__file__).resolve().parents[1] / "evaluator" / "probe.py"
    done = subprocess.run([sys.executable, str(probe), "sqlglot-8315"], capture_output=True, text=True, timeout=120)
    translations = json.loads(done.stdout.strip().splitlines()[-1])["translations"]
    result = verifier(tmp_path, monkeypatch, unittest_output(), translations=translations).verify()
    assert len(translations) == 8 and result.independent_passed
    assert all(query["checks"][0]["source_count"] == 36
               for query in result.details["queries"])


@pytest.mark.parametrize("case_id,expected_count", [
    ("sqlglot-8541", 8), ("sqlglot-8315", 8), ("sqlglot-8946", 3),
])
def test_private_probe_suite_covers_all_registered_cases(case_id, expected_count):
    import subprocess, sys
    probe = Path(__file__).resolve().parents[1] / "evaluator" / "probe.py"
    done = subprocess.run([sys.executable, str(probe), case_id], capture_output=True,
                          text=True, timeout=120)
    assert done.returncode == 0
    payload = json.loads(done.stdout.strip().splitlines()[-1])
    assert len(payload["translations"]) == expected_count
    assert all(isinstance(sql, str) and sql for sql in payload["translations"])


def test_repository_probe_timeout_leaves_verification_unavailable(tmp_path, monkeypatch):
    from migrationproof.execution import Execution
    from migrationproof import orchestration

    verifier = DockerVerifier(tmp_path, tmp_path.parent, case_8541(), "sha256:" + "a" * 64)
    translations = {"translations": ["SELECT 1"] * 8}
    monkeypatch.setattr(verifier, "_run", lambda command: (0, json.dumps(translations)))
    monkeypatch.setattr(orchestration, "execute", lambda *args, **kwargs: Execution(error="timeout"))
    result = verifier.verify()
    assert result.diagnostic == "source_timeout"
    assert not result.available and not result.accepted
    assert result.regression_passed is None
    assert result.regression_suite_status == "unavailable"
