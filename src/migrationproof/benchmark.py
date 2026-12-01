"""Local smoke benchmark. Upstream qualification is reported separately."""
import platform
import sqlite3
import time
import duckdb
import sqlglot
from .agent import run

QUERIES = ["SELECT 5 / 2", "SELECT -5 / 2", "SELECT 5 / -2",
           "SELECT 5 / 0", "SELECT NULL / 2", "SELECT 5.0 / 2", "SELECT 5 / 2.0"]

def benchmark(retriever=None):
    rows = []
    for sql in QUERIES:
        start = time.perf_counter()
        result = run(sql, retriever)
        rows.append({"status": result["status"], "baseline_passed": result.get("baseline", {}).get("passed", False),
                     "attempts": result["attempts"], "seconds": time.perf_counter()-start})
    return {"kind": "manual_regression_smoke", "qualifying_real_cases": 0,
            "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
            "duckdb": duckdb.__version__, "sqlglot": sqlglot.__version__,
            "retrieval": getattr(retriever, "mode", "none"), "cases": rows,
            "tokens": None, "sie_live": False if retriever is None else retriever.mode == "sie"}
