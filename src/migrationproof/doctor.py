"""Check the local operator environment without contacting a reasoning provider."""
import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile


def command_ok(argv):
    try:
        return subprocess.run(argv, capture_output=True, timeout=10, check=True).stdout.decode().strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return ""


def writable(directory):
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=directory) as stream:
            stream.write(b"test")
            stream.flush()
        return True
    except OSError:
        return False


def inspect(workspace, evidence, image):
    host = "npipe:////./pipe/dockerDesktopLinuxEngine" if os.name == "nt" else "unix:///var/run/docker.sock"
    docker = ["docker", "--host", host]
    packages = {}
    for name in ("migrationproof", "sie-sdk", "duckdb", "sqlglot"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = None
    image_id = command_ok(docker + ["image", "inspect", "--format", "{{.Id}}", image])
    checks = {"python_supported": sys.version_info >= (3, 12), "dependencies_present": all(packages.values()),
              "git_available": bool(command_ok(["git", "--version"])),
              "docker_available": bool(command_ok(docker + ["version", "--format", "{{.Server.Version}}"])),
              "image_available": bool(re.fullmatch(r"sha256:[a-f0-9]{64}", image_id)),
              "workspace_writable": writable(workspace), "evidence_writable": writable(evidence)}
    return {"ready": all(checks.values()), "checks": checks, "packages": packages,
            "sie_credential_present": bool(os.getenv("SIE_API_KEY")),
            "image": image_id if checks["image_available"] else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path("work"))
    parser.add_argument("--evidence", type=Path, default=Path("work/evidence"))
    parser.add_argument("--image", default="migrationproof-eval:phase2")
    args = parser.parse_args()
    report = inspect(args.workspace, args.evidence, args.image)
    print(json.dumps(report, indent=2))
    return 0 if report["ready"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
