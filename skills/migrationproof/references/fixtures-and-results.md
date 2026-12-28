# Fixtures and result files

## Generated rows

`--schema "t(a INTEGER, b TEXT)"` creates one table. Repeat it for more tables. The supported types are INTEGER, DOUBLE, TEXT, BOOLEAN and DATE.

Small tables receive every combination of the edge values. Larger ones receive a fixed-seed sample of about 200 rows, so repeated runs use the same data. The sample does not cover every combination: with many columns, write a fixture for the columns that matter.

## Your own rows

Use `--fixture tables.json` when joins, filters or groups need values that line up:

```json
{
  "customers": {
    "columns": {"id": "INTEGER", "region": "TEXT"},
    "rows": [[1, "North"], [2, "north"], [3, null]]
  },
  "orders": {
    "columns": {"customer_id": "INTEGER", "total": "INTEGER"},
    "rows": [[1, 5], [1, 5], [2, 0], [9, 7], [null, 3]]
  }
}
```

A useful fixture contains:

- a NULL in every nullable column the query touches
- repeated rows, to expose lost or added duplicates
- unmatched keys on both sides of each join
- values on each side of every filter boundary, and on it
- an empty group and a group of one, when the query aggregates

Invent the values. Do not copy production records into a fixture.

## Exported results

`compare` expects each file to be a JSON list of rows, each row a list in the same column order:

```json
[[1, "North", 10.5], [2, null, 0]]
```

JSON has fewer types than a database, so an export can hide a type difference or create one. Export decimals the same way on both sides, and dates as ISO 8601 text. Add `--ordered` when order matters, because the checker cannot see the query.

## Limits

- One `SELECT` per side, including `WITH` and `UNION`
- 10,000 result rows, and 15 seconds per query unless `--timeout` is given
- Floating-point results are compared exactly. A difference only in the last digits is rounding, not a logic error: round both queries to an agreed precision and say that you did
- Queries that use the current time or random values cannot be compared until those are replaced with constants
