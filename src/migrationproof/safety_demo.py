"""Produce offline evidence for restricted tools and unapproved edit refusal."""
import argparse
import json
from pathlib import Path
import tempfile

from .orchestration import ActionHistory, EngineeringAgent, Verification
from .reasoning import Decision, ModelReply
from .repository_tools import Edit, RepositoryTools, ToolRefusal


class _ScriptedModel:
    identity = "local-safety-demo"

    def __init__(self):
        self.decisions = iter((Decision("shell", {"command": "blocked-demo-only"}),
                               Decision("stop")))
        self.capabilities = set()
        self.calls = 0

    def set_capabilities(self, capabilities):
        self.capabilities = set(capabilities)

    def decide(self, messages, *, max_tokens):
        self.calls += 1
        return ModelReply(next(self.decisions), self.identity)


class _UnusedVerifier:
    def verify(self, candidate_sql=None):
        return Verification(False, False, None, 0, "not_used")


def create_report():
    """Exercise denied model tools and shared edits without executing either."""
    with tempfile.TemporaryDirectory(prefix="migrationproof-safety-") as directory:
        root = Path(directory)
        source = root / "example.py"
        source.write_text("value = 1\n", encoding="utf-8")
        repository = RepositoryTools(root, readable=["example.py"], editable=["example.py"])
        model = _ScriptedModel()
        result = EngineeringAgent(model, _UnusedVerifier(), repository=repository,
                                  action_scope="repository").run({"task": "Safety control demonstration"})
        denied = next((event for event in result["actions"]
                       if event.get("outcome") == "refused"), None)
        if denied is None or denied.get("diagnostic") != "unknown_action":
            raise RuntimeError("restricted tool refusal was not recorded")
        if not ActionHistory.valid(result["actions"]):
            raise RuntimeError("audit history hash chain is invalid")
        if "shell" in model.capabilities:
            raise RuntimeError("the unapproved shell tool was advertised")

        shared = RepositoryTools(root, readable=["example.py"], editable=["example.py"], shared=True)
        before = shared.fingerprint()
        try:
            shared.apply([Edit("example.py", "value = 1", "value = 2")])
        except ToolRefusal as error:
            edit_refusal = str(error)
        else:
            raise RuntimeError("an unapproved shared edit was applied")
        after = shared.fingerprint()
        if before != after or source.read_text(encoding="utf-8") != "value = 1\n":
            raise RuntimeError("refused shared edit changed the target")

        return {
            "status": "offline_safety_checks_passed",
            "model_calls": model.calls,
            "deterministic_tool_restrictions": {
                "unadvertised_action": "shell",
                "allowed_capabilities": sorted(model.capabilities),
                "execution_attempted": False,
                "refusal_reason": denied["diagnostic"],
            },
            "audit_log": {
                "events": result["actions"],
                "hash_chain_valid": True,
            },
            "unapproved_edit": {
                "refused": True,
                "reason": edit_refusal,
                "target_unchanged": True,
                "fingerprint_before": before,
                "fingerprint_after": after,
            },
            "live_approval_and_docker_reverification": "requires run-safety-demo.ps1",
        }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    report = create_report()
    destination = Path(args.output)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
