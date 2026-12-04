"""Offline deployment acceptance run. Execute from the repository root."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import time

from . import phase2
from .artifacts import atomic_text
from .doctor import inspect
from .safety_demo import create_report

CASES = [
    ("8541", "20261202-234103-sqlglot-8541-deepseek-sie_rerank", True, 58),
    ("8946", "20261202-235135-sqlglot-8946-deepseek-sie_rerank", True, 51),
    ("8315", "20261203-005117-sqlglot-8315-deepseek-none", True, 13),
    ("8315", "20261203-004805-sqlglot-8315-deepseek-sie_rerank", False, 13),
]


def run(args, evidence, workspace, summary):
    def invoke(name, command, *options, expected=0):
        path = evidence / (name + ".json")
        rc = phase2.main([command, "--workspace", str(workspace), "--output", str(path), *options])
        if rc == 130:
            raise KeyboardInterrupt
        if rc != expected:
            raise RuntimeError("Unexpected exit from " + name)
        return json.loads(path.read_text(encoding="utf-8"))

    health = inspect(workspace, evidence, args.image)
    atomic_text(evidence / "doctor.json", json.dumps(health, indent=2))
    if not health["ready"]:
        raise RuntimeError("Environment check failed")
    image = health["image"]
    summary["image"] = image
    safety = create_report()
    atomic_text(evidence / "offline-safety.json", json.dumps(safety, indent=2))
    summary["offline_safety"] = safety["status"]
    for case, proposal, accepted, total in CASES:
        manifest = "cases/repository/sqlglot-" + case + ".json"
        if case not in summary["revisions"]:
            prepared = invoke("prepare-" + case, "prepare", "--case", manifest)
            summary["revisions"][case] = prepared["revision"]
        else:
            prepared = json.loads((evidence / ("prepare-" + case + ".json")).read_text())
        path = Path("benchmarks") / (proposal + ".json")
        options = ["--case", manifest, "--checkout", prepared["checkout"], "--proposal", str(path),
                   "--image", image, "--wall-seconds", "900"]
        started = time.monotonic()
        report = invoke(proposal, "verify-proposal", *options)
        v = report["verification"]
        expected = "verified_repair" if accepted else "unverified_proposal"
        exceptions = json.loads(Path(manifest).read_text()).get("superseded_assertions", [])
        if not (report["baseline_reproduced"] and report["baseline"]["diagnostic"] in
                {"typed_results_differ", "target_execution_error"} and report["status"] == expected
                and v["available"] and v["independent_passed"] == accepted
                and v["regression_total"] == total and v["regression_policy_satisfied"]
                and v["regression_failures"] == 0
                and sorted(v["regression_exceptions"]) == sorted(exceptions)
                and v["regression_passed"] == (None if exceptions else total)
                and (accepted or v["diagnostic"] == "typed_results_differ")):
            raise RuntimeError("Unexpected verification for " + proposal)
        summary["replays"].append({"proposal": proposal, "status": expected, "seconds": round(time.monotonic()-started, 2),
                                   "diagnostic": v["diagnostic"], "regression_total": total,
                                   "exceptions": len(exceptions)})
        if case == "8541":
            approval_options = options
            approval_path = path
            target = prepared["checkout"]
    denied = invoke("unapproved", "apply-reviewed", *approval_options, expected=2)
    wrong = invoke("wrong-digest", "apply-reviewed", *approval_options, "--approve-shared-change",
                   "--reviewed-diff-sha256", "0"*64, expected=2)
    if (denied["diagnostic"] != "explicit_approval_proposal_and_target_required"
            or wrong["diagnostic"] != "reviewed_diff_digest_mismatch"
            or subprocess.check_output(["git", "-C", target, "status", "--porcelain"]).strip()):
        raise RuntimeError("Approval refusal check failed")
    summary["approval"] = "missing approval and incorrect digest refused; target clean"
    if args.review:
        patch = json.loads(approval_path.read_text(encoding="utf-8"))["patch"]
        reviewed = hashlib.sha256(patch.encode("utf-8")).hexdigest()
        print(patch, flush=True)
        if input("Approve only this diff on the disposable checkout. Type its SHA-256 " + reviewed + ": ") == reviewed:
            applied = invoke("approved", "apply-reviewed", *approval_options, "--approve-shared-change",
                             "--reviewed-diff-sha256", reviewed)
            if applied["status"] != "applied_with_human_approval" or applied["reviewed_diff_sha256"] != reviewed:
                raise RuntimeError("Approval verification failed")
            summary["approval"] = "exact diff independently verified and applied to disposable checkout"
        else:
            summary["approval"] = "operator declined"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path("work"))
    parser.add_argument("--evidence", type=Path, default=Path("work/evidence"))
    parser.add_argument("--image", default="migrationproof-eval:phase2")
    parser.add_argument("--review", action="store_true")
    args = parser.parse_args()
    args.workspace.mkdir(parents=True, exist_ok=True)
    args.evidence.mkdir(parents=True, exist_ok=True)
    evidence = Path(tempfile.mkdtemp(prefix="deploy-", dir=args.evidence))
    summary = {"execution_id": evidence.name, "status": "running", "replays": [], "revisions": {}, "model_calls": 0}
    started = time.monotonic()
    def save():
        atomic_text(evidence / "summary.json", json.dumps(summary, indent=2))
    save()
    print("Evidence directory:", evidence, flush=True)
    try:
        with tempfile.TemporaryDirectory(prefix="mp-", dir=args.workspace) as folder:
            run(args, evidence, Path(folder), summary)
        summary["status"] = "passed"
        return 0
    except KeyboardInterrupt:
        summary["status"] = "interrupted"
        return 130
    except Exception as exc:
        summary.update(status="failed", error_type=type(exc).__name__)
        return 1
    finally:
        summary["evidence_bytes_before_summary"] = sum(f.stat().st_size for f in evidence.iterdir()
                                                    if f.is_file() and f.name != "summary.json")
        summary["seconds"] = round(time.monotonic()-started, 2)
        save()
        print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
