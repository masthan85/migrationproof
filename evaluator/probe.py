"""Trusted issue-derived behavioral probes; never put this in model context.

Attribution: tobymao/sqlglot issues 8541, 8315, 8946 (public issue reproducers).
No upstream patch or solution is embedded. Source/target engine behavior is the oracle.
"""
import json
import sys
import sqlglot


def verify(case):
    if case == "sqlglot-8541":
        queries, read, write = ["SELECT MAX(a,b) FROM t", "SELECT MIN(a,b) FROM t"], "sqlite", "duckdb"
    elif case == "sqlglot-8315":
        queries, read, write = ["SELECT GREATEST(a,b) FROM t", "SELECT LEAST(a,b) FROM t",
                                "SELECT GREATEST(a,b,c) FROM t", "SELECT LEAST(a,b,c) FROM t"], "duckdb", "sqlite"
    elif case == "sqlglot-8946":
        queries, read, write = ["SELECT a/b FROM t"], "sqlite", "duckdb"
    else:
        raise ValueError("Unregistered probe")
    output = []
    for query in queries:
        tree = sqlglot.parse_one(query, read=read)
        if case == "sqlglot-8946":
            from sqlglot.optimizer.annotate_types import annotate_types
            from sqlglot.optimizer.qualify import qualify
            schema = {"t": {"a": "INT", "b": "INT"}}
            tree = annotate_types(qualify(tree, schema=schema, dialect=read), schema=schema, dialect=read)
        output.append(tree.sql(write))
    # This process contains untrusted upstream code. It emits candidate SQL only;
    # it has NO authority to declare equivalence. Trusted host processes verify it.
    return {"translations": output}


if __name__ == "__main__":
    try:
        result = verify(sys.argv[1])
    except Exception:
        result = {"error": "translation_failed"}
    print(json.dumps(result))
    raise SystemExit(0 if "translations" in result else 1)
