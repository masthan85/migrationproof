import json

from migrationproof.safety_demo import create_report
from migrationproof.orchestration import ActionHistory


def test_safety_demo_denies_shell_and_unapproved_shared_edit():
    report = create_report()

    assert report["status"] == "offline_safety_checks_passed"
    assert report["deterministic_tool_restrictions"]["execution_attempted"] is False
    assert "shell" not in report["deterministic_tool_restrictions"]["allowed_capabilities"]
    assert report["deterministic_tool_restrictions"]["refusal_reason"] == "unknown_action"
    assert report["audit_log"]["hash_chain_valid"] is True
    assert ActionHistory.valid(report["audit_log"]["events"])
    assert report["unapproved_edit"]["refused"] is True
    assert report["unapproved_edit"]["reason"] == "explicit_human_approval_required"
    assert report["unapproved_edit"]["target_unchanged"] is True
    assert report["unapproved_edit"]["fingerprint_before"] == report["unapproved_edit"]["fingerprint_after"]
    assert "blocked-demo-only" not in json.dumps(report)
