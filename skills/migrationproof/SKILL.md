---
name: migrationproof
description: Proves whether a migrated SQL query still returns the same answers by executing source and target queries on edge-case data and comparing typed results. Use when the user converts, ports or translates SQL between database engines or dialects (SQLite, DuckDB, Postgres, MySQL, Snowflake, BigQuery, SQL Server, Oracle), checks sqlglot output, asks whether two queries are equivalent, or reports that numbers changed after a warehouse migration. Do not use for query performance tuning, schema design or bulk data copying.
summary: Catch SQL migrations that run without errors but return different answers. Executes both queries on edge-case data, compares typed results, and shows the exact rows that differ.
version: 1.0.0
license: Apache-2.0
tags:
  - sql
  - database-migration
  - data-engineering
  - testing
  - duckdb
  - sqlite
  - sqlglot
keywords:
  - sql migration
  - sql dialect translation
  - query equivalence
  - migration testing
  - data reconciliation
  - warehouse migration
use_cases:
  - Check a translated query before it replaces the original
  - Find out why numbers changed after a warehouse migration
  - Test sqlglot output for silent differences
  - Reconcile result sets exported from two engines
---

# MigrationProof

A migrated query can parse, run and still return different answers. Reading the two versions side by side rarely reveals it, because the differences live in engine behaviour: integer division, NULL handling, sort order, case rules. So do not judge a migration by how the SQL looks. Run both versions on data chosen to expose differences, and let the results decide.

## Setup

The checker, `scripts/check_migration.py`, is one self-contained file. It needs Python 3.11 or later and two public PyPI packages:

```
python -m pip install sqlglot==30.36.0 duckdb==2.0.1
```

Check whether they are already available. If not, ask the user before installing, and prefer a virtual environment. If your platform has you run bundled scripts from a temporary file, use that file's path in the commands below. Run the script unchanged, because an edited checker no longer proves anything.

The checker runs everything in memory. It opens no database connection, makes no network call and needs no credentials.

## Workflow

### 1. Establish the facts

Find out the source engine, the target engine, the original query, the migrated query if there is one, and the column types. Take types from DDL when available. Ask only for what cannot be found, since a guessed type can hide the very difference you are looking for.

### 2. List the likely traps

Read `references/dialect-traps.md` and note which entries apply to this query. They tell you what data the check must contain.

### 3. Run the check

**Both engines are SQLite or DuckDB.** Execute both queries locally:

```
python scripts/check_migration.py run --source sqlite --target duckdb \
  --schema "orders(total INTEGER, items INTEGER)" \
  --source-sql "SELECT total / items FROM orders" \
  --target-sql "SELECT total / items FROM orders"
```

`--schema` fills the table with NULLs, zeros, negatives, empty strings, mixed case and similar values. Leave out `--target-sql` to test sqlglot's own translation. For longer queries use `--source-file` and `--target-file`. When the query has joins or filters that generated values would never satisfy, write a small fixture as described in `references/fixtures-and-results.md`.

**Any other engine.** The checker cannot run Postgres, Snowflake and the rest. Write the fixture as `CREATE TABLE` and `INSERT` statements for each engine, have the user run them with both queries in a scratch schema, export the results as JSON, then compare:

```
python scripts/check_migration.py compare source.json target.json
```

Do not substitute DuckDB or SQLite for an engine they merely resemble and report the result as proof. If the user cannot run the engines, give the likely traps as unverified risks.

### 4. Read the verdict

| Verdict | Meaning | What to do |
| --- | --- | --- |
| `match` | Same rows, same types, on this data | Check that the data covered the traps from step 2 |
| `type_drift` | Same values, different types, such as `1` and `true` | Ask whether anything downstream depends on the type |
| `order_mismatch` | Same rows in a different order | Usually NULL placement or ties in `ORDER BY` |
| `mismatch` | Different rows | Diagnose from the example rows |
| `target_error` | The migrated query failed | Fix the error, then run again |
| `not_checked` | No comparison took place | Resolve the cause. This is never a pass |

Row order is compared when the source query has a top-level `ORDER BY`. If the sort key has ties, the order within a tie is undefined on both engines, so a difference there is not a migration defect.

### 5. Repair and prove it

Change the smallest part of the target query that explains the example rows, then run the same check again on the same data. Do not remove awkward rows from the fixture or weaken the comparison to obtain a match. After three unsuccessful repairs, stop and report what is known.

Some differences need a decision, not a repair: the original may have been wrong, and the target's behaviour may be what the business wants. Put that choice to the user.

Show the final diff and leave applying it to the user. Do not run migrated SQL against a real database unless they ask for that specifically.

## Report

Lead with the verdict, then give:

- the final target query
- each difference found, with one example row and the engine behaviour that causes it
- what the data covered, and what it did not
- anything that was not executed, stated plainly

A match is strong evidence on the data tested. It is not a proof for every possible input, so say "matched on 49 edge-case rows", not "equivalent".
