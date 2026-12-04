"""Pinned upstream preparation and fail-closed Docker verification tools.

Git and Docker argv are constructed by trusted code, never by the reasoning model.
"""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time
from .orchestration import Verification, SQLVerifier
from .execution import Table
from .repository_tools import ToolRefusal, RepositoryTools


@dataclass(frozen=True)
class RepositoryCase:
    id: str
    repository: str
    revision: str
    licence: str
    issue: str
    readable: tuple[str, ...]
    editable: tuple[str, ...]
    regression_modules: tuple[str, ...]
    symptom: str
    qualified: bool = False
    # Assertions that encoded the defect and that the upstream fix itself rewrote. A correct
    # repair must break them, so only these exact subtest failures are tolerated.
    superseded_assertions: tuple[str, ...] = ()
    superseded_by: str = ""

    @classmethod
    def load(cls, path):
        value = json.loads(Path(path).read_text(encoding="utf-8"))
        for name in ("readable", "editable", "regression_modules", "superseded_assertions"):
            value[name] = tuple(value.get(name, ()))
        case = cls(**value)
        if not re.fullmatch(r"https://github.com/[\w.-]+/[\w.-]+", case.repository):
            raise ToolRefusal("public_upstream_required")
        if not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", case.revision):
            raise ToolRefusal("pinned_revision_required")
        if not re.fullmatch(r"sqlglot-(8541|8315|8946)", case.id):
            raise ToolRefusal("unregistered_case")
        if not set(case.editable) <= set(case.readable) or any(
                not p.startswith("sqlglot/") or not p.endswith(".py") for p in case.editable):
            raise ToolRefusal("invalid_edit_capability")
        if any(not re.fullmatch(r"tests\.[A-Za-z_][A-Za-z_0-9.]*", m) for m in case.regression_modules):
            raise ToolRefusal("invalid_regression_target")
        if case.qualified:
            raise ToolRefusal("qualification_requires_external_criteria_review")
        for assertion in case.superseded_assertions:
            match = re.fullmatch(r"(tests\.[A-Za-z_][A-Za-z_0-9.]*) \[(.{1,200})\]", assertion)
            if not match or not any(match.group(1).startswith(m + ".") for m in case.regression_modules):
                raise ToolRefusal("invalid_superseded_assertion")
        if case.superseded_assertions and not re.fullmatch(
                r"https://github.com/[\w.-]+/[\w.-]+/pull/\d+", case.superseded_by):
            raise ToolRefusal("superseded_assertions_require_upstream_fix_reference")
        return case


_FAILURE_HEADER = re.compile(r"^(FAIL|ERROR): ([A-Za-z_]\w*) \(([A-Za-z_][\w.]*)\)(?: \[(.*)\])?$")


def failed_tests(text, allowed=()):
    """Each failing test or subtest with its first error line, as a developer running the suite sees them.

    Upstream assertions that the upstream fix itself rewrote are marked allowed; errors never are.
    The error line comes from code under test, so it is collapsed to one line and capped."""
    entries, current = [], None
    for line in (text or "").splitlines():
        header = _FAILURE_HEADER.match(line)
        if header:
            kind, method, test_id, label = header.groups()
            current = {"test": f"{method} [{label}]" if label else method,
                       "allowed": kind == "FAIL" and label is not None and f"{test_id} [{label}]" in allowed}
            entries.append(current)
        elif current is not None and "assertion" not in current and re.match(r"\w+(?:Error|Exception)\b", line):
            current["assertion"] = " ".join(line.split())[:240]
    return entries[:10]


def superseded_failures(text, allowed):
    """The failing subtests, if every failure is an allowed superseded assertion; otherwise None."""
    if not allowed or not text:
        return None
    entries = re.findall(r"^(FAIL|ERROR): [A-Za-z_]\w* \(([A-Za-z_][\w.]*)\)(?: \[(.*)\])?$", text, re.MULTILINE)
    summary = re.search(r"^FAILED \(([^)]*)\)$", text, re.MULTILINE)
    if not entries or not summary:
        return None
    counts = dict(part.strip().split("=", 1) for part in summary.group(1).split(",") if "=" in part)
    if set(counts) - {"failures", "skipped"} or counts.get("failures") != str(len(entries)):
        return None
    failed = set()
    for kind, test_id, description in entries:
        assertion = f"{test_id} [{description}]"
        if kind != "FAIL" or not description or assertion not in allowed:
            return None
        failed.add(assertion)
    return sorted(failed)


def _environment():
    # No API keys, proxy credentials, Git credentials, or provider settings.
    allowed = ("PATH", "SystemRoot", "WINDIR", "TEMP", "TMP", "USERPROFILE")
    return {key: os.environ[key] for key in allowed if key in os.environ}


def prepare(case, parent):
    """Fetch only a defective commit, not branches, tags, solutions or future history."""
    parent = Path(parent).resolve(strict=True)
    destination = Path(tempfile.mkdtemp(prefix=case.id+"-", dir=parent))
    commands = [
        ["git", "init", "--object-format="+("sha1" if len(case.revision) == 40 else "sha256"), str(destination)],
        ["git", "-C", str(destination), "remote", "add", "origin", case.repository+".git"],
        ["git", "-C", str(destination), "-c", "credential.helper=", "fetch", "--depth=1", "--no-tags", "origin", case.revision],
        ["git", "-C", str(destination), "checkout", "--detach", "FETCH_HEAD"],
    ]
    for argv in commands:
        try:
            subprocess.run(argv, env={**_environment(), "GIT_TERMINAL_PROMPT": "0"},
                           capture_output=True, timeout=60, check=True, shell=False)
        except (OSError, subprocess.SubprocessError):
            raise ToolRefusal("upstream_preparation_failed_network_or_git") from None
    validate_checkout(case, destination)
    return destination


def validate_checkout(case, root):
    root = Path(root).resolve(strict=True)
    try:
        head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True, timeout=5).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--untracked-files=all"],
                               capture_output=True, text=True, check=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        raise ToolRefusal("invalid_checkout") from None
    if head != case.revision or dirty:
        raise ToolRefusal("checkout_must_be_clean_and_pinned")
    RepositoryTools(root, readable=case.readable, editable=case.editable)
    return root


class DockerVerifier:
    """Untrusted repository code runs only in an offline, resource-limited container."""

    def __init__(self, root, evaluator_root, case, image, *, timeout=60):
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", image) or not 1 <= timeout <= 120:
            raise ToolRefusal("pinned_local_evaluator_image_required")
        self.root, self.evaluator_root = Path(root).resolve(), Path(evaluator_root).resolve()
        self.case, self.image, self.timeout = case, image, timeout
        if self.evaluator_root.is_relative_to(self.root):
            raise ToolRefusal("evaluator_must_be_outside_agent_workspace")
        self.events = []
        self.deadline = float("inf")
        self.host = "npipe:////./pipe/dockerDesktopLinuxEngine" if os.name == "nt" else "unix:///var/run/docker.sock"

    def set_deadline(self, deadline):
        self.deadline = deadline

    def _run(self, command):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            return None, "verification_time_budget"
        name = "migrationproof-" + os.urandom(8).hex()
        argv = ["docker", "--host", self.host, "run", "--name", name, "--rm", "--pull", "never",
                "--network", "none", "--read-only", "--log-driver", "none", "--cap-drop", "ALL",
                "--security-opt", "no-new-privileges", "--user", "65534:65534",
                "--memory", "512m", "--cpus", "1", "--pids-limit", "128",
                "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m", "--workdir", "/repo",
                "--mount", f"type=bind,src={self.root},dst=/repo,readonly",
                "--mount", f"type=bind,src={self.evaluator_root},dst=/evaluator,readonly",
                "--env", "PYTHONPATH=/repo", "--env", "PYTHONDONTWRITEBYTECODE=1",
                self.image, *command]
        start = time.perf_counter()
        try:
            process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       shell=False, env=_environment())
            captured, overflow = bytearray(), threading.Event()
            def drain():
                while True:
                    block = process.stdout.read(4096)
                    if not block:
                        return
                    if len(captured)+len(block) > 256_000:
                        overflow.set()
                        process.kill()
                        return
                    captured.extend(block)
            reader = threading.Thread(target=drain, daemon=True)
            reader.start()
            try:
                try:
                    code = process.wait(timeout=min(self.timeout, remaining))
                except KeyboardInterrupt:
                    process.kill()
                    process.wait(timeout=5)
                    raise
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
                    return None, "verification_timeout"
                reader.join(timeout=5)
                if reader.is_alive() or overflow.is_set():
                    return None, "verification_output_budget_exceeded"
                return code, captured.decode("utf-8", errors="replace")
            finally:
                process.stdout.close()
        except OSError:
            return None, "docker_unavailable"
        finally:
            try:
                subprocess.run(["docker", "--host", self.host, "rm", "-f", name],
                               capture_output=True, env=_environment(), timeout=5, shell=False)
            except (OSError, subprocess.SubprocessError):
                pass
            self.events.append({"action": "container_verification", "seconds": time.perf_counter()-start,
                                "image": self.image, "network": "none"})

    def verify(self, candidate_sql=None):
        if candidate_sql is not None:
            raise ToolRefusal("repository_verifier_rejects_sql_bypass")
        code, text = self._run(["python", "/evaluator/probe.py", self.case.id])
        if code is None or code == 125:
            return Verification(False, False, 0, 1, "container_verifier_unavailable", available=False)
        try:
            probe = json.loads(text.strip().splitlines()[-1])
            translations = probe["translations"]
            contracts = {
                "sqlglot-8541": ([f"SELECT {fn}({','.join(('a','b','c','d','e')[:arity])}) FROM t"
                                  for arity in range(2, 6) for fn in ("MAX", "MIN")], "sqlite", "duckdb"),
                # Private target-side probes cover each NULL pattern for up to five arguments.
                "sqlglot-8315": ([f"SELECT {fn}({','.join(('a','b','c','d','e')[:arity])}) FROM t"
                                  for arity in range(2, 6) for fn in ("GREATEST", "LEAST")], "duckdb", "sqlite"),
                "sqlglot-8946": (["SELECT a/b FROM t", "SELECT b/a FROM t",
                                  "SELECT (a+b)/b FROM t"], "sqlite", "duckdb"),
            }
            queries, source_engine, target_engine = contracts[self.case.id]
            if (code != 0 or not isinstance(translations, list) or len(translations) != len(queries)
                    or any(not isinstance(sql, str) or len(sql) > 8192 for sql in translations)):
                raise ValueError()
            if self.case.id in {"sqlglot-8315", "sqlglot-8541", "sqlglot-8946"}:
                columns = tuple((name, "INTEGER") for name in ("a", "b", "c", "d", "e"))
                values = (-11, -2, 0, 3, 12)
                rows = [tuple(None if mask & (1 << column) else values[(mask + 2*column) % len(values)]
                              for column in range(5)) for mask in range(1 << 5)]
                # Keep ties, repeated rows, zeros, and mixed signs in addition to the exhaustive NULL mask.
                rows.extend(((2, 2, 2, 2, 2), (-3, 0, 5, 10, None),
                             (3, None, 3, None, 3), (2, 2, 2, 2, 2)))
                rows = tuple(rows)
            else:
                columns = (("a","INTEGER"),("b","INTEGER"),("c","INTEGER"))
                rows = ((1,5,None), (7,2,4), (3,None,9), (None,1,2), (None,None,None), (-5,-2,-9), (7,0,7))
            fixtures = ((Table("t", columns, rows),),)
            independent = True
            diagnostic = "issue_derived_probes_passed"
            details = {"queries": [], "regression_modules": list(self.case.regression_modules)}
            for query, translation in zip(queries, translations):
                verifier = SQLVerifier(query, translation, source_engine=source_engine,
                                       target_engine=target_engine, fixtures=fixtures)
                verifier.set_deadline(self.deadline)
                result = verifier.verify()
                details["queries"].append(result.details)
                if not result.available:
                    return Verification(False, False, None, 0, result.diagnostic, available=False,
                                        details=details, regression_suite_status="unavailable")
                if not result.accepted:
                    independent, diagnostic = False, result.diagnostic
        except (ValueError, KeyError, IndexError, TypeError):
            return Verification(False, False, 0, 1, "invalid_independent_probe_output")
        regression_code, regression_text = self._run(["python", "-m", "unittest", *self.case.regression_modules])
        count = re.search(r"Ran (\d+) tests?", regression_text or "")
        total = int(count.group(1)) if count else 1
        details["failed_test_ids"] = re.findall(r"^(?:FAIL|ERROR): ([A-Za-z_][A-Za-z_0-9.]*)", regression_text or "", re.MULTILINE)[:30]
        if regression_code not in (None, 0):
            details["failed_tests"] = failed_tests(regression_text, set(self.case.superseded_assertions))
        superseded = (superseded_failures(regression_text, set(self.case.superseded_assertions))
                      if regression_code not in (None, 0) and count else None)
        failed_assertions = {
            f"{test_id} [{description}]"
            for kind, test_id, description in re.findall(
                r"^(FAIL|ERROR): [A-Za-z_]\w* \(([A-Za-z_][\w.]*)\)(?: \[(.*)\])?$",
                regression_text or "", re.MULTILINE)
            if kind == "FAIL" and description is not None
        }
        allowed_failures = tuple(sorted(failed_assertions & set(self.case.superseded_assertions)))
        failure_summary = re.search(r"FAILED \(([^)]*)\)", regression_text or "")
        failure_counts = dict(re.findall(r"(failures|errors)=(\d+)", failure_summary.group(1))) if failure_summary else {}
        reported_failures = sum(int(value) for value in failure_counts.values())
        if regression_code == 0 and count:
            regression_passed, suite_status, policy_satisfied, regression_failures = (
                total, "passed", True, 0)
            exceptions = ()
        elif superseded is not None:
            # A rewritten upstream expectation still failed in the actual suite. Keep
            # that fact visible instead of converting the failure into a passing count.
            regression_passed, suite_status, policy_satisfied, regression_failures = (
                None, "passed_with_justified_exceptions", True, 0)
            exceptions = tuple(superseded)
        else:
            regression_passed = None
            suite_status = "failed" if regression_code is not None else "unavailable"
            policy_satisfied = False
            regression_failures = max(0, reported_failures-len(allowed_failures))
            exceptions = allowed_failures
        details["regression_summary"] = {
            "suite_status": suite_status,
            "tests_run": int(count.group(1)) if count else None,
            "suite_exit_code": regression_code,
            "reported_failed_assertions": reported_failures if failure_summary else None,
            "justified_exceptions": list(exceptions),
            "unjustified_failure_count": regression_failures,
            "superseded_by": self.case.superseded_by if exceptions else None,
        }
        if exceptions:
            details["superseded_assertions_failed"] = list(exceptions)
            details["superseded_by"] = self.case.superseded_by
        return Verification(
            independent and policy_satisfied, independent, regression_passed, total,
            diagnostic if policy_satisfied else "upstream_regressions_failed",
            available=regression_code is not None,
            details=details,
            regression_suite_status=suite_status,
            regression_failures=regression_failures,
            regression_exceptions=exceptions,
            regression_policy_satisfied=policy_satisfied,
        )
