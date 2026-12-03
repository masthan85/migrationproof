"""Shared test doubles: scripted reasoners, fake SDK clients and small repositories."""
import io
import json

from migrationproof.orchestration import Verification
from migrationproof.reasoning import ModelReply, SIEModel
from migrationproof.repository_tools import RepositoryTools


# A reasoner that replays fixed decisions and records the messages it was sent.
class ScriptedModel:
    identity = "scripted-test-double"

    def __init__(self, decisions):
        self.decisions, self.calls = iter(decisions), []

    def decide(self, messages, *, max_tokens):
        self.calls.append(messages)
        return ModelReply(next(self.decisions), self.identity)


# A verifier that accepts only the SQL candidate SELECT 2.
class MemoryVerifier:
    def verify(self, candidate_sql=None):
        passed = candidate_sql == "SELECT 2"
        return Verification(passed, passed, int(passed), 1, "ok" if passed else "wrong_result")


# A fake SIE SDK chat response carrying one native tool call.
def response(action="sql", args=None, **changes):
    output = {"model": SIEModel.DEFAULT_MODEL,
              "choices": [{"finish_reason": "tool_calls", "message": {"role": "assistant", "content": None,
                  "tool_calls": [{"id": "call-test", "type": "function", "function": {
                      "name": action, "arguments": json.dumps(args if args is not None else {"sql": "SELECT 2"})}}]}}],
              "usage": {"prompt_tokens": 11, "completion_tokens": 5},
              "request": {"usage": {"credits_charged_decimal": "0.25"}}}
    output.update(changes)
    return output


# A fake SIE SDK client that returns queued responses and records requests.
class Client:
    def __init__(self, result=None):
        self.result, self.calls = result or response(), []

    def chat_completions(self, model, messages, **kwargs):
        self.calls.append((model, messages, kwargs))
        return self.result


# A fake urllib opener for the Chat Completions transport.
class Opener:
    def __init__(self, response=None, fail=False):
        self.response, self.fail, self.request = response, fail, None

    def open(self, request, timeout):
        self.request = request
        if self.fail:
            raise RuntimeError("sensitive provider diagnostic")
        return io.BytesIO(json.dumps(self.response).encode())


# A small isolated repository with one editable source file.
def repository(tmp_path):
    (tmp_path / "code.py").write_text("value = 1\n")
    return RepositoryTools(tmp_path, readable=["code.py"], editable=["code.py"])


# A fake SIE service: embeddings that recognise "division" and matching rerank scores.
class Service:
    def __init__(self):
        self.encodes, self.reranks = 0, 0

    def encode(self, text):
        self.encodes += 1
        return [1., 0.] if "division" in text else [0., 1.]

    def rerank(self, query, documents):
        self.reranks += 1
        return {"scores": [{"item_id": str(i), "score": float("division" in d)}
                           for i, d in enumerate(documents)], "usage": {"input_tokens": 10}}
