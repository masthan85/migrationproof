"""Fixed public issue reproductions, separate from the restricted agent.

No user SQL, credentials, files, extensions, or remote databases are accepted.
Run this module in a fresh child process with a wall-clock limit.
"""
import json
import sqlite3
import duckdb
import sqlglot

def reproduce():
    results = []
    sqlite = sqlite3.connect(":memory:")
    duck = duckdb.connect(":memory:", config={"enable_external_access": "false", "threads": "1", "memory_limit": "64MB"})
    try:
        for connection in (sqlite, duck):
            connection.execute("CREATE TABLE t(a INTEGER, b INTEGER)")
            connection.execute("INSERT INTO t VALUES (1,5),(7,2),(3,NULL)")
        sql = "SELECT MAX(a,b) FROM t"
        translated = sqlglot.transpile(sql, read="sqlite", write="duckdb")[0]
        expected = sqlite.execute(sql).fetchall()
        try:
            actual = duck.execute(translated).fetchall()
            error = None
        except Exception as exc:
            actual, error = None, type(exc).__name__
        results.append({"issue": 8541, "source_dialect": "sqlite", "target_dialect": "duckdb",
                        "sql": sql, "translated": translated, "source": expected, "target": actual,
                        "error": error, "reproduced": error is not None or expected != actual})
        sqlite.execute("DELETE FROM t")
        duck.execute("DELETE FROM t")
        for connection in (sqlite, duck):
            connection.execute("INSERT INTO t VALUES (NULL,1)")
        sql = "SELECT GREATEST(a,b) AS hi, LEAST(a,b) AS lo FROM t"
        translated = sqlglot.transpile(sql, read="duckdb", write="sqlite")[0]
        expected = duck.execute(sql).fetchall()
        actual = sqlite.execute(translated).fetchall()
        results.append({"issue": 8315, "source_dialect": "duckdb", "target_dialect": "sqlite",
                        "sql": sql, "translated": translated, "source": expected, "target": actual,
                        "reproduced": expected != actual})

        from sqlglot.optimizer.annotate_types import annotate_types
        from sqlglot.optimizer.qualify import qualify
        schema = {"t": {"a": "INT", "b": "INT"}}
        for connection in (sqlite, duck):
            connection.execute("DELETE FROM t")
            connection.execute("INSERT INTO t VALUES (7,0)")
        sql = "SELECT a / b FROM t"
        tree = sqlglot.parse_one(sql, read="sqlite")
        tree = annotate_types(qualify(tree, schema=schema, dialect="sqlite"),
                              schema=schema, dialect="sqlite")
        translated = tree.sql("duckdb")
        expected = sqlite.execute(sql).fetchall()
        try:
            actual = duck.execute(translated).fetchall()
            error = None
        except Exception as exc:
            actual, error = None, type(exc).__name__
        results.append({"issue": 8946, "source_dialect": "sqlite", "target_dialect": "duckdb",
                        "sql": sql, "translated": translated, "source": expected, "target": actual,
                        "error": error, "reproduced": error is not None or expected != actual})
    finally:
        sqlite.close()
        duck.close()
    for result in results:
        result["url"] = f"https://github.com/tobymao/sqlglot/issues/{result['issue']}"
        result["sqlglot"] = sqlglot.__version__
        result["sqlite"] = sqlite3.sqlite_version
        result["duckdb"] = duckdb.__version__
        result["agent_supported"] = False
        result["historical_snapshot_agent_supported"] = True
        result["qualifies"] = False
        result["historical_release_commit"] = "2e86ded7d0f6474e9041882058358616fb911464"
        result["qualification"] = "candidate_only_requires_pinned_upstream_revision_and_criteria_review"
    return results

if __name__ == "__main__":
    print(json.dumps(reproduce(), indent=2))
