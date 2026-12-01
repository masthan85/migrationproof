"""Deterministic comparison for hashable, typed SQL result rows."""
from collections import Counter

def reconcile(source, target):
    a,b = Counter(map(tuple,source)), Counter(map(tuple,target))
    missing, extra = a-b,b-a
    return {"passed": not missing and not extra,
            "source_count":sum(a.values()), "target_count":sum(b.values()),
            "missing_count":sum(missing.values()), "extra_count":sum(extra.values())}
