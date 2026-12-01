import json
from pathlib import Path
from migrationproof.orchestration import EngineeringAgent, AgentBudget, Verification
from migrationproof.repository_tools import RepositoryTools
from migrationproof.reasoning import Decision, ModelFailure, SIEModel
from test_orchestration_phase2 import ScriptedModel, MemoryVerifier


def test_patch_requires_source_inspection_for_all_providers(tmp_path):
    (tmp_path / "code.py").write_text("value = 1\n")
    tools = RepositoryTools(tmp_path, readable=["code.py"], editable=["code.py"])
    model = ScriptedModel([Decision("patch", {"edits": [{"path": "code.py", "old": "1", "new": "2"}]}), Decision("stop")])
    report = EngineeringAgent(model, MemoryVerifier(), repository=tools, action_scope="repository").run({})
    assert report["attempts"] == 0 and not report["source_inspected"]
    assert tools.read("code.py") == "value = 1\n"
    assert "source_inspection_required" in model.calls[1][-1]["content"]


def test_native_patch_capability_unlocks_only_after_editable_read(tmp_path):
    from test_sie_reasoning_phase2 import response
    (tmp_path / "code.py").write_text("value = 1\n")
    tools = RepositoryTools(tmp_path, readable=["code.py"], editable=["code.py"])
    class Client:
        def __init__(self):
            self.calls = []
        def chat_completions(self, model, messages, **kwargs):
            self.calls.append({t["function"]["name"] for t in kwargs["tools"]})
            return response("read", {"path": "code.py"}) if len(self.calls) == 1 else response("stop", {})
    client = Client()
    report = EngineeringAgent(SIEModel(client=client), MemoryVerifier(), repository=tools, action_scope="repository").run({})
    assert "patch" not in client.calls[0] and "patch" in client.calls[1]
    assert report["source_inspected"]


def test_readonly_probe_makes_one_reasoning_call_and_no_patch(tmp_path, monkeypatch):
    import migrationproof.phase2 as cli
    (tmp_path / "code.py").write_text("value = 1\n")
    tools = RepositoryTools(tmp_path, readable=["code.py"], editable=["code.py"])
    model = ScriptedModel([Decision("read", {"path": "code.py"})])
    monkeypatch.setattr(cli, "repository_setup", lambda *args: {"model": model, "repository": tools,
        "verifier": MemoryVerifier(), "retriever": None, "problem": {}})
    manifest = Path(__file__).parents[1] / "cases/repository/sqlglot-8541.json"
    output = tmp_path / "probe.json"
    code = cli.main(["probe-repository", "--case", str(manifest), "--checkout", str(tmp_path),
                     "--image", "sha256:"+"a"*64, "--output", str(output), "--workspace", str(tmp_path/"work")])
    report = json.loads(output.read_text())
    assert code == 0 and report["status"] == "investigation_ready" and report["probe_only"]
    assert len(model.calls) == 1 and report["attempts"] == 0 and tools.diff() == ""
