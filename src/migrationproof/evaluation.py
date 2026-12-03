"""Controlled trials with explicit provenance and nulls for unobserved metrics."""
from dataclasses import asdict
import json
import statistics
import time
from .orchestration import EngineeringAgent, AgentBudget
from .repository_tools import digest


MODES = ("none", "lexical", "sie_embeddings", "sie_rerank", "deterministic")


def compare(case_ids, factory, *, repeats=1, budget=AgentBudget(), modes=MODES,
            model_identity=None, progress=None, checkpoint=None, max_model_failures=None):
    """factory(case_id, mode, trial) must create fresh verifier/workspace/model state.

    Returns {problem, verifier, model, repository?, retriever?, deterministic?}.
    The deterministic callable returns the original engine's measured report.
    """
    if not 1 <= repeats <= 10 or not case_ids or len(case_ids) > 30:
        raise ValueError("Invalid evaluation sample budget")
    if set(modes) - set(MODES) or len(modes) != len(set(modes)):
        raise ValueError("Invalid evaluation modes")
    if max_model_failures is not None and not 1 <= max_model_failures <= 10:
        raise ValueError("Invalid model failure limit")
    trials, fingerprints, conditions = [], {}, {}
    model_settings_hash = None
    failures, aborted = 0, None
    for trial in range(repeats):
        if aborted:
            break
        for case_id in case_ids:
            if aborted:
                break
            for mode in modes:
                start = time.perf_counter()
                record = {"case": case_id, "mode": mode, "trial": trial,
                          "qualification": "not_qualified", "budget": asdict(budget)}
                if progress:
                    progress({"case": case_id, "mode": mode, "trial": trial, "state": "starting"})
                try:
                    setup = factory(case_id, mode, trial)
                    fingerprint = digest(json.dumps(setup["problem"], sort_keys=True))
                    if fingerprints.setdefault(case_id, fingerprint) != fingerprint:
                        raise ValueError("case_input_changed_between_conditions")
                    controls = setup.get("controls", {})
                    control_hash = digest(json.dumps(controls, sort_keys=True))
                    if conditions.setdefault(case_id, control_hash) != control_hash:
                        raise ValueError("tool_permissions_changed_between_conditions")
                    record["problem_sha256"], record["controls_sha256"] = fingerprint, control_hash
                    if mode == "deterministic":
                        outcome = setup["deterministic"]()
                        record["report"] = outcome
                        record["success"] = outcome.get("status") in {"repaired", "verified_repair"}
                    else:
                        identity = setup["model"].identity
                        if model_identity is not None and model_identity != identity:
                            raise ValueError("reasoning_model_changed_between_conditions")
                        model_identity = identity
                        settings_hash = digest(json.dumps(getattr(setup["model"], "settings", {}), sort_keys=True))
                        if model_settings_hash is not None and model_settings_hash != settings_hash:
                            raise ValueError("reasoning_settings_changed_between_conditions")
                        model_settings_hash = settings_hash
                        actual_mode = getattr(setup.get("retriever"), "mode", "none")
                        if actual_mode != mode:
                            raise ValueError("retrieval_condition_mismatch")
                        agent = EngineeringAgent(setup["model"], setup["verifier"],
                            repository=setup.get("repository"), retriever=setup.get("retriever"),
                            budget=budget, action_scope=setup.get("action_scope", "sql"))
                        outcome = agent.run(setup["problem"])
                        record.update(report=outcome, success=outcome["status"] == "verified_repair")
                        record["retrieval_relevance"] = None
                        expected = set(setup.get("relevant_evidence_ids", []))
                        if expected:
                            observed = set(outcome.get("evidence_ids", []))
                            record["retrieval_relevance"] = len(observed & expected) / len(expected)
                        record["cost_usd"] = None
                    if record.get("report", {}).get("status") == "blocked":
                        record.update(status="blocked", success=None)
                    else:
                        record["status"] = "measured"
                except Exception as error:
                    # Never turn missing credentials/backends into a measured failure/zero.
                    record.update(status="blocked", success=None, error_type=type(error).__name__)
                record["seconds"] = time.perf_counter()-start
                if "report" in record:
                    from .measurements import summarize
                    record["metrics"] = record["report"].get("metrics", summarize(record["report"]))
                trials.append(record)
                model_failed = (record.get("report", {}).get("error") == "model_request_failed"
                                or record.get("error_type") == "ModelFailure")
                if model_failed:
                    failures += 1
                elif mode != "deterministic":
                    failures = 0
                if max_model_failures is not None and failures >= max_model_failures:
                    aborted = {"reason": "repeated_model_request_failures", "after_trials": len(trials)}
                if progress:
                    progress({"case": case_id, "mode": mode, "trial": trial, "state": record["status"],
                              "seconds": record["seconds"], "model_error": model_failed,
                              "error_details": record.get("report", {}).get("error_details", {})})
                if checkpoint:
                    checkpoint(_evaluation_report(trials, modes, repeats, model_identity, len(case_ids), aborted))
                if aborted:
                    break
    return _evaluation_report(trials, modes, repeats, model_identity, len(case_ids), aborted)


def _evaluation_report(trials, modes, repeats, model_identity, case_count, aborted):
    summary = {}
    for mode in modes:
        measured = [t for t in trials if t["mode"] == mode and t["status"] == "measured"]
        summary[mode] = {"sample_size": len(measured),
                         "blocked": sum(t["mode"] == mode and t["status"] == "blocked" for t in trials),
                         "successes": sum(t["success"] for t in measured),
                         "success_rate": sum(t["success"] for t in measured)/len(measured) if measured else None,
                         "mean_seconds": statistics.mean(t["seconds"] for t in measured) if measured else None}
        summary[mode]["mean_attempts"] = statistics.mean(t["report"].get("attempts", 0) for t in measured) if measured else None
        regression_total = sum(t.get("metrics", {}).get("regression_total") or 0 for t in measured)
        regression_counts = [t.get("metrics", {}).get("regression_passed") for t in measured]
        regression_passed = sum(value for value in regression_counts if type(value) is int)
        counts_complete = all(type(value) is int for value in regression_counts)
        summary[mode]["regression_pass_rate"] = (
            regression_passed / regression_total if regression_total and counts_complete else None)
        summary[mode]["regression_failure_count"] = sum(
            t.get("metrics", {}).get("regression_failure_count", 0) for t in measured)
        summary[mode]["regression_exception_count"] = sum(
            t.get("metrics", {}).get("regression_exception_count", 0) for t in measured)
        summary[mode]["not_run"] = case_count*repeats - sum(t["mode"] == mode for t in trials)
    return {"schema_version": 1, "kind": "controlled_agent_evaluation", "repeats": repeats,
            "complete": len(trials) == case_count*repeats*len(modes) and aborted is None, "aborted": aborted,
            "model": model_identity, "qualifying_repository_cases": 0, "trials": trials,
            "summary": summary,
            "limitations": ["Supplied fixtures are finite evidence, not universal SQL equivalence.",
                            "Blocked conditions are excluded from measured sample sizes.",
                            "Different retrieval modes vary retrieval only; model/tool/attempt/context budgets are held fixed."]}
