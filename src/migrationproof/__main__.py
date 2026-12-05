import argparse
import json
from pathlib import Path
from .agent import run
from .benchmark import benchmark
from .audit import append
from .indexing import Chunk
from .retrieval import Search
from .sie import Retrieval

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sql")
    parser.add_argument("--benchmark", action="store_true")
    parser.add_argument("--output", required=True)
    parser.add_argument("--audit")
    parser.add_argument("--corpus", help="JSON list of explicit public Chunk records; sent to SIE only in sie mode")
    parser.add_argument("--retrieval", choices=["none", "lexical", "sie"], default="none")
    args = parser.parse_args()
    if args.benchmark == bool(args.sql):
        parser.error("Choose either --sql or --benchmark")
    retriever = None
    if args.retrieval != "none":
        if not args.corpus:
            parser.error("--corpus is required for retrieval")
        path = Path(args.corpus)
        if path.stat().st_size > 200_000:
            parser.error("Corpus exceeds budget")
        chunks = [Chunk(**record) for record in json.loads(path.read_text(encoding="utf-8"))]
        if any(not c.source.startswith("https://github.com/") or not c.revision for c in chunks):
            parser.error("Only explicitly sourced public corpus entries are allowed")
        service = Retrieval() if args.retrieval == "sie" else None
        retriever = Search(chunks, service, mode=args.retrieval)
    result = benchmark(retriever) if args.benchmark else run(args.sql, retriever)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(result, indent=2), encoding="utf-8")
    if args.audit and args.sql:
        append(args.audit, result)

if __name__ == "__main__":
    main()
