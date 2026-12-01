from migrationproof.verification import reconcile
from migrationproof.sie import cosine

def test_order_independent():
    assert reconcile([(1,), (2,)], [(2,), (1,)])["passed"]

def test_duplicate_detected():
    assert reconcile([(1,), (1,)], [(1,)])["missing_count"] == 1

def test_silent_difference():
    assert not reconcile([(1, 100)], [(1, 101)])["passed"]

def test_cosine():
    assert cosine([1,0],[1,0]) == 1
