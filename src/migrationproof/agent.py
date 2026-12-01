"""Translate, independently execute, retrieve evidence, repair once, verify."""
import hashlib
import sqlglot
from sqlglot import exp
from .execution import execute
from .verification import reconcile
from .repair import propose
from .safety import validate

def run(sql, retriever=None, *, source_engine="sqlite", target_engine="duckdb",
        tables=(), baseline_sql=None):
    validate(sql, source_engine, tables)
    source = execute(source_engine, sql, tables=tables)
    translated = baseline_sql or sqlglot.transpile(sql, read=source_engine, write=target_engine)[0]
    target = execute(target_engine, translated, tables=tables)
    report = {"query_sha256": hashlib.sha256(sql.encode()).hexdigest(),
              "translated_sql": translated, "attempts": 0, "evidence": [],
              "status": "unresolved"}
    if source.error:
        report["error"] = source.error
        return report
    report["baseline"] = ({"passed": False, "error": target.error}
                          if target.error else reconcile(source.rows, target.rows))
    if report["baseline"]["passed"]:
        report["status"] = "verified"
        return report
    if retriever:
        try:
            report["evidence"] = retriever.search("SQLite DuckDB SQL migration semantics " + sql[:1000])
        except Exception:
            report["error"] = "retrieval_failed"
            return report
        tree = sqlglot.parse_one(sql, read=source_engine)
        rule = "null_extrema" if tree.find(exp.Greatest, exp.Least, exp.Max, exp.Min) else "sqlite_division"
        if not report["evidence"] or report["evidence"][0].get("rule") != rule:
            report["error"] = "no_matching_retrieved_rule"
            return report
    candidate = propose(sql, source_engine=source_engine, target_engine=target_engine, tables=tables)
    if candidate is None:
        return report
    report.update(attempts=1, repaired_sql=candidate)
    repaired = execute(target_engine, candidate, tables=tables)
    if repaired.error:
        report["error"] = repaired.error
        return report
    report["verification"] = reconcile(source.rows, repaired.rows)
    if report["verification"]["passed"]:
        report["status"] = "repaired"
    return report
