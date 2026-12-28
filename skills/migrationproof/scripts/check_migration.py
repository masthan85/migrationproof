#!/usr/bin/env python3
"""Check a migrated SQL query by comparing results, not text.

run      execute a source and a target query on the same in-memory fixture
compare  compare two result files exported from any pair of engines

Exit codes: 0 match, 1 difference found, 2 could not be checked.
No database connection, network call or credential is used.
"""
import argparse
from collections import Counter
import datetime
from decimal import Decimal
import itertools
import json
import math
import multiprocessing
from pathlib import Path
import random
import re
import sys

PACKAGES = "sqlglot==30.36.0 duckdb==2.0.1"
ENGINES = ("sqlite", "duckdb")
MAX_ROWS = 10_000
FIXTURE_ROWS = 200
VALUES = {
    "INTEGER": [None, 0, 1, -1, 2, -7, 5],
    "DOUBLE": [None, 0.0, 1.0, -2.5, 0.1, 1e10],
    "TEXT": [None, "", "a", "A", " a ", "10", "9", "é"],
    "BOOLEAN": [None, True, False],
    "DATE": [None, "1969-12-31", "2024-02-29", "2024-12-31", "2025-01-01"],
}


class CheckError(Exception):
    """The comparison could not be carried out."""


def parse_schema(text):
    """Turn 't(a INTEGER, b TEXT)' into (name, [(column, type), ...])."""
    match = re.fullmatch(r"\s*(\w+)\s*\((.+)\)\s*", text)
    if not match:
        raise CheckError(f"Cannot read schema: {text!r}. Expected 't(a INTEGER, b TEXT)'")
    columns = []
    for part in match[2].split(","):
        words = part.split()
        if len(words) != 2 or not re.fullmatch(r"\w+", words[0]) or words[1].upper() not in VALUES:
            raise CheckError(f"Cannot read column {part.strip()!r}. Types: {', '.join(VALUES)}")
        columns.append((words[0], words[1].upper()))
    if len({name.lower() for name, _ in columns}) != len(columns):
        raise CheckError("Duplicate column name")
    return match[1], columns


def edge_rows(columns):
    """Every combination of edge values when small, otherwise a fixed-seed sample."""
    pools = [VALUES[kind] for _, kind in columns]
    if math.prod(map(len, pools)) <= FIXTURE_ROWS:
        return [list(row) for row in itertools.product(*pools)]
    rows = [[None] * len(pools)]
    rows += [[pool[i % len(pool)] for pool in pools] for i in range(max(map(len, pools)))]
    rng = random.Random(0)
    while len(rows) < FIXTURE_ROWS:
        rows.append([rng.choice(pool) for pool in pools])
    return rows


def load_tables(schemas, fixture):
    tables = []
    for text in schemas:
        name, columns = parse_schema(text)
        tables.append({"name": name, "columns": columns, "rows": edge_rows(columns)})
    if fixture:
        for name, table in read_json(fixture).items():
            columns = ", ".join(f"{column} {kind}" for column, kind in table["columns"].items())
            name, columns = parse_schema(f"{name}({columns})")
            if any(len(row) != len(columns) for row in table["rows"]):
                raise CheckError(f"Table {name!r} has a row of the wrong width")
            tables.append({"name": name, "columns": columns, "rows": table["rows"]})
    if len({table["name"].lower() for table in tables}) != len(tables):
        raise CheckError("Duplicate table name")
    return tables


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise CheckError(f"Cannot read {path}: {error}") from error


def require_select(sql, dialect):
    """Accept exactly one read-only query and return its syntax tree."""
    import sqlglot
    from sqlglot import exp
    try:
        trees = [tree for tree in sqlglot.parse(sql, read=dialect) if tree]
    except sqlglot.errors.SqlglotError as error:
        raise CheckError(f"Cannot parse {dialect} SQL: {error}") from error
    if len(trees) != 1 or not isinstance(trees[0], exp.Query):
        raise CheckError("Exactly one SELECT query is allowed")
    if trees[0].find(exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Command):
        raise CheckError("Only read-only queries are allowed")
    return trees[0]


def _worker(engine, sql, tables, pipe):
    try:
        if engine == "sqlite":
            import sqlite3
            connection = sqlite3.connect(":memory:")
        else:
            import duckdb
            connection = duckdb.connect(":memory:", config={
                "enable_external_access": "false", "threads": "1", "memory_limit": "512MB"})
        for table in tables:
            columns = ", ".join(f'"{name}" {kind}' for name, kind in table["columns"])
            connection.execute(f'CREATE TABLE "{table["name"]}" ({columns})')
            if table["rows"]:
                marks = ",".join("?" * len(table["columns"]))
                connection.executemany(f'INSERT INTO "{table["name"]}" VALUES ({marks})', table["rows"])
        if engine == "sqlite":
            connection.execute("PRAGMA query_only=ON")
        rows = connection.execute(sql).fetchmany(MAX_ROWS + 1)
        if len(rows) > MAX_ROWS:
            pipe.send((None, f"More than {MAX_ROWS} result rows"))
        else:
            pipe.send(([tuple(row) for row in rows], None))
    except Exception as error:
        pipe.send((None, f"{type(error).__name__}: {error}"))
    finally:
        pipe.close()


def execute(engine, sql, tables, timeout):
    """Run one query in its own process so that a runaway query can be stopped."""
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(target=_worker, args=(engine, sql, tables, sender))
    process.start()
    sender.close()
    try:
        if not receiver.poll(timeout):
            return None, f"Timed out after {timeout:g} s"
        return receiver.recv()
    except EOFError:
        return None, "The query process ended without a result"
    finally:
        if process.is_alive():
            process.terminate()
        process.join()
        receiver.close()


def typed(value):
    """A key that keeps 1, 1.0, true and '1' apart."""
    if isinstance(value, float) and math.isnan(value):
        return ("float", "NaN")
    if isinstance(value, (list, tuple)):
        return ("list", tuple(typed(item) for item in value))
    if isinstance(value, dict):
        return ("dict", tuple(sorted((str(key), typed(item)) for key, item in value.items())))
    return (type(value).__name__, value)


def loose(value):
    """The same value with its representation removed: 1, 1.0, true, Decimal(1)."""
    if isinstance(value, bool):
        return ("number", float(value))
    if isinstance(value, (int, float, Decimal)):
        number = float(value)
        if math.isnan(number):
            return ("number", "NaN")
        # Integers beyond 2**53 must not collapse into the same float.
        return ("number", int(value) if math.isfinite(number) and value == int(value) else number)
    if isinstance(value, (datetime.date, datetime.time)):
        return ("text", str(value))
    if isinstance(value, (list, tuple)):
        return ("list", tuple(loose(item) for item in value))
    if isinstance(value, dict):
        return typed(value)
    return ("null", None) if value is None else ("text", str(value))


def reconcile(source, target, *, ordered=False):
    """Compare rows as multisets, so that a lost or repeated row is a difference."""
    def rows(key, side):
        return [tuple(key(value) for value in row) for row in side]

    loose_source, loose_target = rows(loose, source), rows(loose, target)
    missing = Counter(loose_source) - Counter(loose_target)
    extra = Counter(loose_target) - Counter(loose_source)
    if not source and not target:
        verdict = "not_checked"
    elif missing or extra:
        verdict = "mismatch"
    elif ordered and loose_source != loose_target:
        verdict = "order_mismatch"
    elif Counter(rows(typed, source)) != Counter(rows(typed, target)):
        verdict = "type_drift"
    else:
        verdict = "match"

    def examples(side, keys, difference):
        """Up to five distinct rows from the difference."""
        found = {}
        for row, key in zip(side, keys):
            if key in difference and key not in found and len(found) < 5:
                found[key] = ", ".join(repr(value) for value in row)
        return list(found.values())

    note = {}
    if not source and not target:
        note["warning"] = "Both results are empty, so nothing was compared. Use data that returns rows."
    return note | {
        "verdict": verdict, "source_rows": len(source), "target_rows": len(target),
        "missing_from_target": sum(missing.values()), "unexpected_in_target": sum(extra.values()),
        "missing_examples": examples(source, loose_source, missing),
        "unexpected_examples": examples(target, loose_target, extra)}


def run(args):
    import sqlglot
    source_sql = read_sql(args.source_sql, args.source_file)
    tree = require_select(source_sql, args.source)
    if args.target_sql or args.target_file:
        target_sql, origin = read_sql(args.target_sql, args.target_file), "supplied"
    else:
        target_sql = sqlglot.transpile(source_sql, read=args.source, write=args.target)[0]
        origin = f"sqlglot {sqlglot.__version__}"
    require_select(target_sql, args.target)
    tables = load_tables(args.schema, args.fixture)
    report = {"source_engine": args.source, "target_engine": args.target,
              "source_sql": source_sql, "target_sql": target_sql, "target_sql_origin": origin,
              "fixture_rows": {table["name"]: len(table["rows"]) for table in tables}}
    source, error = execute(args.source, source_sql, tables, args.timeout)
    if error:
        raise CheckError(f"Source query failed on {args.source}: {error}")
    target, error = execute(args.target, target_sql, tables, args.timeout)
    if error:
        return report | {"verdict": "target_error", "error": error}
    ordered = args.ordered or bool(tree.args.get("order"))
    return report | {"order_checked": ordered} | reconcile(source, target, ordered=ordered)


def compare(args):
    sides = [read_json(args.source_results), read_json(args.target_results)]
    for side in sides:
        if not isinstance(side, list) or any(not isinstance(row, list) for row in side):
            raise CheckError("A result file must be a JSON list of rows, each row a list")
    return {"order_checked": args.ordered} | reconcile(*sides, ordered=args.ordered)


def read_sql(text, path):
    if text:
        return text
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError as error:
        raise CheckError(f"Cannot read {path}: {error}") from error


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    command = commands.add_parser("run", help="execute both queries locally and compare")
    command.add_argument("--source", choices=ENGINES, required=True)
    command.add_argument("--target", choices=ENGINES, required=True)
    group = command.add_mutually_exclusive_group(required=True)
    group.add_argument("--source-sql")
    group.add_argument("--source-file")
    group = command.add_mutually_exclusive_group()
    group.add_argument("--target-sql", help="migrated query; translated by sqlglot when omitted")
    group.add_argument("--target-file")
    command.add_argument("--schema", action="append", default=[],
                         help="'t(a INTEGER, b TEXT)', filled with edge-case rows; repeatable")
    command.add_argument("--fixture", help="JSON file of tables with your own rows")
    command.add_argument("--ordered", action="store_true", help="always compare row order")
    command.add_argument("--timeout", type=float, default=15)
    command.set_defaults(action=run)
    command = commands.add_parser("compare", help="compare two exported JSON result files")
    command.add_argument("source_results")
    command.add_argument("target_results")
    command.add_argument("--ordered", action="store_true")
    command.set_defaults(action=compare)
    args = parser.parse_args(argv)
    try:
        report = args.action(args)
    except CheckError as error:
        report = {"verdict": "not_checked", "error": str(error)}
    except ImportError as error:
        report = {"verdict": "not_checked",
                  "error": f"Missing package {error.name}. Needs {PACKAGES}"}
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return {"match": 0, "not_checked": 2}.get(report["verdict"], 1)


if __name__ == "__main__":
    sys.exit(main())
