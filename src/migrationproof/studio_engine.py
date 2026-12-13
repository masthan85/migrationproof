"""Trusted Studio adapter. Only registered manifests and server-owned reports enter phase2."""

import json
import os
import re
import runpy
import subprocess
from pathlib import Path
from types import SimpleNamespace

from . import phase2
from .case_runner import RepositoryCase, _environment, prepare
from .measurements import summarize
from .repository_tools import ToolRefusal

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "benchmarks"
WORK = ROOT / "work/studio"
CASES = {
    i: RepositoryCase.load(ROOT / f"cases/repository/sqlglot-{i}.json")
    for i in ("8541", "8946", "8315")
}
DEMO = runpy.run_path(str(ROOT / "scripts/show-sie-case.py"))
MODELS = {
    "SIE_BASE_URL": "https://api.superlinked.com",
    "SIE_EMBED_MODEL": "BAAI/bge-m3",
    "SIE_RERANK_MODEL": "Qwen/Qwen3-Reranker-0.6B",
    "MIGRATIONPROOF_REASONING_PROVIDER": "sie",
    "MIGRATIONPROOF_MODEL": "deepseek-ai/DeepSeek-V4.1-Flash-1017",
    "MIGRATIONPROOF_MODEL_TIMEOUT_SECONDS": "300",
    "MIGRATIONPROOF_SIE_REQUEST_MAX_TOKENS": "32768",
    "MIGRATIONPROOF_SIE_SAMPLING": "provider",
}


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def saved():
    index = read(ROOT / "docs/studio/evidence-index.json")
    for f in sorted(BENCH.glob("20*-sqlglot-*.json")):
        if "reverify" in f.name:
            continue
        d = read(f)
        replay = BENCH / ("20261203-113141-reverify-" + f.name)
        yield dict(
            d,
            evidence=[
                dict(
                    action="evidence", rank=rank, id=identity, **index.get(identity, {})
                )
                for event in d.get("retrieval_events", [])
                for rank, identity in enumerate(event.get("evidence_ids", []), 1)
            ],
            id=f.stem,
            caseId=f.name.split("sqlglot-")[1][:4],
            kind="historical",
            mode="sie_rerank" if "sie_rerank" in f.name else "none",
            replay=read(replay) if replay.exists() else None,
        )
    for f in sorted(WORK.glob("*/result.json")):
        if (
            not f.is_symlink()
            and not f.parent.is_symlink()
            and re.fullmatch("[0-9a-f]{32}", f.parent.name)
        ):
            yield read(f)


def docker(*args):
    try:
        return subprocess.check_output(
            ["docker", *args],
            stderr=subprocess.DEVNULL,
            env=_environment(),
            timeout=5,
            text=True,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def image():
    value = docker(
        "image", "inspect", "migrationproof-eval:phase2", "--format", "{{.Id}}"
    )
    return value if re.fullmatch("sha256:[a-f0-9]{64}", value) else ""


class Stream(list):
    def __init__(self, emit):
        super().__init__()
        self.emit = emit

    def append(self, item):
        super().append(item)
        self.emit(item)


def observe(retriever, emit):
    def event(item):
        emit(item)
        if item.get("evidence_ids"):
            by_id = {e.id: e for e in retriever.evidence}
            for rank, i in enumerate(item["evidence_ids"], 1):
                e = by_id[i]
                emit(
                    {
                        "action": "evidence",
                        "rank": rank,
                        "id": i,
                        "path": e.path,
                        "start_line": e.start_line,
                        "end_line": e.end_line,
                        "text": e.text[:1500],
                    }
                )

    retriever.events = Stream(event)


def execute(req, parent, proposal, emit):
    case = CASES[req.caseId]
    args = SimpleNamespace(
        approve_shared_change=req.approve,
        reviewed_diff_sha256=req.digest,
        evaluator=ROOT / "evaluator",
        proposal=parent / "proposal.json",
        checkout=None,
        image=None,
    )
    budget = phase2.AgentBudget(
        max_steps=30,
        max_attempts=3,
        context_chars=100000,
        max_output_tokens=4096,
        wall_seconds=1800,
    )
    if req.kind == "apply" and not req.approve:
        return phase2.apply_reviewed(case, args, parent, budget)
    if req.kind != "demo":
        emit({"action": "Inspect Docker evaluator"})
        args.image = image()
        if not args.image:
            raise ToolRefusal("docker_or_evaluator_unavailable")
        emit({"action": "Evaluator pinned", "image": args.image})
        args.evaluator = phase2.isolated_copy(args.evaluator, parent, ["probe.py"])
    emit({"action": "Fetch pinned SQLGlot revision", "revision": case.revision})
    args.checkout = prepare(case, parent)
    if req.kind in ("verify", "apply"):
        args.proposal.write_text(json.dumps(proposal), encoding="utf8")
        emit(
            {
                "action": "Reverify exact diff in Docker",
                "digest": proposal["diff_sha256"],
            }
        )
        handler = (
            phase2.verify_proposal if req.kind == "verify" else phase2.apply_reviewed
        )
        result = handler(case, args, parent, budget)
        return dict(
            result,
            checkout=args.checkout.name,
            diff_sha256=proposal["diff_sha256"],
            mode=proposal["mode"],
        )
    os.environ.update(MODELS)
    if req.kind == "demo":
        chunks = phase2.index_repository(
            args.checkout,
            case.readable,
            repository=case.repository,
            revision=case.revision,
        )
        search = next(
            e
            for e in read(BENCH / DEMO["RUN"])["retrieval_events"]
            if e["action"] == "search"
        )
        retriever = DEMO["bounded_retriever"]({e.id: e for e in chunks}, search)
        observe(retriever, emit)
        emit({"action": "Start bounded retrieval", "query": case.symptom})
        ranked = retriever.search(case.symptom)
        return {
            "status": "ranked",
            "ranked": ranked,
            "retrieval_events": list(retriever.events),
            "metrics": summarize({"retrieval_events": retriever.events}),
        }
    setup = phase2.repository_setup(
        case,
        args.checkout,
        parent,
        args.evaluator,
        args.image,
        req.mode,
        parent / "cache",
    )
    if setup["retriever"]:
        observe(setup["retriever"], emit)

    def checkpoint(events):
        emit(events[-1])
        if events[-1].get("tool") == "patch":
            patch = setup["repository"].diff()
            if patch:
                emit({"action": "Proposed diff", "patch": patch})

    emit({"action": "Start engineering agent"})
    result = phase2.EngineeringAgent(
        setup["model"],
        setup["verifier"],
        repository=setup["repository"],
        retriever=setup["retriever"],
        budget=budget,
        action_scope="repository",
        audit_checkpoint=checkpoint,
    ).run(setup["problem"])
    return dict(
        result, repository=case.repository, issue=case.issue, revision=case.revision
    )
