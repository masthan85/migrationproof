"""Fresh spawned process per query. Only validated arithmetic is accepted."""
from dataclasses import dataclass
import multiprocessing as mp
import os
import re
from sqlglot.errors import ParseError
from .safety import validate

@dataclass(frozen=True)
class Execution:
    rows: tuple = ()
    error: str | None = None
    error_type: str | None = None


@dataclass(frozen=True)
class Table:
    name: str
    columns: tuple
    rows: tuple

def validate_tables(tables):
    if len(tables) > 4 or len({t.name for t in tables}) != len(tables):
        raise ValueError("Table budget exceeded")
    for table in tables:
        names = [table.name] + [name for name, kind in table.columns]
        if any(not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", name) for name in names):
            raise ValueError("Invalid fixture identifier")
        if not 0 < len(table.columns) <= 16 or len(table.rows) > 100:
            raise ValueError("Fixture budget exceeded")
        if len({name for name, _ in table.columns}) != len(table.columns):
            raise ValueError("Duplicate column")
        kinds = {"INTEGER": int, "DOUBLE": float, "TEXT": str}
        for _, kind in table.columns:
            if kind not in kinds:
                raise ValueError("Unsupported fixture type")
        for row in table.rows:
            if len(row) != len(table.columns):
                raise ValueError("Fixture row width mismatch")
            for value, (_, kind) in zip(row, table.columns):
                if value is not None and type(value) is not kinds[kind]:
                    raise ValueError("Fixture value type mismatch")
                if isinstance(value, str) and len(value) > 1024:
                    raise ValueError("Fixture text budget exceeded")

def _worker(engine, sql, tables, pipe):
    os.environ.clear()
    try:
        if engine == "sqlite":
            import sqlite3
            connection = sqlite3.connect(":memory:")

        else:
            import duckdb
            connection = duckdb.connect(":memory:", config={
                "enable_external_access": "false", "threads": "1",
                "memory_limit": "64MB", "max_temp_directory_size": "0B"})
        try:
            for table in tables:
                columns = ", ".join(f'"{name}" {kind}' for name, kind in table.columns)
                connection.execute(f'CREATE TABLE "{table.name}" ({columns})')
                if table.rows:
                    placeholders = ",".join("?" for _ in table.columns)
                    connection.executemany(f'INSERT INTO "{table.name}" VALUES ({placeholders})', table.rows)
            if engine == "sqlite":
                connection.execute("PRAGMA query_only=ON")
            rows = connection.execute(sql).fetchmany(101)
            pipe.send(Execution(tuple(rows)) if len(rows) <= 100 else Execution(error="row_limit"))
        finally:
            connection.close()
    except Exception as error:
        pipe.send(Execution(error="execution_error", error_type=type(error).__name__))
    finally:
        pipe.close()

def execute(engine, sql, timeout=5, *, tables=()):
    if engine not in {"sqlite", "duckdb"}:
        raise ValueError("Unsupported engine")
    if not 0 < timeout <= 30:
        raise ValueError("Invalid timeout")
    validate_tables(tables)
    try:
        validate(sql, engine, tables)
    except ParseError:
        # An upstream translation can be invalid in the target dialect. Treat that
        # as a verification failure so one malformed baseline/candidate cannot abort
        # the entire repository replay before its evidence is written.
        return Execution(error="execution_error", error_type="ParseError")
    context = mp.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(target=_worker, args=(engine, sql, tables, sender))
    process.start()
    sender.close()
    try:
        if receiver.poll(timeout):
            try:
                return receiver.recv()
            except EOFError:
                return Execution(error="worker_failed")
        return Execution(error="timeout")
    finally:
        if process.is_alive():
            process.terminate()
        process.join()
        receiver.close()
