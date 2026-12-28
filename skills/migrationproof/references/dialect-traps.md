# Dialect traps

Use this list to decide what data a check needs. The first section was reproduced with the bundled checker. The second lists commonly documented behaviour that the checker cannot execute, so treat each entry as a lead and confirm it on the user's own version and settings.

## Reproduced: SQLite and DuckDB

Observed with sqlglot 30.36.0 and DuckDB 2.0.1.

| Trap | SQLite | DuckDB | Data that exposes it |
| --- | --- | --- | --- |
| `a / b` on integers | Truncates: `5 / 2` is `2` | `2.5` | Operands that do not divide evenly |
| Division by zero | NULL | `inf`, `-inf` or `nan` | A zero divisor |
| Largest of several columns | `MAX(a, b)` is NULL if any argument is NULL | `GREATEST(a, b)` ignores NULLs | One NULL argument |
| `ORDER BY a` | NULLs first | NULLs last | A NULL in the sort key |
| `LIKE 'a'` | Matches `A` as well | Case-sensitive | Mixed-case text |
| `UPPER('é')` | Leaves `é` unchanged | `É` | Non-ASCII letters |
| `CAST('' AS INTEGER)` | `0` | Raises a conversion error | Empty or non-numeric text |
| `a > b` | `0` or `1` | `false` or `true` | Any row; reported as `type_drift` |

Repairs from SQLite to DuckDB that preserve the SQLite result:

- Integer division: `a // NULLIF(b, 0)`
- Scalar `MAX(a, b)`: `CASE WHEN a IS NULL OR b IS NULL THEN NULL ELSE GREATEST(a, b) END`
- NULL order: `ORDER BY a NULLS FIRST`
- Case-insensitive `LIKE`: `ILIKE`, which also folds non-ASCII letters, unlike SQLite

sqlglot 30.36.0 handled the scalar `MAX` and NULL order cases itself. It did not handle integer division or `LIKE` case, so its output still needs checking.

## Leads for other engines: confirm before relying on them

**Division.** Integer division truncates in Postgres and SQL Server. It returns a fraction in Snowflake, BigQuery and MySQL.

**NULL order, ascending.** NULLs sort last by default in Postgres, Oracle and Snowflake, and first in MySQL, SQL Server and BigQuery. State `NULLS FIRST` or `NULLS LAST` where the engine supports it.

**`GREATEST` and `LEAST`.** Postgres ignores NULL arguments. MySQL, Oracle, Snowflake and BigQuery return NULL if any argument is NULL.

**Empty strings.** Oracle treats `''` as NULL. This changes filters, counts and concatenation.

**Text comparison.** MySQL and SQL Server often use case-insensitive collations by default. Postgres, Snowflake, BigQuery and Oracle normally compare case-sensitively. Joins and `GROUP BY` on text are affected as well as filters.

**Date difference.** MySQL's `DATEDIFF(end, start)` and Snowflake's `DATEDIFF(unit, start, end)` take opposite argument orders. Some engines count boundaries crossed, others count elapsed units: test 31 December to 1 January.

**Day of week.** Numbering starts at 0 or 1, on Sunday or Monday, depending on the engine, the function and sometimes the session settings.

**Time zones.** Types that look alike may store an instant or a local time. Test a timestamp near midnight UTC and one inside a daylight-saving change.

**Decimals.** Result precision and rounding differ in division, `AVG` and `ROUND`. Test values ending in exactly 5 at the rounding digit.
