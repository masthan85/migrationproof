"""Bounded semantic retrieval with explicit lexical control condition."""
import math
import re
from .sie import cosine

class Search:
    def __init__(self, chunks, service=None, *, mode="lexical"):
        if mode not in {"lexical", "sie"} or not 0 < len(chunks) <= 100:
            raise ValueError("Invalid retrieval configuration")
        if mode == "sie" and service is None:
            raise ValueError("SIE service required")
        self.chunks, self.service, self.mode = chunks, service, mode
        self.vectors = [service.encode(c.text) for c in chunks] if mode == "sie" else []

    def search(self, query):
        if len(query) > 2000:
            raise ValueError("Query budget exceeded")
        if self.mode == "lexical":
            terms = set(re.findall(r"\w+", query.lower()))
            scores = [len(terms & set(re.findall(r"\w+", c.text.lower()))) for c in self.chunks]
        else:
            vector = self.service.encode(query)
            scores = [cosine(vector, v) for v in self.vectors]
        indices = sorted(range(len(scores)), key=lambda i: (-scores[i], i))[:5]
        if self.mode == "sie":
            result = self.service.rerank(query, [self.chunks[i].text for i in indices])
            entries = result["scores"]
            ranked = []
            for entry in entries:
                local = int(entry["item_id"])
                score = float(entry["score"])
                if local < 0 or local >= len(indices) or not math.isfinite(score):
                    raise ValueError("Invalid reranking response")
                ranked.append((indices[local], score))
            if len({i for i, _ in ranked}) != len(indices):
                raise ValueError("Incomplete reranking response")
            indices = [i for i, _ in sorted(ranked, key=lambda pair: -pair[1])]
        return [{"id": self.chunks[i].id, "source": self.chunks[i].source,
                 "revision": self.chunks[i].revision, "mode": self.mode, "rule": self.chunks[i].rule}
                for i in indices[:3]]

