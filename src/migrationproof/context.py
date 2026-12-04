"""Revision-aware repository evidence and budgeted, cached retrieval."""
from dataclasses import dataclass, asdict
from decimal import Decimal, InvalidOperation
import ast
import json
import math
from pathlib import Path
import re
import time
from .artifacts import atomic_text
from .repository_tools import RepositoryTools, ToolRefusal, digest
from .sie import cosine


@dataclass(frozen=True)
class Evidence:
    id: str
    text: str
    repository: str
    revision: str
    path: str
    start_line: int
    end_line: int
    dependencies: tuple[str, ...] = ()


@dataclass(frozen=True)
class RetrievalBudget:
    max_chunks: int = 512
    chunk_chars: int = 3000
    shortlist: int = 8
    top_k: int = 4
    context_chars: int = 12_000

    def __post_init__(self):
        if not (1 <= self.max_chunks <= 2000 and 256 <= self.chunk_chars <= 8000 and
                1 <= self.top_k <= self.shortlist <= 32 and 256 <= self.context_chars <= 64_000):
            raise ValueError("Invalid retrieval budget")


def index_repository(root, paths, *, repository, revision, budget=RetrievalBudget()):
    if not re.fullmatch(r"https://github.com/[\w.-]+/[\w.-]+", repository):
        raise ToolRefusal("public_repository_required")
    if not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", revision):
        raise ToolRefusal("full_revision_required")
    tools = RepositoryTools(root, readable=paths)
    chunks = []
    for name in sorted(paths):
        if Path(name).suffix.lower() not in {".py", ".sql", ".md", ".rst", ".yaml", ".yml", ".json"}:
            continue
        text = tools.read(name)
        dependencies = set()
        if name.endswith(".py"):
            try:
                for node in ast.walk(ast.parse(text)):
                    if isinstance(node, ast.Import):
                        dependencies.update(alias.name for alias in node.names)
                    elif isinstance(node, ast.ImportFrom):
                        dependencies.add("." * node.level + (node.module or ""))
            except SyntaxError:
                pass
        lines = text.splitlines(True)
        position, start, content, last_line = 1, 1, "", 0
        for line in lines:
            # Split unusually long lines too; no unbounded chunk bypass.
            for offset in range(0, len(line), budget.chunk_chars):
                piece = line[offset:offset+budget.chunk_chars]
                if content and len(content)+len(piece) > budget.chunk_chars:
                    identity = digest(json.dumps([repository, revision, name, start, last_line, content]))
                    chunks.append(Evidence(identity, content, repository, revision, name, start,
                                           last_line, tuple(sorted(dependencies))))
                    start, content = position, ""
                content += piece
                last_line = position
            position += 1
        if content:
            identity = digest(json.dumps([repository, revision, name, start, position-1, content]))
            chunks.append(Evidence(identity, content, repository, revision, name, start,
                                   position-1, tuple(sorted(dependencies))))
        if len(chunks) > budget.max_chunks:
            raise ToolRefusal("index_chunk_budget_exceeded")
    return chunks


class RetrievalCache:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def get(self, key):
        path = self.root / (digest(key)+".json")
        if not path.exists():
            return None
        if path.stat().st_size > 100_000:
            raise ToolRefusal("cache_entry_budget_exceeded")
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return None

    def put(self, key, value):
        raw = json.dumps(value, allow_nan=False)
        if len(raw) > 100_000:
            raise ToolRefusal("cache_entry_budget_exceeded")
        path = self.root / (digest(key)+".json")
        atomic_text(path, raw)


def _usage(raw):
    """Retain only provider-reported numerical usage, never request metadata."""
    if not isinstance(raw, dict):
        return {}
    allowed = {"input_tokens", "output_tokens", "prompt_tokens", "completion_tokens", "total_tokens", "tokens", "credits",
               "credits_charged", "credits_debited", "cost", "cost_usd", "input_token_count"}
    output = {k: v for k, v in raw.items() if k in allowed and type(v) in (int, float)
              and math.isfinite(v) and v >= 0}
    for key in ("credits_charged_decimal", "credits_debited_decimal"):
        if key in raw and isinstance(raw[key], str) and len(raw[key]) <= 40:
            try:
                amount = Decimal(raw[key])
                if amount.is_finite() and amount >= 0:
                    output[key] = str(amount)
            except InvalidOperation:
                pass
    return output


class ContextRetriever:
    MODES = {"lexical", "sie_embeddings", "sie_rerank"}

    def __init__(self, evidence, *, mode, service=None, cache=None,
                 budget=RetrievalBudget(), embed_model="BAAI/bge-m3",
                 rerank_model="Qwen/Qwen3-Reranker-0.6B"):
        if mode not in self.MODES or not 0 < len(evidence) <= budget.max_chunks:
            raise ValueError("Invalid context retriever")
        if mode.startswith("sie") and service is None:
            raise ValueError("SIE service required")
        self.evidence, self.mode, self.service = list(evidence), mode, service
        if len({e.id for e in evidence}) != len(evidence):
            raise ToolRefusal("duplicate_evidence_ids")
        self.cache, self.budget = cache, budget
        self.embed_model, self.rerank_model = embed_model, rerank_model
        if service and service.__class__.__module__ == "migrationproof.sie":
            import os
            self.embed_model = os.getenv("SIE_EMBED_MODEL", embed_model)
            self.rerank_model = os.getenv("SIE_RERANK_MODEL", rerank_model)
        self.events = []
        self.deadline = float("inf")

    def set_deadline(self, deadline):
        self.deadline = deadline
        if self.service and hasattr(self.service, "set_deadline"):
            self.service.set_deadline(deadline)

    def _check_deadline(self):
        if time.monotonic() >= self.deadline:
            raise ToolRefusal("retrieval_time_budget_exceeded")

    def _encode(self, text, identity):
        self._check_deadline()
        key = json.dumps(["embedding", self.embed_model, identity, digest(text)])
        vector = self.cache.get(key) if self.cache else None
        hit = vector is not None
        usage = {}
        start = time.perf_counter()
        if not hit:
            try:
                if hasattr(self.service, "encode_with_usage"):
                    vector, usage = self.service.encode_with_usage(text)
                else:
                    vector = self.service.encode(text)
            except Exception:
                self.events.append({"action": "embed", "cache_hit": False,
                                    "seconds": time.perf_counter()-start, "usage": {}, "outcome": "failed"})
                raise
        self.events.append({"action": "embed", "cache_hit": hit,
                            "seconds": time.perf_counter()-start, "usage": _usage(usage)})
        if hasattr(vector, "tolist"):
            vector = vector.tolist()
        if (not isinstance(vector, list) or not 0 < len(vector) <= 8192 or
                any(type(v) not in (int, float) or not math.isfinite(v) for v in vector)):
            raise ToolRefusal("invalid_embedding")
        if self.cache and not hit:
            self.cache.put(key, vector)
        return vector

    def search(self, query):
        start = time.perf_counter()
        try:
            return self._search(query)
        except Exception:
            self.events.append({"action": "search", "outcome": "failed",
                                "seconds": time.perf_counter()-start,
                                "evidence_ids": [], "mode": self.mode})
            raise

    def _search(self, query):
        self._check_deadline()
        if not isinstance(query, str) or len(query) > 8000:
            raise ToolRefusal("retrieval_query_budget_exceeded")
        start = time.perf_counter()
        if self.mode == "lexical":
            terms = set(re.findall(r"\w+", query.lower()))
            scores = [len(terms & set(re.findall(r"\w+", e.text.lower()))) for e in self.evidence]
        else:
            q = self._encode(query, "query")
            scores = [cosine(q, self._encode(e.text, e.revision+e.id)) for e in self.evidence]
        ranked = sorted(range(len(scores)), key=lambda i: (-scores[i], self.evidence[i].id))[:self.budget.shortlist]
        if self.mode == "sie_rerank":
            self._check_deadline()
            rerank_start = time.perf_counter()
            key = json.dumps(["rerank", self.rerank_model, digest(query),
                              [(self.evidence[i].id, self.evidence[i].revision,
                                digest(self.evidence[i].text)) for i in ranked]])
            result = self.cache.get(key) if self.cache else None
            hit = result is not None
            if not hit:
                rerank = getattr(self.service, "rerank_with_usage", self.service.rerank)
                try:
                    raw = rerank(query, [self.evidence[i].text for i in ranked])
                except Exception:
                    self.events.append({"action": "rerank", "cache_hit": False,
                        "usage": {}, "outcome": "failed", "seconds": time.perf_counter()-rerank_start})
                    raise
                self.events.append({"action": "rerank", "cache_hit": False,
                    "usage": _usage(raw.get("usage", {})) if isinstance(raw, dict) else {},
                    "seconds": time.perf_counter()-rerank_start})
                result = {"scores": raw["scores"], "usage": _usage(raw.get("usage", {}))}
            entries = result["scores"]
            if len(entries) != len(ranked):
                raise ToolRefusal("incomplete_reranking")
            seen, rescored = set(), []
            for entry in entries:
                index, score = int(entry["item_id"]), float(entry["score"])
                if not 0 <= index < len(ranked) or index in seen or not math.isfinite(score):
                    raise ToolRefusal("invalid_reranking")
                seen.add(index)
                rescored.append((ranked[index], score))
            if self.cache and not hit:
                self.cache.put(key, result)
            ranked = [i for i, score in sorted(rescored, key=lambda pair: (-pair[1], pair[0]))]
            if hit:
                self.events.append({"action": "rerank", "cache_hit": True,
                                    "usage": {}, "seconds": time.perf_counter()-rerank_start})
        output, remaining = [], self.budget.context_chars
        for index in ranked[:self.budget.top_k]:
            record = asdict(self.evidence[index])
            record["text"] = record["text"][:remaining]
            remaining -= len(record["text"])
            if not record["text"]:
                break
            output.append(record)
        self.events.append({"action": "search", "seconds": time.perf_counter()-start,
                            "evidence_ids": [e["id"] for e in output], "mode": self.mode})
        return output
