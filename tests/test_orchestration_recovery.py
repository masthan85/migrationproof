"""How the agent recovers from rejected candidates and invalid tool calls."""
import json
from pathlib import Path

import httpx
import pytest
from sie_sdk import SIEClient

from migrationproof import phase2
from migrationproof.orchestration import ActionHistory, AgentBudget, EngineeringAgent, Verification
from migrationproof.reasoning import ChatModel, Decision, InvalidToolArguments, ModelFailure, SIEModel, function_tools
from migrationproof.repository_tools import RepositoryTools, ToolRefusal

from helpers import Client, MemoryVerifier, Opener, ScriptedModel, repository, response


# Patch-or-stop after a rejected candidate, and bounded corrections.


@pytest.mark.parametrize(("name", "raw", "rule", "field"), [
    ("find", "{", "malformed_json", None),
    ("find", '{"query":"first","query":"second"}', "duplicate_argument", None),
    ("find", '{"path":"file"}', "missing_required_argument", "query"),
    ("read", '{"path":"file","start_line":"1"}', "incorrect_argument_type", "start_line"),
    ("find", '{"path":"file","query":"test","private-value":"unexpected"}', "unexpected_argument", None),
    ("secret-tool-name", "{}", "unsupported_tool", None),
    ("find", {}, "incorrect_argument_type", None),
    ("find", '{"path":"file","query":"x","evidence_ids":["ok",1]}', "invalid_evidence_ids", None),
])
def test_native_rejection_explains_rule_without_untrusted_data(name, raw, rule, field):
    payload = response("find", {})
    function = payload["choices"][0]["message"]["tool_calls"][0]["function"]
    function.update(name=name, arguments=raw)
    with pytest.raises(InvalidToolArguments) as error:
        SIEModel(client=Client(payload)).decide([], max_tokens=4096)
    details = error.value.details
    assert details["validation_rule"] == rule
    assert details.get("validation_field") == field
    assert "private-value" not in json.dumps(details) and "secret-tool-name" not in json.dumps(details)


def test_truncation_filter_and_disallowed_tool_have_distinct_diagnostics():
    truncated = response("patch", {})
    truncated["choices"][0]["finish_reason"] = "length"
    filtered = response("patch", {})
    filtered["choices"][0]["finish_reason"] = "content_filter"
    for payload, rule in ((truncated, "truncated_response"), (filtered, "policy_violation")):
        model = SIEModel(client=Client(payload))
        model.set_capabilities({"read", "stop"})
        with pytest.raises(ModelFailure) as error:
            model.decide([], max_tokens=4096)
        assert error.value.details["validation_rule"] == rule

    model = SIEModel(client=Client(response("patch", {})))
    model.set_capabilities({"read", "stop"})
    with pytest.raises(InvalidToolArguments) as error:
        model.decide([], max_tokens=4096)
    assert error.value.reason == "unsupported_tool"


def test_sdk_wire_recovers_one_bad_find_without_executing_it(tmp_path):
    tools = repository(tmp_path)
    requests = []
    replies = [
        response("read", {"path": "code.py"}),
        response("find", {"path": "code.py", "query": "x"*121}),
        response("patch", {"edits": [{"path": "code.py", "old": "value = 1", "new": "value = 2"}]}),
    ]

    def handler(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json=replies[len(requests)-1], request=request)

    class FileVerifier:
        def verify(self, candidate=None):
            passed = tools.read("code.py").strip() == "value = 2"
            return Verification(passed, passed, int(passed), 1, "ok" if passed else "wrong_result")

    with httpx.Client(base_url="https://example.invalid", transport=httpx.MockTransport(handler)) as http:
        client = SIEClient(api_key="test-placeholder", base_url="https://example.invalid", http_client=http)
        result = EngineeringAgent(SIEModel(client=client), FileVerifier(), repository=tools,
                                  action_scope="repository").run({})
    assert result["status"] == "verified_repair" and result["attempts"] == 1
    assert result["invalid_argument_calls"] == 1 and len(requests) == 3
    rejection = next(event for event in result["actions"] if event["action"] == "model_failure")
    assert rejection["details"]["validation_rule"] == "find_query_length_out_of_bounds"
    assert rejection["details"]["validation_field"] == "query"
    repair_observations = json.loads(requests[2]["messages"][-1]["content"])
    assert repair_observations["observations"][-1] == {
        "action": "find", "error": "find_query_length_out_of_bounds",
        "rule": "Use a literal find query of 1 to 120 characters."}
    assert "x"*121 not in json.dumps(requests[2])
    assert all(event.get("tool") != "find" for event in result["actions"])


def test_correction_is_bounded_and_path_refusals_stay_local(tmp_path):
    tools = repository(tmp_path)
    invalid = Client(response("find", {"path": "code.py", "query": 4}))
    report = EngineeringAgent(SIEModel(client=invalid), MemoryVerifier(), repository=tools,
                              action_scope="repository", budget=AgentBudget()).run({})
    assert report["error"] == "repeated_invalid_arguments" and len(invalid.calls) == 3
    assert report["invalid_argument_calls"] == 3
    assert tools.diff() == "" and report["attempts"] == 0

    outside = Client(response("read", {"path": "../private.txt"}))
    report = EngineeringAgent(SIEModel(client=outside), MemoryVerifier(), repository=tools,
                              action_scope="repository").run({})
    ref = next(event for event in report["actions"] if event.get("tool") == "read")
    assert ref["outcome"] == "refused" and ref["diagnostic"] == "hidden_or_traversing_path"
    assert "../private.txt" not in json.dumps(report)


def test_overlapping_reads_keep_line_numbers_and_do_not_resend_source(tmp_path):
    (tmp_path / "code.py").write_text("first\nshared line\nlast\n")
    tools = RepositoryTools(tmp_path, readable=["code.py"], editable=["code.py"])
    model = ScriptedModel([
        Decision("read", {"path": "code.py", "start_line": 1, "end_line": 2}),
        Decision("read", {"path": "code.py", "start_line": 2, "end_line": 3}),
        Decision("stop"),
    ])
    EngineeringAgent(model, MemoryVerifier(), repository=tools, action_scope="repository").run({})
    transcript = model.calls[2][-1]["content"]
    old, new = [item for item in json.loads(transcript)["observations"] if item.get("action") == "read"]
    assert transcript.count("shared line") == 1 and old["id"] != new["id"]
    assert old["segments"] == [{"start_line": 1, "end_line": 1, "text": "first\n"}]
    assert old["overlap_omitted"] and new["start_line"] == 2


def test_repeated_investigation_transitions_to_patch_or_stop(tmp_path):
    tools = repository(tmp_path)
    replies = [
        response("read", {"path": "code.py"}),
        response("find", {"path": "code.py", "query": "value"}),
        response("find", {"path": "code.py", "query": "value"}),
        response("find", {"path": "code.py", "query": "value"}),
        response("patch", {"edits": [{"path": "code.py", "old": "value = 1", "new": "value = 2"}]}),
    ]
    sent = []

    class Client:
        def chat_completions(self, model, messages, **kwargs):
            sent.append((messages, kwargs))
            return replies[len(sent)-1]

    class FileVerifier:
        def verify(self, candidate=None):
            passed = tools.read("code.py").strip() == "value = 2"
            return Verification(passed, passed, int(passed), 1, "ok" if passed else "typed_results_differ")

    result = EngineeringAgent(SIEModel(client=Client()), FileVerifier(), repository=tools,
                              action_scope="repository").run({})
    assert result["status"] == "verified_repair"
    assert result["attempts"] == 1 and result["invalid_argument_calls"] == 1
    allowed = {tool["function"]["name"] for tool in sent[3][1]["tools"]}
    assert allowed == {"patch", "stop"}
    assert {tool["function"]["name"] for tool in sent[4][1]["tools"]} == allowed
    retry_state = json.loads(sent[4][0][-1]["content"])
    assert retry_state["observations"][-1] == {
        "action": "find",
        "error": "unsupported_tool",
        "rule": "Only patch or stop are allowed now; patch using an observed source edit, or stop if the evidence is insufficient.",
    }
    rejection = next(event for event in result["actions"] if event["action"] == "model_failure")
    assert rejection["details"]["reason"] == "unsupported_tool"
    assert rejection["details"]["action"] == "find"
    assert "value" not in json.dumps(rejection["details"])
    assert any(event["action"] == "phase_transition" and event.get("phase") == "patch_or_stop"
               for event in result["actions"])


# Typed tool-argument failures, safe refusal codes and their limits.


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
