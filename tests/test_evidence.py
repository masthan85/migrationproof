import json

from migrationproof.evidence import check_reports, main
from migrationproof.orchestration import ActionHistory


def _report(tmp_path, name="20261203-000000-sqlglot-8541-deepseek-none", patch="--- a/x\n+++ b/x\n", diff=None):
    history = ActionHistory()
    history.add("baseline")
    history.add("tool", tool="patch", outcome="ok")
    report = {"status": "verified_repair", "model": "deepseek-ai/DeepSeek-V4.1-Flash-1017", "patch": patch,
              "verification": {"passed": True, "independent_passed": True, "regression_passed": 58,
                               "regression_total": 58, "diagnostic": "issue_derived_probes_passed"},
              "actions": history.events}
    path = tmp_path / f"{name}.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    if diff is not None:
        (tmp_path / f"{name}.diff").write_bytes(diff.encode("utf-8"))
    return path


def test_a_consistent_report_passes_and_is_summarised(tmp_path):
    path = _report(tmp_path, diff="--- a/x\r\n+++ b/x\r\n")
    [row] = check_reports([path])
    assert row["case"] == "sqlglot-8541" and row["status"] == "verified_repair"
    assert row["audit_chain"] == "valid" and row["diff"] == "matches" and row["problems"] == []


def test_a_tampered_audit_log_is_reported(tmp_path):
    path = _report(tmp_path)
    report = json.loads(path.read_text(encoding="utf-8"))
    report["actions"][1]["outcome"] = "refused"
    path.write_text(json.dumps(report), encoding="utf-8")
    [row] = check_reports([path])
    assert row["audit_chain"] == "broken" and "audit chain broken" in row["problems"]


def test_a_diff_that_differs_from_the_report_is_reported(tmp_path):
    path = _report(tmp_path, diff="--- a/y\n+++ b/y\n")
    [row] = check_reports([path])
    assert row["diff"] == "differs" and "saved diff differs from report patch" in row["problems"]


def test_the_command_fails_when_any_report_has_a_problem(tmp_path, capsys):
    _report(tmp_path, name="20261203-000001-sqlglot-8541-deepseek-none")
    bad = _report(tmp_path, name="20261203-000002-sqlglot-8946-deepseek-none", diff="other\n")
    assert main([str(tmp_path)]) == 1
    output = capsys.readouterr().out
    assert "sqlglot-8946" in output and bad.name in output


def test_saved_false_positive_shows_historical_and_strengthened_verdicts(capsys):
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / "benchmarks/20261203-004805-sqlglot-8315-deepseek-sie_rerank.json"
    assert main([str(path)]) == 0
    output = capsys.readouterr().out
    assert "recorded_status=verified_repair" in output
    assert "Saved strengthened replay: REJECTED (unverified_proposal); typed_results_differ" in output
