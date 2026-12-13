"""Show recorded SQLGlot #8946 evidence, or explicitly request one live ranking."""
import argparse
import json
import os
from pathlib import Path
import time

from migrationproof.case_runner import RepositoryCase, validate_checkout
from migrationproof.context import ContextRetriever, RetrievalBudget, index_repository
from migrationproof.sie import Retrieval

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261202-235135-sqlglot-8946-deepseek-sie_rerank.json"


def bounded_retriever(by_id, search):
    selected = [by_id[i] for i in search["evidence_ids"][:2]]
    retriever = ContextRetriever(selected, mode="sie_rerank", service=Retrieval(), cache=None,
                                 budget=RetrievalBudget(max_chunks=2, shortlist=2, top_k=2))
    retriever.set_deadline(time.monotonic() + 90)
    return retriever


def show(args):
    case = RepositoryCase.load(ROOT / "cases/repository/sqlglot-8946.json")
    root = validate_checkout(case, args.checkout)
    chunks = index_repository(root, case.readable, repository=case.repository, revision=case.revision)
    by_id = {chunk.id: chunk for chunk in chunks}
    report = json.loads((ROOT / "benchmarks" / RUN).read_text(encoding="utf-8-sig"))
    events = report["retrieval_events"]
    search = next(e for e in events if e["action"] == "search")
    print("SQLGlot #8946 |", case.revision, "|", case.symptom)
    print("HISTORICAL SIE execution |", RUN, "|", report["model"])
    for name in ("embed", "rerank"):
        event = next(e for e in events if e["action"] == name and not e["cache_hit"])
        print("First recorded cache miss:", name, round(event["seconds"], 3), "s", event["usage"])
    for rank, identity in enumerate(search["evidence_ids"], 1):
        chunk = by_id[identity]
        print("Recorded rank", rank, chunk.path, "lines", chunk.start_line, "-", chunk.end_line, identity[:12])
    print("Recorded Relay decisions:", " -> ".join(e["action_name"] for e in report["actions"] if e["action"] == "model"))
    print("Recorded metrics:", json.dumps(report["metrics"]))
    replay = json.loads((ROOT / "benchmarks" / ("20261203-113141-reverify-" + RUN)).read_text(encoding="utf-8-sig"))
    print("Saved independent replay:", replay["status"], "|", replay["verification"]["regression_passed"], "passes")
    if not args.live:
        print("Offline inspection complete. Zero SIE requests.")
        return
    if not os.getenv("SIE_API_KEY"):
        raise ValueError("missing key")
    os.environ.update(SIE_BASE_URL="https://api.superlinked.com", SIE_EMBED_MODEL="BAAI/bge-m3",
                      SIE_RERANK_MODEL="Qwen/Qwen3-Reranker-0.6B")
    # Fix the candidate set for a reproducible, low-cost ranking demonstration.
    retriever = bounded_retriever(by_id, search)
    print("LIVE | fresh encode x3 (query + two source chunks), score x1; no Relay call", flush=True)
    ranked = retriever.search(case.symptom)
    for event in retriever.events:
        if event["action"] in {"embed", "rerank"}:
            print("LIVE", "SIEClient.encode" if event["action"] == "embed" else "SIEClient.score",
                  "cache_hit =", event["cache_hit"], round(event["seconds"], 3), "s", event["usage"])
    for rank, item in enumerate(ranked, 1):
        print("LIVE returned rank", rank, item["path"], item["start_line"], item["end_line"], item["id"][:12])
        print(item["text"].strip()[:180])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--live", action="store_true", help="spend credits on four retrieval SDK calls")
    try:
        show(parser.parse_args())
    except Exception as exc:
        raise SystemExit(f"Demo stopped ({type(exc).__name__}). Check checkout, key and provider availability.") from None
