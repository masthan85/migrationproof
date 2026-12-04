"""Replay historical generated SQL; compare identical fixtures across retrieval modes."""
import json
import time
from pathlib import Path
from .agent import run
from .execution import Table

def replay(records, retriever=None):
    results = []
    fixtures = {8541: ((1,5),(7,2),(3,None)), 8315: ((None,1),), 8946: ((7,0),)}
    for record in records:
        table = Table("t", (("a","INTEGER"),("b","INTEGER")), fixtures[record["issue"]])
        start = time.perf_counter()
        report = run(record["sql"], retriever, source_engine=record["source_dialect"],
                     target_engine=record["target_dialect"], tables=(table,),
                     baseline_sql=record["translated"])
        report.update(issue=record["issue"], seconds=time.perf_counter()-start)
        results.append(report)
    return {"kind": "historical_generated_sql_replay", "qualifying_real_cases": 0,
            "retrieval": getattr(retriever, "mode", "none"), "cases": results,
            "tokens": None, "reasoning_model": None}

if __name__ == "__main__":
    import argparse
    from .retrieval import Search
    from .indexing import Chunk
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    parser.add_argument("--mode", choices=["none", "lexical", "sie"], default="none")
    parser.add_argument("--cases", default="cases/historical-results.json")
    parser.add_argument("--corpus", default="cases/corpus.json")
    args = parser.parse_args()
    import os
    from .artifacts import atomic_text
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if args.mode == "sie" and not os.getenv("SIE_API_KEY"):
        atomic_text(output, json.dumps({"status": "blocked", "diagnostic": "sie_api_key_required"}))
        raise SystemExit(2)
    retriever = None
    if args.mode != "none":
        from .sie import Retrieval
        chunks = [Chunk(**c) for c in json.loads(Path(args.corpus).read_text())]
        retriever = Search(chunks, Retrieval() if args.mode == "sie" else None, mode=args.mode)
    records = json.loads(Path(args.cases).read_text(encoding="utf-8-sig"))
    atomic_text(output, json.dumps(replay(records, retriever), indent=2))
