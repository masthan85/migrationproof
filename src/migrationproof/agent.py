"""Translate, independently execute, retrieve evidence, repair once, verify."""
import hashlib
import sqlglot
from .execution import execute
from .verification import reconcile
from .repair import propose
from .safety import validate

def run(sql, retriever=None):
    validate(sql, "sqlite")
    source = execute("sqlite", sql)
    translated = sqlglot.transpile(sql, read="sqlite", write="duckdb")[0]
    target = execute("duckdb", translated)
    report = {"query_sha256": hashlib.sha256(sql.encode()).hexdigest(),
              "translated_sql": translated, "attempts": 0, "evidence": [],
              "status": "unresolved"}
    if source.error or target.error:
        report["error"] = source.error or target.error
        return report
    report["baseline"] = reconcile(source.rows, target.rows)
    if report["baseline"]["passed"]:
        report["status"] = "verified"
        return report
    if retriever:
        report["evidence"] = retriever.search("SQLite DuckDB integer division semantics")
    candidate = propose(sql)
    if candidate is None:
        return report
    report.update(attempts=1, repaired_sql=candidate)
    repaired = execute("duckdb", candidate)
    if repaired.error:
        report["error"] = repaired.error
        return report
    report["verification"] = reconcile(source.rows, repaired.rows)
    if report["verification"]["passed"]:
        report["status"] = "repaired"
    return report
