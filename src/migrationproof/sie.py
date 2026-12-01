"""Serverless retrieval adapter; credentials are read from the environment."""
import os
import math

class Retrieval:
    def __init__(self):
        from sie_sdk import SIEClient
        self.client = SIEClient(api_key=os.environ["SIE_API_KEY"],
            base_url=os.getenv("SIE_BASE_URL", "https://api.superlinked.com"), timeout_s=20)
    def encode(self, text):
        return self.client.encode(os.getenv("SIE_EMBED_MODEL", "BAAI/bge-m3"), {"text": text}, provision_timeout_s=20, max_oom_retries=0)["dense"]
    def rerank(self, query, documents):
        items = [{"id": str(i), "text": d} for i, d in enumerate(documents)]
        return self.client.score(os.getenv("SIE_RERANK_MODEL", "Qwen/Qwen3-Reranker-0.6B"),
            {"text": query}, items, provision_timeout_s=20, max_oom_retries=0)

def cosine(a,b):
    if len(a) != len(b):
        raise ValueError("Embedding dimensions differ")
    norm = math.sqrt(sum(x*x for x in a)*sum(y*y for y in b))
    return float(sum(x*y for x,y in zip(a,b))/norm) if norm else 0.0

if __name__ == "__main__":
    service = Retrieval()
    print(len(service.encode("Hello from SIE")), "dimensions")
