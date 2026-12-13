"""Studio transport, audit and failure boundaries. No real inference."""

import time
from threading import Event

import pytest
from fastapi.testclient import TestClient

from migrationproof import studio as api
from migrationproof import studio_engine as engine

URL = "http://" + api.HOST
SECRET = "sensitive-sentinel-79429"
DEMO = {"kind": "demo", "caseId": "8946", "paid": True}
RUN = next(engine.saved())
APPLY = {"kind": "apply", "caseId": "8541", "report": RUN["id"]}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(engine, "WORK", tmp_path)
    monkeypatch.delenv("SIE_API_KEY", raising=False)
    with TestClient(
        api.app, base_url=URL, headers={"X-Studio": api.TOKEN, "Origin": URL}
    ) as client:
        yield client
        wait()


def wait():
    until = time.monotonic() + 6
    while api.active and time.monotonic() < until:
        time.sleep(0.01)
    assert api.active is None


def run(client, body):
    response = client.post("/api/jobs", json=body)
    assert response.status_code == 202, response.text
    wait()
    return engine.read(engine.WORK / response.json()["id"] / "result.json")


def test_guards(client):
    for header in [
        {"Origin": "https://evil.invalid"},
        {"Host": "other"},
        {"X-Studio": ""},
    ]:
        assert client.post("/api/jobs", json=APPLY, headers=header).status_code == 403
    for field in [
        {"caseId": "8316"},
        {"report": "../some/path"},
        {"checkout": "/tmp"},
        {"approve": "true"},
        {"mode": "shell"},
    ]:
        assert client.post("/api/jobs", json=APPLY | field).status_code == 422
    for kind in ["demo", "engineering"]:
        assert (
            client.post(
                "/api/jobs", json=DEMO | {"paid": False, "kind": kind}
            ).status_code
            == 403
        )
        assert client.post("/api/jobs", json=DEMO | {"kind": kind}).status_code == 409


def test_safety(client):
    assert (
        client.post(
            "/api/jobs", json=APPLY | {"approve": True, "digest": "0" * 64}
        ).status_code
        == 403
    )
    assert (
        run(client, APPLY)["error"] == "explicit_approval_proposal_and_target_required"
    )
    rejected = next(
        d
        for d in engine.saved()
        if d.get("replay") and d["replay"]["status"] == "unverified_proposal"
    )
    body = APPLY | {
        "caseId": "8315",
        "report": rejected["id"],
        "approve": True,
        "digest": rejected["diff_sha256"],
    }
    assert client.post("/api/jobs", json=body).status_code == 403


def test_missing_docker(client, monkeypatch):
    monkeypatch.setattr(engine, "image", lambda: "")
    assert (
        run(client, APPLY | {"kind": "verify"})["error"]
        == "docker_or_evaluator_unavailable"
    )


@pytest.mark.parametrize("failure", [TimeoutError, RuntimeError])
def test_failure(client, monkeypatch, failure):
    monkeypatch.setenv("SIE_API_KEY", SECRET)

    def execute(req, parent, proposal, emit):
        emit({"action": "embed", "info": SECRET})
        raise failure(SECRET)

    monkeypatch.setattr(engine, "execute", execute)
    result = run(client, DEMO)
    assert result["status"] == "failed"
    assert ("timeout" in result["error"]) == (failure == TimeoutError)
    assert SECRET not in str(result)
    assert SECRET not in client.get("/api/state").text
    assert SECRET not in client.post("/api/jobs", json={"caseId": SECRET}).text


def test_exclusion_and_sse(client, monkeypatch):
    ready, release = Event(), Event()

    def execute(req, parent, proposal, emit):
        emit({"action": "checking"})
        ready.set()
        release.wait(5)
        return proposal["replay"]

    monkeypatch.setattr(engine, "execute", execute)
    job = APPLY | {"kind": "verify"}
    identity = client.post("/api/jobs", json=job).json()["id"]
    assert ready.wait(2)
    try:
        assert client.post("/api/jobs", json=job).status_code == 409
        assert client.get("/api/state").json()["active"]["id"] == identity
        with client.stream("GET", "/api/events/" + identity) as response:
            assert response.headers["content-type"].startswith("text/event-stream")
            assert (
                "checking" in response.text
                if response.is_stream_consumed
                else b"checking" in response.read()
            )
    finally:
        release.set()
    wait()


@pytest.mark.parametrize(
    "case_id,expected", [("8541", "verified_repair"), ("8315", "unverified_proposal")]
)
def test_dispatch_verification(client, monkeypatch, case_id, expected):
    record = next(
        d
        for d in engine.saved()
        if d["caseId"] == case_id and d.get("replay") and d["mode"] == "sie_rerank"
    )
    monkeypatch.setattr(engine, "image", lambda: "sha256:" + "0" * 64)
    monkeypatch.setattr(engine, "prepare", lambda case, parent: parent / "disposable")

    def verify(case, args, parent, budget):
        assert engine.read(args.proposal)["diff_sha256"] == record["diff_sha256"]
        assert args.checkout.parent == parent
        return record["replay"]

    monkeypatch.setattr(engine.phase2, "verify_proposal", verify)
    assert (
        run(client, {"kind": "verify", "caseId": case_id, "report": record["id"]})[
            "status"
        ]
        == expected
    )


def test_bounded_retrieval_contract(client, monkeypatch):
    """Exercise the real retriever against an isolated SDK boundary, with no network."""
    import sie_sdk

    from migrationproof.context import Evidence

    calls = []

    class OfflineSDK:
        def __init__(self, api_key, base_url, timeout_s):
            assert api_key == SECRET and base_url == "https://api.superlinked.com"

        def encode(self, model, input, **kwargs):
            assert kwargs["max_oom_retries"] == 0
            calls.append(("encode", model))
            return {"dense": [1.0, 2.0], "usage": {"input_tokens": 2}}

        def score(self, model, query, items, **kwargs):
            assert kwargs["max_oom_retries"] == 0
            calls.append(("score", model))
            assert len(items) == 2
            return {
                "scores": [{"item_id": str(i), "score": float(i)} for i in range(2)]
            }

    monkeypatch.setattr(sie_sdk, "SIEClient", OfflineSDK)
    monkeypatch.setenv("SIE_API_KEY", SECRET)
    for key, value in engine.MODELS.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(engine, "prepare", lambda case, parent: parent)
    case = engine.CASES["8946"]
    index = engine.read(engine.ROOT / "docs/studio/evidence-index.json")
    chunks = [
        Evidence(i, "test snippet", case.repository, case.revision, **entry)
        for i, entry in index.items()
    ]
    monkeypatch.setattr(engine.phase2, "index_repository", lambda *a, **kw: chunks)
    result = run(client, DEMO)
    assert result["status"] == "ranked", result
    assert calls == [("encode", "BAAI/bge-m3")] * 3 + [
        ("score", "Qwen/Qwen3-Reranker-0.6B")
    ]
    assert len(result["ranked"]) == 2
    assert result["metrics"]["retrieval_provider_calls"] == 4
    assert SECRET not in str(result)


def test_approval_dispatch_only(client, monkeypatch):
    """Verify request binding without authorising or applying any actual change."""
    monkeypatch.setattr(engine, "image", lambda: "sha256:" + "0" * 64)
    monkeypatch.setattr(engine, "prepare", lambda case, parent: parent / "disposable")

    def check(case, args, parent, budget):
        assert args.checkout == parent / "disposable"
        assert (
            args.approve_shared_change
            and args.reviewed_diff_sha256 == RUN["diff_sha256"]
        )
        assert engine.read(args.proposal)["patch"] == RUN["patch"]
        return {"status": "test_boundary"}

    monkeypatch.setattr(engine.phase2, "apply_reviewed", check)
    assert (
        run(client, APPLY | {"approve": True, "digest": RUN["diff_sha256"]})["status"]
        == "test_boundary"
    )
