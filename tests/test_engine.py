import pytest
from migrationproof.agent import run
from migrationproof.execution import execute
from migrationproof.repair import propose
from migrationproof.safety import validate
from migrationproof.verification import reconcile

@pytest.mark.parametrize("a,b", [
    ("5","2"), ("-5","2"), ("5","-2"), ("5","0"), ("NULL","2"),
    ("5.0","2"), ("5","2.0")])
def test_seven_manual_regressions(a,b):
    sql = f"SELECT {a} / {b}"
    source = execute("sqlite", sql)
    target = execute("duckdb", propose(sql))
    assert source.error is None and target.error is None
    assert reconcile(source.rows, target.rows)["passed"]

def test_agent_detects_and_repairs():
    result = run("SELECT -5 / 2 AS result")
    assert not result["baseline"]["passed"]
    assert result["status"] == "repaired"
    assert result["attempts"] == 1

@pytest.mark.parametrize("sql", [
    "DROP TABLE x", "SELECT 1; SELECT 2", "SELECT * FROM read_csv('/tmp/key')",
    "SELECT load_extension('x')", "ATTACH 'x' AS y", "SELECT * FROM secret",
    "WITH x AS (SELECT 1) SELECT * FROM x"])
def test_unsafe_sql_refused(sql):
    with pytest.raises(ValueError):
        validate(sql, "sqlite")

def test_types_and_order():
    assert not reconcile([(True,)], [(1,)])["passed"]
    assert not reconcile([(2,)], [(2.0,)])["passed"]
    assert not reconcile([(None,)], [("None",)])["passed"]
    assert not reconcile([(1,),(2,)], [(2,),(1,)], ordered=True)["passed"]
    with pytest.raises(ValueError):
        reconcile([(float("nan"),)], [(float("nan"),)])

def test_unknown_types_not_guessed():
    assert propose("SELECT (1+2) / 2") is None

def test_timeout():
    assert execute("sqlite", "SELECT 1", timeout=0.000001).error == "timeout"


def test_dialect_parse_failure_is_reported_as_verification_error():
    result = execute("duckdb", "SELECT FROM")
    assert result.error == "execution_error"
    assert result.error_type == "ParseError"


def test_verifier_preserves_report_when_candidate_has_parse_error():
    from migrationproof.orchestration import SQLVerifier

    result = SQLVerifier("SELECT 1", "SELECT FROM", target_engine="duckdb").verify()
    assert not result.passed
    assert result.available
    assert result.diagnostic == "target_execution_error"
    assert result.details["checks"][0]["target_error_type"] == "ParseError"
