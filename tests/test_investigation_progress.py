import json
from migrationproof.orchestration import EngineeringAgent, AgentBudget
from migrationproof.reasoning import Decision
from migrationproof.repository_tools import RepositoryTools
from test_orchestration_phase2 import ScriptedModel, MemoryVerifier


def repository(tmp_path):
    (tmp_path / "code.py").write_text("value = 1\n")
    return RepositoryTools(tmp_path, readable=["code.py"], editable=["code.py"])


def test_find_returns_request_identity_and_remaining_budget(tmp_path):
    model = ScriptedModel([Decision("find", {"path": "code.py", "query": "missing"}), Decision("stop")])
    EngineeringAgent(model, MemoryVerifier(), repository=repository(tmp_path), action_scope="repository").run({})
    data = json.loads(model.calls[1][-1]["content"])
    result = data["observations"][-1]
    assert result == {"action": "find", "path": "code.py", "query": "missing", "matches": []}
    assert data["step"] == 2 and data["remaining_steps"] == 10


def test_identical_investigation_stops_after_three_calls(tmp_path):
    model = ScriptedModel([Decision("find", {"path": "code.py", "query": "missing"})]*12)
    report = EngineeringAgent(model, MemoryVerifier(), repository=repository(tmp_path), action_scope="repository").run({})
    assert report["error"] == "repeated_investigation_without_progress"
    assert report["attempts"] == 0 and report["patch"] == "" and len(model.calls) == 3
    assert "identical_investigation_repeated" in model.calls[2][-1]["content"]


def test_distinct_actions_exhaust_steps_with_explicit_diagnostic(tmp_path):
    model = ScriptedModel([Decision("find", {"path": "code.py", "query": q}) for q in ("value", "other")])
    report = EngineeringAgent(model, MemoryVerifier(), repository=repository(tmp_path), action_scope="repository",
        budget=AgentBudget(max_steps=2, max_attempts=1)).run({})
    assert report["status"] == "unresolved" and report["error"] == "step_budget_exhausted"
    assert len(model.calls) == 2 and report["attempts"] == 0


def test_completed_inspection_is_not_requested_again_and_patch_can_verify(tmp_path):
    from migrationproof.orchestration import Verification
    tools = repository(tmp_path)
    class Verifier:
        def verify(self, candidate_sql=None):
            passed = tools.read('code.py') == 'value = 2\n'
            return Verification(passed, passed, int(passed), 1, 'ok' if passed else 'wrong_result')
    model = ScriptedModel([Decision('read', {'path': 'code.py'}),
        Decision('patch', {'edits': [{'path': 'code.py', 'old': 'value = 1', 'new': 'value = 2'}]})])
    report = EngineeringAgent(model, Verifier(), repository=tools, action_scope='repository').run({})
    assert 'required_first_step' in json.loads(model.calls[0][1]['content'])
    next_task = json.loads(model.calls[1][1]['content'])
    assert 'required_first_step' not in next_task and 'next_step_guidance' in next_task
    assert report['status'] == 'verified_repair' and report['attempts'] == 1
    assert report['verification']['independent_passed'] and 'error' not in report


def test_repeated_refused_actions_stop_without_writing(tmp_path):
    tools = repository(tmp_path)
    model = ScriptedModel([Decision('read', {'path': '../outside.py'})]*12)
    report = EngineeringAgent(model, MemoryVerifier(), repository=tools, action_scope='repository').run({})
    assert report['error'] == 'repeated_tool_refusal' and len(model.calls) == 3
    assert tools.diff() == '' and report['attempts'] == 0


def test_real_sdk_multiturn_read_find_patch_preserves_protocol_and_verification(tmp_path):
    import httpx
    from sie_sdk import SIEClient
    from migrationproof.reasoning import SIEModel
    from migrationproof.orchestration import Verification
    from test_sie_reasoning_phase2 import response
    tools = repository(tmp_path)
    requests = []
    replies = [response('read', {'path': 'code.py'}),
               response('find', {'path': 'code.py', 'query': 'value'}),
               response('patch', {'edits': [{'path': 'code.py', 'old': 'value = 1', 'new': 'value = 2'}]})]
    def handler(request):
        body = json.loads(request.content)
        requests.append(body)
        assert 'reasoning_effort' not in body and 'thinking' not in body
        assert body['max_completion_tokens'] == 4096
        return httpx.Response(200, json=replies[len(requests)-1], request=request)
    class Verifier:
        def verify(self, candidate_sql=None):
            passed = tools.read('code.py') == 'value = 2\n'
            return Verification(passed, passed, int(passed), 1, 'ok' if passed else 'wrong_result')
    with httpx.Client(base_url='https://example.invalid', transport=httpx.MockTransport(handler)) as http:
        client = SIEClient(api_key='test-placeholder', base_url='https://example.invalid', http_client=http)
        report = EngineeringAgent(SIEModel(client=client, timeout=150), Verifier(), repository=tools,
            action_scope='repository', budget=AgentBudget(max_output_tokens=4096)).run({})
    assert len(requests) == 3 and report['status'] == 'verified_repair'
    first_tools = {t['function']['name'] for t in requests[0]['tools']}
    second_tools = {t['function']['name'] for t in requests[1]['tools']}
    assert 'patch' not in first_tools and 'patch' in second_tools
    observations = json.loads(requests[2]['messages'][-1]['content'])['observations']
    assert observations[-1]['path'] == 'code.py' and observations[-1]['query'] == 'value'
    assert report['verification']['independent_passed'] and report['attempts'] == 1


def test_native_instruction_respects_completed_inspection(tmp_path):
    # The adapter's appended system instruction must not reintroduce the
    # investigation-only instruction removed by the orchestrator's phase switch.
    from migrationproof.reasoning import SIEModel
    from test_sie_reasoning_phase2 import Client, response
    client = Client(response('stop', {}))
    SIEModel(client=client).decide([{'role': 'system', 'content': 'policy'},
        {'role': 'user', 'content': 'Source inspection completed. Propose a patch when ready.'}], max_tokens=4096)
    system = client.calls[0][1][0]['content']
    assert 'current task phase' in system and 'Once source inspection is complete' in system
    assert 'retrieve context before planning' not in system
