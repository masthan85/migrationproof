"""Serverless retrieval adapter; credentials are read from the environment."""
import os
import math
import time

class Retrieval:
    def set_deadline(self, deadline):
        self.deadline = deadline

    def _budget(self):
        remaining = getattr(self, "deadline", float("inf")) - time.monotonic()
        if remaining <= 0:
            raise ValueError("retrieval_time_budget_exceeded")
        return min(20, remaining)

    def __init__(self):
        from sie_sdk import SIEClient
        self.client = SIEClient(api_key=os.environ["SIE_API_KEY"],
            base_url=os.getenv("SIE_BASE_URL", "https://api.superlinked.com"), timeout_s=20)
    def encode(self, text):
        return self.client.encode(os.getenv("SIE_EMBED_MODEL", "BAAI/bge-m3"), {"text": text}, provision_timeout_s=self._budget(), max_oom_retries=0)["dense"]
    def rerank(self, query, documents):
        items = [{"id": str(i), "text": d} for i, d in enumerate(documents)]
        return self.client.score(os.getenv("SIE_RERANK_MODEL", "Qwen/Qwen3-Reranker-0.6B"),
            {"text": query}, items, provision_timeout_s=self._budget(), max_oom_retries=0)

    def encode_with_usage(self, text):
        result = self.client.encode(os.getenv("SIE_EMBED_MODEL", "BAAI/bge-m3"),
            {"text": text}, provision_timeout_s=self._budget(), max_oom_retries=0)
        vector = result["dense"]
        return (vector.tolist() if hasattr(vector, "tolist") else vector,
                self._reported_usage(result))

    def rerank_with_usage(self, query, documents):
        result = self.rerank(query, documents)
        return {"scores": result["scores"], "usage": self._reported_usage(result)}

    @staticmethod
    def _reported_usage(result):
        from .context import _usage
        request = result.get("request") or {}
        values = {**(result.get("usage") or {}), **(request.get("usage") or {})}
        if "credits_debited" in request:
            values["credits_debited"] = request["credits_debited"]
        if "credits_debited_decimal" in request:
            values["credits_debited_decimal"] = request["credits_debited_decimal"]
        return _usage(values)

def cosine(a,b):
    if len(a) != len(b):
        raise ValueError("Embedding dimensions differ")
    norm = math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))
    return float(sum(x*y for x,y in zip(a,b))/norm) if norm else 0.0

if __name__ == "__main__":
    service = Retrieval()
    print(len(service.encode("Hello from SIE")), "dimensions")
