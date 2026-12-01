"""Fresh spawned process per query. Only validated arithmetic is accepted."""
from dataclasses import dataclass
import multiprocessing as mp
import os
from .safety import validate

@dataclass(frozen=True)
class Execution:
    rows: tuple = ()
    error: str | None = None

def _worker(engine, sql, pipe):
    os.environ.clear()
    try:
        if engine == "sqlite":
            import sqlite3
            connection = sqlite3.connect(":memory:")
            connection.execute("PRAGMA query_only=ON")
        else:
            import duckdb
            connection = duckdb.connect(":memory:", config={
                "enable_external_access": "false", "threads": "1",
                "memory_limit": "64MB", "max_temp_directory_size": "0B"})
        try:
            rows = connection.execute(sql).fetchmany(101)
            pipe.send(Execution(tuple(rows)) if len(rows) <= 100 else Execution(error="row_limit"))
        finally:
            connection.close()
    except Exception:
        pipe.send(Execution(error="execution_error"))
    finally:
        pipe.close()

def execute(engine, sql, timeout=5):
    if engine not in {"sqlite", "duckdb"}:
        raise ValueError("Unsupported engine")
    if not 0 < timeout <= 30:
        raise ValueError("Invalid timeout")
    validate(sql, engine)
    context = mp.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(target=_worker, args=(engine, sql, sender))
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
