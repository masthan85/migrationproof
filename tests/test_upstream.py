import json
import os
from pathlib import Path
import subprocess
import sys

def test_current_upstream_examples_are_fixed():
    process = subprocess.run([sys.executable, "-m", "migrationproof.upstream"],
                             capture_output=True, text=True, timeout=20, check=True)
    records = json.loads(process.stdout)
    assert {r["issue"] for r in records} == {8541, 8315, 8946}
    assert all(not r["reproduced"] for r in records)
    assert all(not r["agent_supported"] for r in records)
