import json
from types import SimpleNamespace
import pytest
from migrationproof.indexing import Chunk, index_files
from migrationproof.retrieval import Search
from migrationproof.audit import append
from migrationproof.agent import run

CHUNKS = [Chunk("division", "SQLite DuckDB integer division semantics", "https://github.com/example/a", "abc", "sqlite_division"),
          Chunk("other", "unrelated timestamp conversion", "https://github.com/example/b", "abc")]

class FakeSIE:
    def encode(self, text):
        return [1, 0] if "division" in text else [0, 1]
    def rerank(self, query, documents):
        return {"scores": [{"item_id": str(i), "score": float("division" in text)}
                           for i, text in enumerate(documents)]}

def test_semantic_retrieval_fixture():
    assert Search(CHUNKS, FakeSIE(), mode="sie").search("division")[0]["id"] == "division"

def test_lexical_control():
    assert Search(CHUNKS).search("division")[0]["id"] == "division"

def test_retrieval_agent_evidence():
    result = run("SELECT 5/2", Search(CHUNKS, FakeSIE(), mode="sie"))
    assert result["status"] == "repaired"
    assert result["evidence"][0]["id"] == "division"

def test_index_boundary(tmp_path):
    (tmp_path / "x.sql").write_text("SELECT 1")
    chunks = index_files(tmp_path, ["x.sql"], source="https://github.com/example/repo", revision="abc")
    assert chunks[0].revision == "abc"
    for name in ["../secret.sql", ".env", "x.key"]:
        with pytest.raises(ValueError):
            index_files(tmp_path, [name], source="https://github.com/example/repo", revision="abc")

def test_audit_redacts_sql(tmp_path):
    path = tmp_path / "audit.jsonl"
    append(path, {"status": "unresolved", "attempts": 0, "sql": "SECRET", "error": "KEY"})
    assert "SECRET" not in path.read_text() and "KEY" not in path.read_text()
    assert json.loads(path.read_text())["status"] == "unresolved"


def test_retrieval_gates_repair():
    wrong = [Chunk("wrong", "unrelated context", "https://github.com/example/a", "abc", "null_extrema")]
    result = run("SELECT 5/2", Search(wrong))
    assert result["status"] == "unresolved"
    assert result["error"] == "no_matching_retrieved_rule"
