import json

import httpx
import pytest
from sie_sdk import SIEClient

from migrationproof.orchestration import AgentBudget, EngineeringAgent, Verification
from migrationproof.reasoning import Decision, InvalidToolArguments, ModelFailure, SIEModel
from migrationproof.repository_tools import RepositoryTools
from test_investigation_progress import repository
from test_orchestration_phase2 import MemoryVerifier, ScriptedModel
from test_sie_reasoning_phase2 import Client, response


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
