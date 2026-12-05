# Testing

The automated suite runs offline, with test doubles for every model and SIE call. Runtime varies with the host. Saved evidence is checked by a separate offline command. The Docker replays and the safety demonstration exercise the real evaluator without any model calls.

## Running the tests

From the checkout root run `.\scripts\setup.ps1` on Windows or `sh scripts/setup.sh` on Linux. Both install the constrained dependencies in the project virtual environment and run pytest.

## Competition quality check

| Revision and environment | Full suite | Docker deployment acceptance |
| --- | --- | --- |
| Competition rc.3, `637991a`, [merge CI #131](https://github.com/masthan85/migrationproof/actions/runs/47463859939) | Windows and Ubuntu each recorded 281 passed and 1 skipped | Ubuntu: 29.07 s |
| Fallback rc.2, `13696e3`, tag run #126 | Windows and Ubuntu each recorded 276 passed and 1 skipped | Ubuntu: 28.47 s |
| PR #22, `8e3f692`, run #128 | Windows: 281 passed, 1 skipped in 40.40 s. Ubuntu: 281 passed, 1 skipped in 36.53 s | Ubuntu: 40.26 s |
| Local Windows checkout of the quality changes | 280 passed, 2 skipped in 238.45 s. POSIX permission checks and local symlink privileges account for the skips | Docker Desktop: 277.58 s |

The rc.2 tag and quality branch have separate validation records. All 12 archived agent reports passed the integrity check on the quality branch. Each deployment run checked the three saved repairs, rejected the older #8315 false positive for differing typed results, and refused missing approval and an incorrect digest with the target clean. The replays made zero inference calls. [Tag run #126](https://github.com/masthan85/migrationproof/actions/runs/47370896668) · [PR quality run #128](https://github.com/masthan85/migrationproof/actions/runs/47462449742).

Pytest discovers the project suite under `tests/`. To see the cases selected in your checkout, run `python -m pytest --collect-only -q` with the project interpreter.

## What the suite covers

Each module is named after the code or behaviour it tests. Shared test doubles live in `tests/helpers.py`: a scripted reasoner, an in-memory verifier, fake SIE and Chat Completions clients, a fake retrieval service and a small repository.

| Module | Tests | Covers |
| --- | ---: | --- |
| `test_orchestration_recovery.py` | 47 | Patch-or-stop after a rejected candidate, recoverable tool-argument errors, safe refusal codes and their limits |
| `test_reasoning.py` | 41 | The SIE reasoner (native tool calls, validation, gateway fields, headroom and sampling) and the Chat Completions transport |
| `test_orchestration.py` | 31 | The agent loop, hidden verifier details, the audit hash chain, read-before-patch, investigation limits and initial retrieval |
| `test_case_runner.py` | 21 | Case manifests, the fail-closed Docker verifier, container limits and superseded-assertion accounting |
| `test_engine.py` | 20 | The SQL-level engine: restricted execution, typed comparison and the division regressions |
| `test_repository_tools.py` | 18 | Path capabilities, tamper and link refusal, ordered edits, isolated copies and single-use approval |
| `test_orchestration_time_limits.py` | 16 | Hard limits on model calls, one retry, and timeouts clamped to the remaining budget |
| `test_retrieval.py` | 14 | Indexing, lexical and SIE retrieval, reranking, caches and the SIE SDK contract |
| `test_reasoning_anthropic.py` | 12 | The Anthropic reasoner |
| `test_cli.py` | 15 | The `phase2` command line: budgets, approval flags, re-verification before writing, checkpoints |
| `test_evaluation.py` | 8 | Controlled comparisons, progress reporting and the model-failure circuit breaker |
| `test_provider_contract.py` | 5 | The two-file provider contract and its reasoner selection |
| `test_table_cases.py` | 5 | Historical SQL snapshots over fixture tables |
| `test_evidence.py` | 5 | The offline evidence checker |
| `test_verification.py` | 4 | Typed result reconciliation and cosine similarity |
| `test_powershell_runner.py` | 2 | The PowerShell runner's environment checks (Windows only) |
| `test_safety_demo.py` | 1 | The offline safety controls |
| `test_upstream.py` | 1 | The upstream reproductions against the installed SQLGlot |
| `test_probe_timeout.py` | 6 | Probe retries, remaining deadline and unavailable outcomes |
| `test_deployment.py` | 10 | Offline diagnostics, provider refusals, interruptions, workspace isolation and evidence writes |

The scripted models in these tests are test doubles. They prove the control logic, not live model quality, which is shown by the recorded runs in [results](results.md).

## Continuous integration

`.github/workflows/tests.yml` runs on every push and pull request, on `windows-latest` and `ubuntu-latest` with Python 3.12. It checks that the exact revision was checked out, installs the package with test extras, then runs `pytest` and `python -m migrationproof.evidence`. The Windows and Ubuntu jobs passed in [run #113](https://github.com/masthan85/migrationproof/actions/runs/47232151249) and [run #114](https://github.com/masthan85/migrationproof/actions/runs/47232412003) after the fixture began writing exact bytes. The Ubuntu job also builds the pinned evaluator, runs the deployment acceptance command and uploads its operational summary. No lint or type checker is configured.

## Checking saved evidence

`python -m migrationproof.evidence` checks every agent report under `benchmarks/`. For each one it recomputes the audit hash chain, compares the recorded diff hash with the patch, and compares any sibling `.diff` file. Output labels the original agent verdict as `recorded_status`. When a saved strengthened replay matches the case, revision and patch digest, its verdict appears on the next line. For `004805`, that line reads `REJECTED (unverified_proposal); typed_results_differ`. This command reads saved evidence; use the deployment command for a fresh execution. Pass specific paths to check only those. It exits with code 1 if any report is inconsistent.

## Docker replays

`scripts/verify-saved-repairs.ps1` replays the six saved proposals in fresh pinned checkouts. It expects five verified repairs and the #8315 false positive as unverified, and reports any mismatch. It calls no model. Its reports are new files, so run it in a scratch clone or leave the output uncommitted. See [operations](operations.md#2-replay-the-saved-repairs-docker-no-model-calls).

<a id="latest-verification"></a>

## December 3 handover verification

Run on 3 December 2026 between 23:18 and 23:30 UTC, for this handover, on branch `docs/refresh-project-handover`. Everything is in [`benchmarks/handover-20261203/`](../benchmarks/handover-20261203/).

- **Code tested.** The application code is exactly that of the starting commit `ae8d231…2e30` (the PR #17 merge on `main`); the test modules are those of commit `074ecab`, plus the one-line fixture fix in `7e61da2`, which was retested on its own. [`environment.json`](../benchmarks/handover-20261203/environment.json) records the tree hashes.
- **Environment.** Ubuntu 24.04, Python 3.12.3, Git 2.43.0 and Docker Engine 29.9.3.
- **No live calls.** There were no API keys and no model calls.

| Check | Command | Outcome | Evidence |
| --- | --- | --- | --- |
| Clean install | `python -m pip install -e ".[test]"` in a new virtual environment | Passed | [`install.log`](../benchmarks/handover-20261203/install.log) |
| Test suite | `python -m pytest -q -rs` | Passed: 258 passed, 1 skipped (Windows only) | [`tests.log`](../benchmarks/handover-20261203/tests.log) |
| Lint | Not configured. Ad hoc: `ruff check --select F,E9 src tests evaluator` | Passed | [`lint.log`](../benchmarks/handover-20261203/lint.log) |
| Type check | Not configured. Ad hoc: `mypy --ignore-missing-imports src/migrationproof` (default mode skips unannotated functions) | Passed | [`typecheck.log`](../benchmarks/handover-20261203/typecheck.log) |
| Saved evidence | `python -m migrationproof.evidence` | Passed: 12 reports, all consistent | [`evidence-check.log`](../benchmarks/handover-20261203/evidence-check.log) |
| Prepare pinned checkouts | `phase2 prepare` for each case | Passed; 253 Python files and 138,932 lines at `2e86ded` | [`repository-journeys/`](../benchmarks/handover-20261203/repository-journeys/) |
| Replay six saved proposals | `phase2 verify-proposal` | Passed: five verified (58/58, 58/58, 51/51, 51/51, and #8315 with 2 exceptions), `004805` rejected | [`repository-journeys/`](../benchmarks/handover-20261203/repository-journeys/) |
| Apply without approval | `phase2 apply-reviewed` without `--approve-shared-change` | Refused as expected | `apply-without-approval.json` |
| Apply with a wrong digest | `--reviewed-diff-sha256` of zeros | Refused as expected | `apply-wrong-digest.json` |
| Apply after approval | `--approve-shared-change` with the reviewed digest | Applied after re-verification at 58/58; one file changed | `apply-approved.json`, `approval-checkout-status-after.txt` |
| Repeat the approved apply | Same command again | Refused as expected | `apply-repeated.json` |
| Agent run without credentials | `phase2 run-repository --mode none` with no `SIE_API_KEY` | Refused before any model call | `run-without-key.json` |
| Offline safety controls | `python -m migrationproof.safety_demo` | Passed | [`safety-offline-controls.json`](../benchmarks/handover-20261203/safety-offline-controls.json) |
| SQL-level engine | Single statement, division benchmark, replays without and with lexical retrieval, upstream reproductions, deterministic `run-sql` | Passed; replays repaired 3 of 3 and 1 of 3, matching the recorded results | [`sql-engine/`](../benchmarks/handover-20261203/sql-engine/) |
| SIE replay without a key | `replay --mode sie` | Failed with `KeyError` instead of a clear refusal (defect 8) | [`sql-engine/replay-sie.stdout.txt`](../benchmarks/handover-20261203/sql-engine/replay-sie.stdout.txt) |
| Windows CI failure | `pytest` with Windows text-mode writes simulated, before and after the fixture fix | Reproduced (1 failed), then fixed: 4 passed; whole suite 258 passed, 1 skipped; evidence consistent with CRLF diffs | [`windows-ci-fix.log`](../benchmarks/handover-20261203/windows-ci-fix.log) |
| Documentation links | Link check over the README and `docs/`: files, heading anchors and links into the release tag | Passed: 8 files, 75 links, 0 problems; six external links listed, not fetched | [`links.log`](../benchmarks/handover-20261203/links.log) |
| New-contributor walkthrough | Fresh clone of the branch, then the README quick start and the offline commands in operations, exactly as written | Passed on `b7a22a4`. The first attempt, on `0591287`, found the README's single-statement command broken in a fresh clone; the docs were fixed and defect 12 recorded | [`fresh-clone.log`](../benchmarks/handover-20261203/fresh-clone.log) |

### Blocked or adapted checks

- **Pinned evaluator image: blocked.** This workspace cannot reach Docker Hub, so the pinned `python:3.12-slim` image could not be built. The repository journeys used a stand-in image with the same Python minor version, DuckDB 2.0.1 and user 65534, assembled from local files; the [recipe](../benchmarks/handover-20261203/stand-in-evaluator-build.sh) is saved with the evidence. The owner's Windows replays use the pinned image.
- **Linux defects: worked around.** The first two attempts at the repository journeys failed on Linux, and both are kept. [`linux-git-default-symlinks/`](../benchmarks/handover-20261203/linux-git-default-symlinks/) shows every step stopping with `link_path` (defect 2). [`linux-docker-workspace-permissions/`](../benchmarks/handover-20261203/linux-docker-workspace-permissions/) shows every probe failing because the container could not read its workspace (defect 3). The passing run set Git's `core.symlinks` to `false`, as Git for Windows does, and ran the command line as user 65534.
- **Credentials check rerun.** Its first attempt in the passing run hit a `PermissionError` because the journey script did not pass `--workspace`. It was rerun with the workspace, as `journeys.log` notes.
- **Not run: live agent runs, SIE retrieval and the provider contract.** These need SIE credentials and credits.
- **Not run: the PowerShell scripts.** They need Windows. The owner's runs on 3 December cover them.
- **Not run: macOS.** It has not been tested.
