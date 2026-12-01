"""Exact typed multiset comparison, preserving duplicates."""
from collections import Counter
import math
from decimal import Decimal

def _cell(value):
    if value is None:
        return ("null",)
    if type(value) in (list, tuple):
        return (type(value).__name__, tuple(_cell(v) for v in value))
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Non-finite decimal cannot be verified")
        return ("decimal", value)
    if type(value) not in (bool, int, float, str, bytes):
        raise TypeError("Unsupported result type")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Non-finite result cannot be verified")
    return (type(value).__name__, value)

def reconcile(source, target, *, ordered=False):
    a = [tuple(_cell(v) for v in row) for row in source]
    b = [tuple(_cell(v) for v in row) for row in target]
    missing, extra = Counter(a)-Counter(b), Counter(b)-Counter(a)
    return {"passed": a == b if ordered else not missing and not extra,
            "source_count": len(a), "target_count": len(b),
            "missing_count": sum(missing.values()), "extra_count": sum(extra.values())}
