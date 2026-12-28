# Agensi listing

Copy for each field of the submission form, in form order. Agensi refuses listing text that links to another website, so keep links out of every field.

## Skill name

SQL Migration Checker: Catch Silent Errors

## Summary

Find out whether a migrated SQL query still returns the same answers. Runs the old and new versions on awkward test data, compares the results value by value, and shows the exact rows that differ.

## What it does

- Runs the original and migrated query on the same test data
- Shows the exact rows that are missing, added or changed
- Explains which database behaviour caused each difference
- Repairs the migrated query and repeats the check
- Compares results you export from other databases
- States what was tested and what was not

## Who it's for

**Data engineers.** Proof that a translated query matches before it goes live. Try: "I moved this query from SQLite to DuckDB. Does it still return the same results?"

**Analytics teams.** The reason a report changed after a warehouse move. Try: "Revenue per order is higher since we migrated. Here are both queries. What changed?"

**Teams using automatic SQL translators.** A check on output that runs but may be wrong. Try: "Check whether sqlglot translated this query correctly."

**Migration consultants.** Evidence to show a client, with example rows. Try: "Compare these two exported result files and explain every difference."

## Full description

A query moved from one database to another can run without an error and still give different answers. Integer division starts returning fractions. A filter stops matching capital letters. Empty values move from the top of a report to the bottom. Nobody notices until a number looks wrong.

This skill checks the answers, not the wording of the query.

### How it works

1. Your agent collects both queries and the column types.
2. It builds test data designed to expose differences: missing values, zeros, negatives, empty text, mixed case and duplicates.
3. It runs both queries on that data and compares every row and value.
4. If they differ, it shows example rows, names the cause, repairs the migrated query and checks again.
5. You receive the final query, the evidence and a plain statement of what was not tested.

### Frameworks & tools

SQLite and DuckDB queries run directly on your machine, in memory. For Postgres, MySQL, Snowflake, BigQuery, SQL Server or Oracle, you run the test queries yourself and the skill compares the exported results. It can also test translations made by sqlglot.

### Why this beats prompting it yourself

Ask an agent whether two queries match and it will usually read them and give an opinion. This skill makes it run them. The included checker counts duplicate rows, keeps text and numbers apart, detects changes in row order, and refuses to report a match when both results are empty.

### Use cases

- Check a translated query before it replaces the original
- Find out why a number changed after a migration
- Test automatic SQL translation on the queries you depend on
- Reconcile results exported from two databases

### Known limitations

- Only SQLite and DuckDB run automatically. Other databases need you to run the queries and export the results.
- It checks one SELECT query at a time, not stored procedures, table changes or bulk data loads.
- A match covers the data tested. It is strong evidence, not a guarantee for every possible input.
- It does not tune performance.

## Technical details

One self-contained Python script plus two reference guides. Requires Python 3.11+ with sqlglot 30.36.0 and duckdb 2.0.1 from PyPI. The agent asks before installing them.

Queries run in separate processes against in-memory databases, with a 15-second limit. DuckDB's access to files and the network is switched off, and only single SELECT statements are accepted. No credentials are used.

Verdicts: match, type_drift, order_mismatch, mismatch, target_error, not_checked. Output is JSON. Exit codes are 0 for a match, 1 for a difference and 2 when nothing could be checked, so the script also suits automated tests.

Apache License 2.0.

## Demo: the request

I'm moving this report from SQLite to DuckDB and used sqlglot to translate it. Is it safe to switch?

```sql
SELECT region, SUM(revenue) / COUNT(*) AS avg_order
FROM orders
WHERE region LIKE 'north'
GROUP BY region
ORDER BY region
```

`orders` has id INTEGER, region TEXT and revenue INTEGER. Region names are typed by hand, so the capitals vary.

## Demo: the result

**Verdict: do not switch yet.** The translated query runs without an error but returns different answers. I repaired it, and the repaired version matches on the same data.

### What sqlglot produced

```sql
SELECT region, SUM(revenue) / NULLIF(COUNT(*), 0) AS avg_order
FROM orders
WHERE region LIKE 'north'
GROUP BY region
ORDER BY region NULLS FIRST
```

### What came back

| Region | SQLite (original) | DuckDB (translated) |
| --- | --- | --- |
| North | 8 | *row missing* |
| north | 7 | 7.5 |

### Why

| Difference | Cause | Repair |
| --- | --- | --- |
| The `North` row disappeared | `LIKE` ignores case in SQLite but not in DuckDB | `ILIKE` |
| 7 became 7.5 | Dividing two integers drops the fraction in SQLite but keeps it in DuckDB | `//` |

### Repaired query

```sql
SELECT region, SUM(revenue) // COUNT(*) AS avg_order
FROM orders
WHERE region ILIKE 'north'
GROUP BY region
ORDER BY region NULLS FIRST
```

Checked again on the same data: **match**, 2 of 2 rows, order included.

### What was tested

Seven orders, covering mixed-case regions, a missing region, a missing revenue value and a region that should be filtered out. Accented letters were not tested: `ILIKE` ignores case for those too, and SQLite does not.

### One decision for you

The original drops the fraction, so an average of 7.5 has been reported as 7. The repaired query keeps that behaviour so your numbers do not move. If the exact average is what you want, use `/` in place of `//` and tell whoever reads the report that the figures will change.

## Compatibility note

Requires Python 3.11+ and an agent that can run terminal commands.

## Categories

1. Data & Databases
2. Testing & Debugging
3. Code Quality & Review

## Tags

sql, database-migration, data-engineering, testing, duckdb, sqlite, sqlglot

## Use cases

- Check a translated query before it replaces the original
- Find out why numbers changed after a warehouse migration
- Test sqlglot output for silent differences
- Reconcile result sets exported from two engines

## Permissions

- **Requires:** Python 3.11+; sqlglot 30.36.0; duckdb 2.0.1
- **Optional:** none
- **Nothing to install:** leave unticked
- **Tools used:** Terminal / Shell, Read Files, Write Files
- **Needs access to:** none
- **File scopes:** `*.sql`, `*.json`

## Note for buyers

For databases other than SQLite and DuckDB, you run the test queries yourself and export the results as JSON.

## Permission notes

The terminal runs the checker. Reading covers your SQL and result files. Writing covers test data and the temporary copy of the script. The checker makes no network calls; the internet is needed only to install the two Python packages.

## Agensi tools

None. If the form suggests any, remove them.

## FAQ

**Does it connect to my database?** No. It runs test data in memory and never asks for a password.

**Does it need my real data?** No. It uses invented rows chosen to expose differences.

**Does it work with Snowflake, BigQuery or Postgres?** Yes, with a manual step. You run both queries on the test data and export the results. The skill compares them.

**Does a match mean the queries are identical?** No. It means they returned the same results on the data tested, and the report says what that data covered.

**Will it change my files?** It shows you the repaired query and leaves applying it to you.
