"""Controlled trials with explicit provenance and nulls for unobserved metrics."""
from dataclasses import asdict
import json
import statistics
import time
from .orchestration import EngineeringAgent, AgentBudget
from .repository_tools import digest


MODES = ("none", "lexical", "sie_embeddings", "sie_rerank", "deterministic")


def compare(case_ids, factory, *, repeats=1, budget=AgentBudget(), modes=MODES,
            model_identity=None):
    """factory(case_id, mode, trial) must create fresh verifier/workspace/model state.

    Returns {problem, verifier, model, repository?, retriever?, deterministic?}.
    The deterministic callable returns the original engine's measured report.
    """
    if not 1 <= repeats <= 10 or not case_ids or len(case_ids) > 30:
        raise ValueError("Invalid evaluation sample budget")
    if set(modes) - set(MODES) or len(modes) != len(set(modes)):
        raise ValueError("Invalid evaluation modes")
    trials, fingerprints, conditions = [], {}, {}
    for trial in range(repeats):
        for case_id in case_ids:
            for mode in modes:
                start = time.perf_counter()
                record = {"case": case_id, "mode": mode, "trial": trial,
                          "qualification": "not_qualified", "budget": asdict(budget)}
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
        regression_passed = sum(t.get("metrics", {}).get("regression_passed") or 0 for t in measured)
        summary[mode]["regression_pass_rate"] = regression_passed / regression_total if regression_total else None
    return {"schema_version": 1, "kind": "controlled_agent_evaluation", "repeats": repeats,
            "model": model_identity, "qualifying_repository_cases": 0, "trials": trials,
            "summary": summary,
            "limitations": ["Supplied fixtures are finite evidence, not universal SQL equivalence.",
                            "Blocked conditions are excluded from measured sample sizes.",
                            "Different retrieval modes vary retrieval only; model/tool/attempt/context budgets are held fixed."]}
