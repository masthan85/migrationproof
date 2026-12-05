"""Check saved agent reports without Docker, API keys or model calls.

For every report with an audit log this recomputes the log's hash chain, checks
that the recorded diff hash and any saved .diff file match the report's patch,
and prints one line per report. Run from the repository root:

    python -m migrationproof.evidence                 # every report under benchmarks/
    python -m migrationproof.evidence path/to/report.json ...

The exit code is 1 if any report has a problem, so the check can gate CI.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

from .orchestration import ActionHistory


def _normalised(text):
    return text.replace("\r\n", "\n")


def check_report(path):
    path = Path(path)
    report = json.loads(path.read_text(encoding="utf-8"))
    case = report.get("case") or (re.search(r"sqlglot-\d+", path.name) or [None])[0]
    verification = report.get("verification") or {}
    row = {"report": path.as_posix(), "case": case, "status": report.get("status"),
           "model": report.get("model"), "independent": verification.get("independent_passed"),
           "regression": (f"{verification.get('regression_passed')}/{verification.get('regression_total')}"
                          if verification else None),
           "audit_chain": "valid" if ActionHistory.valid(report["actions"]) else "broken",
           "diff": "none saved", "problems": []}
    if row["audit_chain"] == "broken":
        row["problems"].append("audit chain broken")
    patch = report.get("patch") or ""
    recorded = report.get("diff_sha256")
    if recorded and patch and hashlib.sha256(patch.encode("utf-8")).hexdigest() != recorded:
        row["problems"].append("diff_sha256 does not match report patch")
    saved = path.with_suffix(".diff")
    if saved.exists():
        same = _normalised(saved.read_text(encoding="utf-8")) == _normalised(patch)
        row["diff"] = "matches" if same else "differs"
        if not same:
            row["problems"].append("saved diff differs from report patch")
    # The dated companion records a separate strengthened replay of this proposal.
    companion = path.with_name("20261203-113141-reverify-" + path.name)
    if patch and companion.is_file():
        try:
            replay = json.loads(companion.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            row["problems"].append("unreadable strengthened replay")
            return row
        if (isinstance(replay, dict) and isinstance(replay.get("verification"), dict)
                and replay.get("case") == case and replay.get("revision") == report.get("revision")
                and replay.get("proposal_diff_sha256") == hashlib.sha256(patch.encode("utf-8")).hexdigest()):
            row["strengthened_replay"] = replay.get("status")
            verification = replay.get("verification") or {}
            row["replay_diagnostic"] = verification.get("diagnostic")
            row["replay_exceptions"] = len(verification.get("regression_exceptions") or [])
        else:
            row["problems"].append("strengthened replay does not match proposal")
    return row


def _has_audit_log(path):
    try:
        report = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    actions = report.get("actions") if isinstance(report, dict) else None
    return isinstance(actions, list) and bool(actions) and isinstance(actions[0], dict) and "hash" in actions[0]


def check_reports(paths):
    files = []
    for path in map(Path, paths):
        files.extend(sorted(path.rglob("*.json")) if path.is_dir() else [path])
    return [check_report(path) for path in files if _has_audit_log(path)]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="*", default=["benchmarks"])
    args = parser.parse_args(argv)
    rows = check_reports(args.paths)
    print("Recorded verdicts from saved agent runs. This command checks evidence integrity; "
          "it does not execute the strengthened verifier.")
    for row in rows:
        print(f"{row['case'] or '-':13} recorded_status={str(row['status']):24} independent={str(row['independent']):5} "
              f"regression={str(row['regression']):7} audit={row['audit_chain']:6} diff={row['diff']:10} "
              f"{row['report']}" + (f"  PROBLEMS: {'; '.join(row['problems'])}" if row["problems"] else ""))
        if row.get("strengthened_replay"):
            verdict = row["strengthened_replay"]
            label = "REJECTED (unverified_proposal)" if verdict == "unverified_proposal" else verdict
            print(f"  Saved strengthened replay: {label}; {row['replay_diagnostic']}; "
                  f"{row['replay_exceptions']} regression exceptions.")
    failed = [row for row in rows if row["problems"]]
    print(f"\n{len(rows)} reports checked; {len(rows) - len(failed)} consistent; {len(failed)} with problems.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
