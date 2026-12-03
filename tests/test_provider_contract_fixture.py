import subprocess
import sys

from migrationproof.provider_contract import _CHECK_RUNNER


def _check(tmp_path, source):
    repo, evaluator = tmp_path / "repo", tmp_path / "evaluator"
    repo.mkdir()
    evaluator.mkdir()
    (repo / "calculator.py").write_text(source, encoding="utf-8")
    (repo / "test_calculator.py").write_text("from calculator import add\nassert add(19, 23) == 42\n",
                                             encoding="utf-8")
    (evaluator / "check.py").write_text(_CHECK_RUNNER.replace("/repo", repo.as_posix()), encoding="utf-8")
    done = subprocess.run([sys.executable, "-I", str(evaluator / "check.py")], cwd=repo,
                          capture_output=True, text=True, timeout=60)
    return done.returncode, done.stdout.strip().splitlines()


def test_fixture_check_passes_a_correct_repair(tmp_path):
    code, lines = _check(tmp_path, "def add(left, right):\n    return left + right\n")
    assert code == 0 and lines == ['{"fixture": "pass"}']


def test_fixture_check_fails_the_seeded_defect(tmp_path):
    code, lines = _check(tmp_path, "def add(left, right):\n    return left - right\n")
    assert code == 1 and lines == ['{"fixture": "fail"}']
