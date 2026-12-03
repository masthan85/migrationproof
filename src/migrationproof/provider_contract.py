"""Live, bounded provider contract check against a disposable two-file repository."""
import argparse
import json
import os
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace

from .case_runner import DockerVerifier
from .orchestration import AgentBudget, EngineeringAgent, Verification
from .reasoning import AnthropicModel, ModelFailure, configured_reasoner
from .repository_tools import RepositoryTools


# Only the unchanged test runs inside the try: any exception from it, SystemExit included, is a failure.
_CHECK_RUNNER = """import contextlib, io, json, runpy, sys
try:
    sys.path.insert(0, '/repo')
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        runpy.run_path('/repo/test_calculator.py', run_name='__main__')
except BaseException:
    print(json.dumps({'fixture': 'fail'}))
    raise SystemExit(1)
print(json.dumps({'fixture': 'pass'}))
raise SystemExit(0)
"""


class _FixtureVerifier(DockerVerifier):
    def verify(self, candidate_sql=None):
        code, output = self._run(["python", "-I", "/evaluator/check.py"])
        passed = code == 0 and output.strip().splitlines()[-1:] == ['{"fixture": "pass"}']
        available = code is not None and code != 125
        diagnostic = "fixture_check_passed" if passed else (
            "fixture_check_failed" if available else "fixture_verifier_unavailable")
        events = getattr(self, "events", [])
        details = {"checks": [{"name": "unchanged_fixture_test", "passed": passed}],
                   "container_events": len(events)}
        return Verification(passed, passed, int(passed), 1, diagnostic, available, details)


def _contract_model():
    """The configured reasoner when MIGRATIONPROOF_REASONING_PROVIDER is set, otherwise Claude."""
    if os.getenv("MIGRATIONPROOF_REASONING_PROVIDER"):
        return configured_reasoner()
    if not os.getenv("ANTHROPIC_API_KEY"):
        raise ModelFailure("anthropic_api_key_unavailable")
    return AnthropicModel.from_environment()


def run_contract(image, workspace="work/provider-contract", *, output=None, wall_seconds=300):
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", image or ""):
        raise ValueError("A pinned local evaluator image digest is required")
    model = _contract_model()
    workspace = Path(workspace).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    report_path = Path(output).resolve() if output else workspace / "anthropic-contract.json"
    with tempfile.TemporaryDirectory(prefix="fixture-", dir=workspace) as repo_dir, \
            tempfile.TemporaryDirectory(prefix="evaluator-", dir=workspace) as evaluator_dir:
        root, evaluator = Path(repo_dir), Path(evaluator_dir)
        (root / "calculator.py").write_text(
            "def add(left, right):\n    return left - right\n", encoding="utf-8")
        (root / "test_calculator.py").write_text(
            "from calculator import add\nassert add(19, 23) == 42\n", encoding="utf-8")
        (evaluator / "check.py").write_text(_CHECK_RUNNER, encoding="utf-8")
        tools = RepositoryTools(root, readable=("calculator.py", "test_calculator.py"),
                                editable=("calculator.py",))
        verifier = _FixtureVerifier(root, evaluator, SimpleNamespace(id="migrationproof-contract"), image,
                                    timeout=20)
        budget = AgentBudget(max_steps=10, max_attempts=3, context_chars=8_000,
                             max_output_tokens=4096, wall_seconds=wall_seconds)
        result = EngineeringAgent(model, verifier, repository=tools, budget=budget,
                                  action_scope="repository").run({
            "objective": "Fix the seeded calculator defect so the unchanged fixture check passes.",
            "contract": "Read calculator.py and use find to locate add. Before proposing a patch, call verify once; the host will safely refuse because no candidate exists. Recover from that refusal, then patch the source. The independent unchanged fixture check runs after a patch; use its result and stop when the repair is verified.",
        })
        actions = result.get("actions", [])
        tool_events = [event for event in actions if event.get("action") == "tool"]
        valid_tools = [event.get("tool") for event in tool_events if event.get("outcome") == "ok"]
        patch_position = next((i for i, event in enumerate(actions)
                               if event.get("action") == "tool" and event.get("tool") == "patch"
                               and event.get("outcome") == "ok"), None)
        controlled_refusals = [i for i, event in enumerate(actions[:patch_position or 0])
                               if event.get("action") == "tool" and event.get("tool") == "verify"
                               and event.get("outcome") == "refused"
                               and event.get("diagnostic") == "no_candidate_to_verify"]
        rejected_before_patch = patch_position is not None and len(controlled_refusals) == 1
        verification = result.get("verification", {})
        verification_passed = (verification.get("available") is True and verification.get("passed") is True
                               and verification.get("independent_passed") is True
                               and verification.get("regression_total", 0) > 0
                               and verification.get("regression_passed") == verification.get("regression_total"))
        checks = {
            "within_10_model_decisions": result.get("metrics", {}).get("model_calls", 0) <= 10,
            "read_source": "read" in valid_tools,
            "find_symbol": "find" in valid_tools,
            "recovered_from_one_rejected_call_before_patch": rejected_before_patch,
            "patch_applied": "patch" in valid_tools,
            "seeded_baseline_failed": result.get("baseline", {}).get("passed") is False,
            "independent_verification_passed": verification_passed,
            "safe_terminal_repair": result.get("status") == "verified_repair",
        }
        report = {"contract": "native-tool-calling-v1",
                  "provider": getattr(model, "settings", {}).get("provider", "anthropic"),
                  "model_id": result.get("model"), "status": "passed" if all(checks.values()) else "failed",
                  "checks": checks, "agent_status": result.get("status"), "error": result.get("error"),
                  "steps_used": result.get("metrics", {}).get("model_calls"),
                  "attempts": result.get("attempts"), "invalid_argument_calls": result.get("invalid_argument_calls"),
                  "patch": result.get("patch", ""), "verification": verification,
                  "baseline": result.get("baseline"), "metrics": result.get("metrics"),
                  "actions": actions, "verification_events": getattr(verifier, "events", [])}
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
        return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, help="Pinned evaluator image ID (sha256:...)")
    parser.add_argument("--workspace", default="work/provider-contract")
    parser.add_argument("--output", default="benchmarks/anthropic-contract.json")
    parser.add_argument("--wall-seconds", type=float, default=300,
                        help="Time budget for the whole contract run, up to 1800 seconds")
    args = parser.parse_args(argv)
    try:
        result = run_contract(args.image, args.workspace, output=args.output, wall_seconds=args.wall_seconds)
        print(json.dumps({key: result[key] for key in (
            "status", "model_id", "checks", "steps_used", "attempts", "invalid_argument_calls", "metrics")},
            indent=2))
        return 0 if result["status"] == "passed" else 3
    except (ValueError, ModelFailure) as error:
        result = {"status": "blocked", "error": str(error) if isinstance(error, ModelFailure)
                  else "pinned_evaluator_image_required"}
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
