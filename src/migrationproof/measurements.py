"""Aggregate reported usage without inventing unknown charges or exchange rates."""
from decimal import Decimal


def _sum_known(values):
    return sum(values) if all(value is not None for value in values) else None


def _credits(usage):
    for field in ("credits_debited_decimal", "credits_charged_decimal", "credits_debited", "credits_charged", "credits"):
        if field in usage:
            return Decimal(str(usage[field]))
    return None


def summarize(report):
    actions = report.get("actions", [])
    model_calls = [event for event in actions if event["action"] in {"model", "model_failure"}]
    retrieval_calls = [event for event in report.get("retrieval_events", [])
                       if event["action"] in {"embed", "rerank"} and not event.get("cache_hit")]
    provider_calls = [event.get("provider_usage", {}) for event in model_calls]
    provider_calls += [event.get("usage", {}) for event in retrieval_calls]
    credits = [_credits(usage) for usage in provider_calls]
    known_credits = sum((amount for amount in credits if amount is not None), Decimal(0))
    complete_credits = all(amount is not None for amount in credits)
    costs = [e.get("cost", e.get("provider_usage", {}).get("cost_usd")) for e in model_calls]
    currencies = {e.get("provider_usage", {}).get("cost_currency") for e in model_calls
                  if e.get("cost") is not None or e.get("provider_usage", {}).get("cost_usd") is not None}
    currency = next(iter(currencies)) if len(currencies) == 1 and all(value is not None for value in costs) else None
    reported_cost = _sum_known(costs)
    result = {
        "model_calls": len(model_calls),
        "model_input_tokens": _sum_known([e.get("input_tokens") for e in model_calls]),
        "model_output_tokens": _sum_known([e.get("output_tokens") for e in model_calls]),
        "model_latency_seconds": sum(e.get("seconds", 0) for e in model_calls),
        "retrieval_provider_calls": len(retrieval_calls),
        "retrieval_input_tokens": _sum_known([e.get("usage", {}).get("input_tokens") for e in retrieval_calls]),
        "retrieval_latency_seconds": sum(e.get("seconds", 0) for e in report.get("retrieval_events", [])
                                         if e["action"] == "search"),
        "sie_credits": str(known_credits) if complete_credits else None,
        "observed_sie_credits": str(known_credits),
        "credits_complete": complete_credits,
        "provider_reported_cost": reported_cost,
        "cost_currency": currency,
        "cost_usd": reported_cost if currency == "USD" else None,
    }
    verification = report.get("verification", report.get("baseline", {}))
    total, passed = verification.get("regression_total"), verification.get("regression_passed")
    result["regression_passed"], result["regression_total"] = passed, total
    result["regression_pass_rate"] = passed / total if total and passed is not None else None
    result["regression_suite_status"] = verification.get("regression_suite_status", "not_reported")
    result["regression_failure_count"] = verification.get("regression_failures", 0)
    result["regression_exception_count"] = len(verification.get("regression_exceptions", []))
    return result
