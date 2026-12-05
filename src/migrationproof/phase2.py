"""Operator entry point for reasoning agents and controlled evaluations."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import subprocess
from uuid import uuid4
import time
from .case_runner import RepositoryCase, prepare, validate_checkout, DockerVerifier
from .context import Evidence, ContextRetriever, RetrievalCache, index_repository
from .evaluation import compare, MODES
from .execution import Table
from .orchestration import EngineeringAgent, AgentBudget, SQLVerifier, reproduced_repository_defect
from .reasoning import configured_reasoner, ModelFailure
from .repository_tools import RepositoryTools, ToolRefusal, isolated_copy, digest, ApprovalAuthority, Edit
from .artifacts import atomic_text
from .sie import Retrieval


def _retriever(chunks, mode, cache):
    if mode == "none":
        return None
    return ContextRetriever(chunks, mode=mode,
                            service=Retrieval() if mode.startswith("sie") else None,
                            cache=RetrievalCache(cache))


def _runtime_paths(root):
    result = subprocess.run(["git", "-C", str(root), "ls-files", "--stage", "-z"], capture_output=True,
                            check=True, timeout=5)
    # Git records symlinks even when the host checks them out as plain text.
    names = []
    for record in result.stdout.decode().split("\x00"):
        if not record:
            continue
        metadata, name = record.split("\t", 1)
        if metadata.split()[0] in {"100644", "100755"}:
            names.append(name)
    return [name for name in names if not (Path(root)/name).is_symlink() and
            not any(part.startswith(".") for part in Path(name).parts)
            and (Path(root)/name).is_file()
            and Path(name).suffix.lower() not in {".gz", ".gif", ".png", ".jpg", ".jpeg", ".pdf"}
            and (Path(root)/name).stat().st_size <= 500_000]


def repository_setup(case, checkout, parent, evaluator, image, mode, cache):
    validate_checkout(case, checkout)
    root = isolated_copy(checkout, parent, _runtime_paths(checkout))
    tools = RepositoryTools(root, readable=case.readable, editable=case.editable)
    verifier = DockerVerifier(root, evaluator, case, image)
    problem = {"case_id": case.id, "repository": case.repository, "revision": case.revision,
               "symptom": case.symptom, "schema": {"t": {"a": "INTEGER", "b": "INTEGER"}},
               "objective": "Repair source code; leave all upstream tests unchanged."}
    controls = {"readable": list(case.readable), "editable": list(case.editable),
                "regression_modules": list(case.regression_modules), "image": image,
                "source_tree_sha256": tools.fingerprint(), "scope": "repository"}
    if mode == "deterministic":
        def baseline():
            observed = verifier.verify()
            return {"status": "unsupported_repository_patch", "baseline": asdict(observed),
                    "attempts": 0, "note": "Existing deterministic engine repairs SQL, not source repositories."}
        return {"problem": problem, "controls": controls, "deterministic": baseline}
    chunks = index_repository(root, case.readable, repository=case.repository, revision=case.revision)
    return {"problem": problem, "controls": controls, "model": configured_reasoner(),
            "verifier": verifier, "repository": tools, "retriever": _retriever(chunks, mode, cache),
            "action_scope": "repository"}


def sql_setup(problem, mode, corpus, cache):
    fixtures = []
    for fixture in problem.get("fixtures", [[]]):
        fixtures.append(tuple(Table(t["name"], tuple(tuple(c) for c in t["columns"]),
                                     tuple(tuple(r) for r in t["rows"])) for t in fixture))
    verifier = SQLVerifier(problem["source_sql"], problem["target_sql"],
        source_engine=problem.get("source_engine", "sqlite"),
        target_engine=problem.get("target_engine", "duckdb"), fixtures=tuple(fixtures))
    if mode == "deterministic":
        from .agent import run
        if len(fixtures) != 1:
            raise ToolRefusal("legacy_baseline_supports_one_fixture")
        return {"problem": problem, "controls": {"scope": "sql"}, "deterministic": lambda: run(
            problem["source_sql"], source_engine=problem.get("source_engine", "sqlite"),
            target_engine=problem.get("target_engine", "duckdb"), tables=fixtures[0],
            baseline_sql=problem["target_sql"])}
    return {"problem": problem, "controls": {"scope": "sql"},
            "model": configured_reasoner(), "verifier": verifier,
            "retriever": _retriever(corpus, mode, cache) if mode != "none" else None}


def apply_reviewed(case, args, parent, budget):
    """Independently check the exact human-reviewed diff before touching the target."""
    if not args.approve_shared_change or not args.proposal or not args.checkout:
        raise ToolRefusal("explicit_approval_proposal_and_target_required")
    if not args.image or not args.reviewed_diff_sha256:
        raise ToolRefusal("pinned_image_and_reviewed_diff_digest_required")
    validate_checkout(case, args.checkout)
    proposal_path = Path(args.proposal)
    if proposal_path.stat().st_size > 2_000_000:
        raise ToolRefusal("proposal_budget_exceeded")
    proposal = json.loads(proposal_path.read_text(encoding="utf-8"))
    if proposal.get("status") != "verified_repair" or proposal.get("revision") != case.revision:
        raise ToolRefusal("only_verified_matching_revision_proposals_allowed")
    expected_diff = proposal.get("patch")
    if not isinstance(expected_diff, str) or not expected_diff or digest(expected_diff) != args.reviewed_diff_sha256:
        raise ToolRefusal("reviewed_diff_digest_mismatch")

    authority = ApprovalAuthority()
    target = RepositoryTools(args.checkout, readable=case.readable, editable=case.editable,
                             shared=True, authority=authority)
    if proposal.get("target_fingerprint") != target.initial_fingerprint:
        raise ToolRefusal("target_changed_since_review")
    edits = [Edit(**record) for record in proposal["edits"]]
    root = isolated_copy(args.checkout, parent, _runtime_paths(args.checkout))
    isolated = RepositoryTools(root, readable=case.readable, editable=case.editable)
    if isolated.initial_fingerprint != target.initial_fingerprint:
        raise ToolRefusal("target_changed_since_review")
    isolated.apply(edits)
    if isolated.diff() != expected_diff:
        raise ToolRefusal("proposal_edits_do_not_match_reviewed_diff")
    verifier = DockerVerifier(root, args.evaluator, case, args.image)
    verifier.set_deadline(time.monotonic() + budget.wall_seconds)
    verification = verifier.verify()
    if not verification.accepted:
        raise ToolRefusal("reviewed_patch_reverification_failed")
    validate_checkout(case, args.checkout)
    if target.fingerprint() != target.initial_fingerprint:
        raise ToolRefusal("target_changed_since_review")
    approval = authority.approve(target, edits, human_confirmed=True)
    return {"status": "applied_with_human_approval", "patch_sha256": target.apply(edits, approval=approval),
            "reviewed_diff_sha256": args.reviewed_diff_sha256, "verification": asdict(verification),
            "verification_events": list(verifier.events), "repository": case.repository, "revision": case.revision,
            "shared_branch_committed": False, "shared_branch_pushed": False}


def verify_proposal(case, args, parent, budget):
    """Replay a saved repair under current probes without changing its pinned checkout."""
    if not args.checkout or not args.image or not args.proposal:
        raise ToolRefusal("checkout_pinned_image_and_proposal_required")
    validate_checkout(case, args.checkout)
    proposal_path = Path(args.proposal)
    if proposal_path.stat().st_size > 2_000_000:
        raise ToolRefusal("proposal_budget_exceeded")
    proposal = json.loads(proposal_path.read_text(encoding="utf-8"))
    if (proposal.get("status") != "verified_repair" or proposal.get("revision") != case.revision or
            proposal.get("repository") != case.repository or proposal.get("issue") != case.issue):
        raise ToolRefusal("only_verified_matching_case_proposals_allowed")
    if not isinstance(proposal.get("patch"), str) or not proposal["patch"]:
        raise ToolRefusal("proposal_patch_required")
    if proposal.get("diff_sha256") != digest(proposal["patch"]):
        raise ToolRefusal("proposal_diff_digest_mismatch")
    original = RepositoryTools(args.checkout, readable=case.readable, editable=case.editable)
    if proposal.get("target_fingerprint") != original.initial_fingerprint:
        raise ToolRefusal("proposal_target_fingerprint_mismatch")

    root = isolated_copy(args.checkout, parent, _runtime_paths(args.checkout))
    isolated = RepositoryTools(root, readable=case.readable, editable=case.editable)
    if isolated.initial_fingerprint != original.initial_fingerprint:
        raise ToolRefusal("proposal_target_fingerprint_mismatch")
    verifier = DockerVerifier(root, args.evaluator, case, args.image)
    verifier.set_deadline(time.monotonic() + budget.wall_seconds)
    baseline = verifier.verify()
    edits_data = proposal.get("edits")
    if not isinstance(edits_data, list) or not edits_data:
        raise ToolRefusal("proposal_edits_required")
    isolated.apply([Edit(**edit) for edit in edits_data])
    if isolated.diff() != proposal["patch"]:
        raise ToolRefusal("proposal_edits_do_not_match_diff")
    verification = verifier.verify()
    baseline_reproduced = reproduced_repository_defect(case.id, baseline)
    accepted = baseline_reproduced and verification.accepted
    return {
        "status": "verified_repair" if accepted else "unverified_proposal",
        "case": case.id, "repository": case.repository, "issue": case.issue, "revision": case.revision,
        "proposal_diff_sha256": digest(proposal["patch"]),
        "baseline_reproduced": baseline_reproduced,
        "baseline": asdict(baseline), "verification": asdict(verification),
        "patch": proposal["patch"], "pinned_checkout_modified": False,
        "verification_events": list(verifier.events),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "run-sql", "run-repository", "probe-repository", "evaluate-sql", "evaluate-repository", "index", "verify-proposal", "apply-reviewed"])
    parser.add_argument("--output", required=True)
    parser.add_argument("--case")
    parser.add_argument("--checkout")
    parser.add_argument("--workspace", default="work/phase2")
    parser.add_argument("--cache", default="work/retrieval-cache")
    parser.add_argument("--evaluator", default="evaluator")
    parser.add_argument("--image")
    parser.add_argument("--problem")
    parser.add_argument("--corpus")
    parser.add_argument("--mode", choices=MODES, default="none")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--attempts", type=int, default=3)
    parser.add_argument("--max-steps", type=int, default=12, help="Repository decision budget, up to 30")
    parser.add_argument("--context-chars", type=int, default=24000, help="Repository context budget, up to 100000 characters")
    parser.add_argument("--output-tokens", type=int, default=2048)
    parser.add_argument("--wall-seconds", type=float, default=180,
                        help="Agent scheduling budget in seconds, 1 through 1800")
    parser.add_argument("--max-model-failures", type=int, choices=range(0, 11), default=2,
                        help="Stop repeated model request failures; 0 disables the circuit breaker")
    parser.add_argument("--proposal")
    parser.add_argument("--reviewed-diff-sha256", help="SHA-256 of the UTF-8 diff explicitly reviewed by the operator")
    parser.add_argument("--approve-shared-change", action="store_true")
    args = parser.parse_args(argv)
    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    def checkpoint(report):
        atomic_text(destination, json.dumps(report, indent=2, allow_nan=False))
    execution_id = uuid4().hex
    partial = {"execution_id": execution_id, "status": "running", "command": args.command,
               "mode": args.mode, "actions": []}
    def audit_checkpoint(events):
        partial["actions"] = events
        checkpoint(partial)
    def progress(event):
        label = f"[{event['case']}] repeat {event['trial']+1}/{args.repeats} {event['mode']}: {event['state']}"
        if "seconds" in event:
            label += f" ({event['seconds']:.1f}s)"
        if event.get("model_error"):
            details = event.get("error_details", {})
            label += " MODEL ERROR " + "/".join(str(details[k]) for k in ("stage", "validation_rule", "tool", "error_type", "cause_type", "http_status", "provider_code", "parameter", "finish_reason") if k in details)
        print(label, flush=True)
    try:
        repository_run = args.command in {"run-repository", "evaluate-repository"}
        budget = AgentBudget(max_steps=(args.max_steps if repository_run else
                                        1 if args.command == "probe-repository" else 12),
                             context_chars=args.context_chars if repository_run else 24_000,
                             max_attempts=1 if args.command == "probe-repository" else args.attempts,
                             max_output_tokens=args.output_tokens, wall_seconds=args.wall_seconds)
        parent = Path(args.workspace)
        parent.mkdir(parents=True, exist_ok=True)
        if args.command in {"prepare", "index", "run-repository", "probe-repository", "evaluate-repository", "verify-proposal", "apply-reviewed"}:
            if not args.case:
                raise ToolRefusal("case_manifest_required")
            case = RepositoryCase.load(args.case)
        if args.command == "verify-proposal":
            result = verify_proposal(case, args, parent, budget)
        elif args.command == "apply-reviewed":
            result = apply_reviewed(case, args, parent, budget)
        elif args.command == "prepare":
            checkout = prepare(case, parent)
            result = {"status": "prepared", "checkout": str(checkout), "case": case.id, "revision": case.revision}
        elif args.command == "index":
            validate_checkout(case, args.checkout)
            chunks = index_repository(args.checkout, case.readable, repository=case.repository, revision=case.revision)
            result = [asdict(e) for e in chunks]
        elif args.command in {"run-repository", "probe-repository", "evaluate-repository"}:
            if not args.checkout or not args.image:
                raise ToolRefusal("checkout_and_pinned_image_required")
            if args.command == "probe-repository" and args.mode == "deterministic":
                raise ToolRefusal("probe_requires_reasoning_mode")
            def factory(case_id, mode, trial):
                return repository_setup(case, args.checkout, parent, args.evaluator, args.image, mode,
                                        Path(args.cache)/mode/f"trial-{trial}")
            if args.command == "evaluate-repository":
                result = compare([case.id], factory, repeats=args.repeats, budget=budget,
                    checkpoint=checkpoint, progress=progress, max_model_failures=args.max_model_failures or None)
            else:
                partial.update(case=case.id, revision=case.revision)
                checkpoint(partial)
                setup = factory(case.id, args.mode, 0)
                result = setup["deterministic"]() if args.mode == "deterministic" else EngineeringAgent(
                    setup["model"], setup["verifier"], repository=setup["repository"],
                    retriever=setup["retriever"], budget=budget, action_scope="repository", audit_checkpoint=audit_checkpoint).run(setup["problem"])
                result.update(execution_id=execution_id, case=case.id, mode=args.mode, repository=case.repository, revision=case.revision, licence=case.licence,
                              issue=case.issue, competition_qualified=False)
                if args.command == "probe-repository":
                    result["agent_status"] = result["status"]
                    ready = result.get("error") in {None, "step_budget_exhausted"} and any(
                        e.get("action") == "tool" and e.get("outcome") == "ok"
                        and e.get("tool") in {"read", "find", "search"} for e in result.get("actions", []))
                    result.update(probe_only=True, status="investigation_ready" if ready else result["status"])
                    if ready:
                        result.pop("error", None)
        else:
            if not args.problem:
                raise ToolRefusal("problem_file_required")
            problem_path = Path(args.problem)
            if problem_path.stat().st_size > 100_000:
                raise ToolRefusal("problem_budget_exceeded")
            problem = json.loads(problem_path.read_text(encoding="utf-8"))
            corpus = []
            if args.corpus:
                corpus_path = Path(args.corpus)
                if corpus_path.stat().st_size > 2_000_000:
                    raise ToolRefusal("corpus_budget_exceeded")
                corpus = [Evidence(**entry) for entry in json.loads(corpus_path.read_text(encoding="utf-8"))]
                if any(not e.repository.startswith("https://github.com/") for e in corpus):
                    raise ToolRefusal("public_corpus_required")
            def factory(case_id, mode, trial):
                return sql_setup(problem, mode, corpus, Path(args.cache)/mode/f"trial-{trial}")
            if args.command == "evaluate-sql":
                result = compare([digest(json.dumps(problem, sort_keys=True))], factory,
                                 repeats=args.repeats, budget=budget, checkpoint=checkpoint,
                                 progress=progress, max_model_failures=args.max_model_failures or None)
            else:
                setup = factory("sql", args.mode, 0)
                result = setup["deterministic"]() if args.mode == "deterministic" else EngineeringAgent(
                    setup["model"], setup["verifier"], retriever=setup["retriever"], budget=budget).run(problem)
        if isinstance(result, dict) and result.get("patch"):
            atomic_text(destination.with_suffix(".diff"), result["patch"])
        checkpoint(result)
        return 3 if isinstance(result, dict) and (result.get("aborted") or result.get("error") == "model_request_failed") else 0
    except KeyboardInterrupt:
        if args.command.startswith("evaluate-") and destination.exists():
            # Keep the last completed trial; cancellation gets its own record.
            atomic_text(destination.with_suffix(".interrupted.json"), '{"status":"interrupted"}')
        else:
            partial["status"] = "interrupted"
            checkpoint(partial)
        return 130
    except Exception as error:
        result = {"status": "blocked", "error_type": type(error).__name__,
                  "diagnostic": str(error) if isinstance(error, (ToolRefusal, ModelFailure)) else
                      "Check configured model, public checkout, pinned Docker image and running engine.",
                  "competition_qualified": False}
        if not isinstance(error, (ToolRefusal, ModelFailure)):
            result["command"] = args.command
            if isinstance(error, OSError):
                result["diagnostic"] = "operating_system_error"
                if type(error.errno) is int:
                    result["errno"] = error.errno
            elif isinstance(error, json.JSONDecodeError):
                result["diagnostic"] = "invalid_json_input"
                result.update(line=error.lineno, column=error.colno)
        if partial["actions"]:
            result.update(actions=partial["actions"], execution_id=execution_id)
        checkpoint(result)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
