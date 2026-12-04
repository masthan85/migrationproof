import os
from pathlib import Path
import shutil
import subprocess
import sys
import pytest


@pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell runner")
def test_runner_selects_project_venv_and_reports_missing_install_before_docker(tmp_path):
    shell = shutil.which("pwsh") or shutil.which("powershell")
    if not shell:
        pytest.skip("PowerShell is unavailable")
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    original = Path(__file__).parents[1] / "scripts/run-phase2.ps1"
    shutil.copyfile(original, scripts / original.name)
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(tmp_path / ".venv")],
                   check=True, capture_output=True, timeout=30)
    package = tmp_path / "migrationproof"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "phase2.py").write_text("")
    environment = {k: v for k, v in os.environ.items() if k not in {
        "SIE_API_KEY", "PYTHONPATH", "MIGRATIONPROOF_REASONING_PROVIDER"}}
    command = [shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(scripts / original.name)]
    first = subprocess.run(command, capture_output=True, text=True, env=environment, timeout=20)
    output = first.stdout + first.stderr
    assert str(tmp_path / ".venv" / "Scripts" / "python.exe") in output
    assert "Set SIE_API_KEY privately" in output
    (package / "phase2.py").write_text("raise ImportError('simulated missing dependency')\n")
    second = subprocess.run(command, capture_output=True, text=True, env=environment, timeout=20)
    output = second.stdout + second.stderr
    assert second.returncode != 0 and "pip install -e '.[test]'" in output
    assert "Set SIE_API_KEY privately" not in output and "simulated missing dependency" not in output

def test_windows_setup_script_parses():
    shell = shutil.which("pwsh") or shutil.which("powershell")
    if not shell:
        pytest.skip("PowerShell is unavailable")
    root = Path(__file__).parents[1]
    subprocess.run([shell, "-NoProfile", "-Command",
                    "$errors = $null; [void][System.Management.Automation.Language.Parser]::ParseFile("
                    "(Resolve-Path scripts/setup.ps1), [ref]$null, [ref]$errors); if ($errors) {exit 1}"],
                   check=True, cwd=root, timeout=30)
