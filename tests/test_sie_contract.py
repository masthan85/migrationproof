import pytest
from migrationproof.sie import Retrieval
from migrationproof.retrieval import Search
from test_retrieval import CHUNKS, FakeSIE

def test_sdk_adapter_matches_installed_contract(monkeypatch):
    calls = []
    class Client:
        def __init__(self, **kwargs):
            assert kwargs["timeout_s"] == 20
        def encode(self, model, items, **kwargs):
            calls.append(("encode", items))
            return {"dense": [1,0]}
        def score(self, model, query, items, **kwargs):
            calls.append(("score", query, items))
            return {"scores": [{"item_id": "0", "score": 1.0}]}
    import sie_sdk
    monkeypatch.setattr(sie_sdk, "SIEClient", Client)
    monkeypatch.setenv("SIE_API_KEY", "test-only-placeholder")
    service = Retrieval()
    assert service.encode("division") == [1,0]
    assert service.rerank("q", ["d"])["scores"][0]["item_id"] == "0"
    assert calls[-1][2] == [{"id": "0", "text": "d"}]

def test_invalid_rerank_refused():
    class Bad(FakeSIE):
        def rerank(self, query, documents):
            return {"scores": [{"item_id": "999", "score": 1}]}
    with pytest.raises(ValueError):
        Search(CHUNKS, Bad(), mode="sie").search("division")
