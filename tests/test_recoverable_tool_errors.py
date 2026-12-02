import json
from pathlib import Path

import pytest

from migrationproof import phase2
from migrationproof.orchestration import ActionHistory, EngineeringAgent, Verification
from migrationproof.reasoning import ChatModel, Decision, InvalidToolArguments, SIEModel, function_tools
from migrationproof.repository_tools import RepositoryTools, ToolRefusal
from test_investigation_progress import repository
from test_orchestration_phase2 import MemoryVerifier, ScriptedModel
from test_reasoning_phase2 import Opener
from test_sie_reasoning_phase2 import Client, response


@pytest.mark.parametrize("provider", ["sie", "chat"])
@pytest.mark.parametrize(("action", "arguments", "reason"), [
    ("read", "{private-value", "malformed_json"),
    ("read", '{"path":"one","path":"two"}', "duplicate_argument"),
    ("private-tool", {}, "unsupported_tool"),
    ("find", {"path": "private-value"}, "missing_required_argument"),
    ("stop", {"private-field": "private-value"}, "unexpected_argument"),
    ("read", {"path": "private-value", "start_line": "1"}, "incorrect_argument_type"),
    ("read", {"path": "private-value", "start_line": 7, "end_line": 207}, "read_window_out_of_bounds"),
    ("find", {"path": "private-value", "query": "x"*121}, "find_query_length_out_of_bounds"),
    ("read", {"path": "private-value", "evidence_ids": "private-value"}, "invalid_evidence_ids"),
    ("read", {"path": "private-value", "evidence_ids": ["x"*129]}, "invalid_evidence_ids"),
    ("patch", {"edits": [{"path": "private-value", "new": "private-value"}]}, "malformed_edits"),
])
def test_adapters_raise_typed_failure_with_safe_shape(provider, action, arguments, reason):
    if provider == "sie":
        payload = response(action, arguments)
        if isinstance(arguments, str):
            payload["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = arguments
        model = SIEModel(client=Client(payload))
    else:
        if isinstance(arguments, str):
            content = '{"action": "read", "arguments":' + arguments + '}'
        else:
            details = {key: value for key, value in arguments.items() if key != "evidence_ids"}
            content = json.dumps({"action": action, "arguments": details,
                                  "evidence_ids": arguments.get("evidence_ids", [])})
        model = ChatModel("https://example.invalid/chat", "test-model",
                          opener=Opener({"choices": [{"message": {"content": content}}]}))
    with pytest.raises(InvalidToolArguments) as exc:
        model.decide([], max_tokens=128)
    error = exc.value
    assert error.reason == reason and error.rule
    assert error.details["stage"] == "tool_arguments"
    report = json.dumps(error.details)
    assert not any(secret in report for secret in ("private-value", "private-field", "private-tool", "x"*121))
    if reason == "read_window_out_of_bounds":
        assert error.shape["fields"] == {"path": {"type": "str", "length": 13},
                                        "start_line": {"type": "int", "line": 7},
                                        "end_line": {"type": "int", "line": 207}}
    if reason == "malformed_edits":
        assert error.shape["fields"]["edits"]["items"][0]["fields"]["new"]["length"] == 13


def test_contract_describes_argument_names_and_caps():
    tools = {item["function"]["name"]: item["function"] for item in
             function_tools({"read", "find", "search", "sql", "patch", "verify", "stop"})}
    for name, key, limit in (("read", "path", 256), ("find", "path", 256), ("find", "query", 120),
                             ("search", "query", 8000), ("sql", "sql", 8192)):
        assert tools[name]["parameters"]["properties"][key]["maxLength"] == limit
    for tool in tools.values():
        assert all(key in tool["description"] for key in tool["parameters"]["properties"])
    assert "200 lines" in tools["read"]["description"]
    assert "path, old, new" in tools["patch"]["description"]
    assert tools["patch"]["parameters"]["properties"]["edits"]["items"]["properties"]["path"]["maxLength"] == 256


def test_rejected_patch_recovers_and_cannot_write_before_verification(tmp_path):
    tools = repository(tmp_path)
    replies = iter([
        response("read", {"path": "code.py"}),
        response("patch", {"edits": [{"path": "code.py", "new": "never-apply"}]}),
        response("patch", {"edits": [{"path": "code.py", "old": "value = 1", "new": "value = 2"}]}),
    ])

    class Client:
        calls = []

        def chat_completions(self, model, messages, **kwargs):
            self.calls.append(messages)
            assert tools.read("code.py") == "value = 1\n"
            return next(replies)

    class Verifier:
        def verify(self, candidate=None):
            passed = tools.read("code.py") == "value = 2\n"
            return Verification(passed, passed, int(passed), 1, "checked")

    client = Client()
    result = EngineeringAgent(SIEModel(client=client), Verifier(), repository=tools,
                              action_scope="repository").run({})
    assert result["status"] == "verified_repair" and result["attempts"] == 1
    assert result["invalid_argument_calls"] == 1 and result["metrics"]["model_calls"] == 3
    rejection = next(event for event in result["actions"] if event["action"] == "model_failure")
    observations = json.loads(client.calls[2][-1]["content"])["observations"]
    assert observations[-1] == {"action": "patch", "error": "malformed_edits",
                                 "rule": rejection["details"]["rule"]}
    assert "never-apply" not in json.dumps(result) + json.dumps(client.calls)
    assert ActionHistory.valid(result["actions"])


def test_third_invalid_call_stops_even_with_valid_calls_between(tmp_path):
    tools = repository(tmp_path)
    invalid = response("find", {"path": "code.py", "query": "x"*121})
    replies = iter([invalid, response("read", {"path": "code.py"}), invalid, invalid,
                    response("stop", {})])

    class Client:
        def chat_completions(self, *args, **kwargs):
            return next(replies)

    result = EngineeringAgent(SIEModel(client=Client()), MemoryVerifier(), repository=tools,
                              action_scope="repository").run({})
    assert result["error"] == "repeated_invalid_arguments"
    assert result["invalid_argument_calls"] == 3 and result["metrics"]["model_calls"] == 4
    assert result["attempts"] == 0 and tools.diff() == ""


def test_dispatcher_reports_safe_refusal_code_and_hides_raw_exception(tmp_path):
    tools = repository(tmp_path)
    original = tools.read

    def read(path):
        if path == "code.py":
            tools.read = original
            raise ToolRefusal("private arbitrary exception text")
        return original(path)

    tools.read = read
    model = ScriptedModel([Decision("read", {"path": "../outside.py"}),
                           Decision("read", {"path": "code.py"}), Decision("stop")])
    result = EngineeringAgent(model, MemoryVerifier(), repository=tools).run({})
    assert "hidden_or_traversing_path" in model.calls[1][-1]["content"]
    assert "tool_refused_or_failed" in model.calls[2][-1]["content"]
    assert "private arbitrary" not in json.dumps(result) + json.dumps(model.calls)


@pytest.mark.parametrize("command", ["run-repository", "evaluate-repository"])
@pytest.mark.parametrize(("options", "expected"), [
    ([], (12, 24_000)),
    (["--max-steps", "30", "--context-chars", "100000"], (30, 100_000)),
    (["--max-steps", "31"], None),
    (["--context-chars", "100001"], None),
])
def test_repository_cli_validates_and_forwards_budgets(tmp_path, monkeypatch, command, options, expected):
    captured = []

    class Agent:
        def __init__(self, *args, budget, **kwargs):
            captured.append(budget)

        def run(self, problem):
            return {"status": "unresolved"}

    def compare(case_ids, factory, *, budget, **kwargs):
        captured.append(budget)
        return {"status": "unresolved"}

    monkeypatch.setattr(phase2, "EngineeringAgent", Agent)
    monkeypatch.setattr(phase2, "compare", compare)
    monkeypatch.setattr(phase2, "repository_setup", lambda *args: dict.fromkeys(
        ("model", "verifier", "repository", "retriever", "problem")))
    case = Path(__file__).parents[1] / "cases/repository/sqlglot-8541.json"
    output = tmp_path / "report.json"
    args = [command, "--case", str(case), "--checkout", str(tmp_path), "--image", "sha256:"+"a"*64,
            "--output", str(output), "--workspace", str(tmp_path / "work")]
    code = phase2.main(args + options)
    if expected is None:
        assert code == 2 and not captured
    else:
        assert code == 0 and len(captured) == 1
        assert (captured[0].max_steps, captured[0].context_chars) == expected
