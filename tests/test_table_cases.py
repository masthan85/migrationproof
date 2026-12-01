import json
from pathlib import Path
import pytest
from migrationproof.agent import run
from migrationproof.execution import Table, execute

@pytest.mark.parametrize("issue", [8541, 8315, 8946])
def test_historical_output_repair(issue):
    records = json.loads((Path(__file__).parents[1] / "cases/historical-results.json").read_text(encoding="utf-8-sig"))
    record = next(r for r in records if r["issue"] == issue)
    rows = {8541: ((1,5),(7,2),(3,None)), 8315: ((None,1),), 8946: ((7,0),)}[issue]
    table = Table("t", (("a","INTEGER"),("b","INTEGER")), rows)
    result = run(record["sql"], source_engine=record["source_dialect"],
                 target_engine=record["target_dialect"], tables=(table,),
                 baseline_sql=record["translated"])
    assert not result["baseline"]["passed"]
    assert result["status"] == "repaired"
    assert result["verification"]["passed"]

def test_mixed_fixture_type_refused():
    table = Table("t", (("a","INTEGER"),), ((1.5,),))
    with pytest.raises(ValueError):
        execute("sqlite", "SELECT a FROM t", tables=(table,))

def test_fixture_cannot_access_external_table():
    table = Table("t", (("a","INTEGER"),), ((1,),))
    with pytest.raises(ValueError):
        execute("duckdb", "SELECT * FROM read_csv('secret')", tables=(table,))
