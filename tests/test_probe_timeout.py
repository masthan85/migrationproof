from unittest.mock import Mock

import pytest

from migrationproof import orchestration
from migrationproof.execution import Execution
from migrationproof.orchestration import SQLVerifier


@pytest.mark.parametrize("target", [True, False])
@pytest.mark.parametrize("recovers", [True, False])
def test_timeout_retries_only_the_timed_out_side(monkeypatch, target, recovers):
    ok = Execution(rows=((1,),))
    expired = Execution(error="timeout")
    outcomes = ([ok] if target else []) + [expired, ok if recovers else expired]
    if not target and recovers:
        outcomes.append(ok)
    execute = Mock(side_effect=outcomes)
    monkeypatch.setattr(orchestration, "execute", execute)
    result = SQLVerifier("SELECT 1", "SELECT 1").verify()
    assert result.available == result.accepted == recovers
    assert execute.call_count == len(outcomes)
    assert all(call.args[2] == 15 for call in execute.call_args_list)
    side = "target" if target else "source"
    assert result.details["timeouts"][0]["side"] == side
    if not recovers:
        assert result.diagnostic == side + "_timeout"


def test_deadline_stops_retry(monkeypatch):
    verifier = SQLVerifier("SELECT 1", "SELECT 1")
    verifier.set_deadline(10)
    monkeypatch.setattr(orchestration.time, "monotonic", Mock(side_effect=[9, 10]))
    execute = Mock(return_value=Execution(error="timeout"))
    monkeypatch.setattr(orchestration, "execute", execute)
    result = verifier.verify()
    assert not result.available and result.diagnostic == "verification_time_budget"
    assert execute.call_count == 1 and execute.call_args.args[2] == 1


def test_engine_failure_still_fails_verification(monkeypatch):
    execute = Mock(side_effect=[Execution(rows=((1,),)), Execution(error="execution_error")])
    monkeypatch.setattr(orchestration, "execute", execute)
    result = SQLVerifier("SELECT 1", "SELECT 1").verify()
    assert result.available and not result.accepted
    assert result.diagnostic == "target_execution_error"
