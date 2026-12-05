# Known limitations and follow-up work

This page separates the limits of the approach from defects that should be fixed. Neither is hidden in the results; each defect lists the evidence that shows it.

## Limits of the approach

- **Verification is finite.** A repair is accepted when it passes the case's probes over a 36-row fixture and the upstream regression modules. That is strong evidence for the reported defect, not a proof of equivalence for every query and data set.
- **Three registered cases.** The probe queries and the host-side contracts are written per case in `evaluator/probe.py` and `case_runner.py`. A new case needs its own manifest and probes.
- **Measurements are single runs.** Each retrieval comparison is one run per condition (n=1). The recorded differences are observations, not evidence of a general SIE effect.
- **Public issues and model knowledge.** All three defects are public and fixed upstream. The agent never sees the fix, but a pretrained model may have seen it; this cannot be excluded.
- **Regression output comes from the code under test.** The upstream tests run in the same container as the patched source, so a deliberately hostile patch could interfere with their output. Host-side probes and human review of the exact diff limit this risk; it has not been tested.
- **The audit chain is local.** Hash chaining makes later edits to a saved report detectable. It does not prove when a report was written, and it is not anchored to an external service.
- **Platform coverage.** Windows and Linux have a portable deployment entry point. macOS and rootless Docker remain unverified.
- **Provider dependence.** Agent runs depend on Superlinked SIE availability and credits. Only DeepSeek V4.1 Flash has completed the recorded cases. GLM-5.3-Flash and the Qwen3.8-27B profiles did not.

## Defects for follow-up

Ranked by impact on someone running or judging the project. "Observed" means reproduced with saved evidence. "Suspected" means found by reading the code and not yet shown by a run.

| Rank | Severity | Defect | Evidence | Proposed fix | Effort |
| --- | --- | --- | --- | --- | --- |
| 1 | Fixed on main | **CI failed on the Windows job.** Runs #108 through #111, including the PR #17 merge on `main`, failed in the `pytest` step on `windows-latest`. The cause was a test fixture, not the checker: `test_evidence.py` wrote a diff that already had `\r\n` line endings in text mode, which Windows translates to `\r\r\n`. Observed, then reproduced by simulating Windows text-mode writes. | Runs #108 to #111; [`windows-ci-fix.log`](../benchmarks/handover-20261203/windows-ci-fix.log) | Fixed in `7e61da2`: the fixture writes exact bytes. The Windows and Ubuntu jobs passed in [run #113](https://github.com/masthan85/migrationproof/actions/runs/47232151249) and [run #114](https://github.com/masthan85/migrationproof/actions/runs/47232412003) after the fixture began writing exact bytes. | Done |
| 2 | Fixed for Linux replay | The baseline selected tracked links for the evaluator copy. | [Original failure](../benchmarks/handover-20261203/linux-git-default-symlinks/) | Select regular Git index entries; direct link access remains refused. See [deployment validation](deployment-evidence.md). | Done |
| 3 | Fixed for Linux replay | The evaluator UID could not traverse the old isolated root. | [Original failure](../benchmarks/handover-20261203/linux-docker-workspace-permissions/) | Mount a readable staged tree inside a private host directory. | Done |
| 4 | Fixed on this branch | A slow host previously produced a false repair failure when worker startup consumed a five-second probe timeout. | Owner’s 3 December 22:09 replay; report was not kept | Each source or target probe now has up to 15 seconds per attempt and one retry after a timeout, bounded by the remaining verification deadline. A repeated timeout makes verification unavailable. | Done |
| 5 | Addressed | An unrelated baseline failure could count as reproduction. | `phase2.py`, `orchestration.py` | Registered repository cases now require case-specific probe evidence and a satisfied upstream regression policy. | Done |
| 6 | Residual crash limitation | Single repository runs checkpoint audit events and record handled interrupts. A power loss may leave a running marker, a temporary file or a partially modified disposable checkout. | [Recovery procedure](deployment.md#interruption-and-restart) | Preserve evidence, discard the checkout, restart and review again. | Operational control |
| 7 | Addressed | Legacy defaults selected different reasoners. | Case runner, application and provider contract | The default is the recorded DeepSeek model through SIE. Other providers require explicit selection. | Done |
| 8 | Fixed | The historical SIE replay previously raised KeyError with no key. | [Earlier failure](../benchmarks/handover-20261203/sql-engine/replay-sie.stdout.txt) | The CLI writes a blocked report and exits 2 before making a request. | Done |
| 9 | Addressed | Unexpected CLI failures lacked context. | Operator CLI | Reports include the command, numeric OS error number when available, or JSON line and column. Free-form exception text is excluded. | Done |
| 10 | Low | **Abandoned model calls keep running.** A call that passes its time limit is abandoned in a background thread and may still finish and be charged. This is by design and noted in the code. | `orchestration.py`, `_within` | Cancel at the SDK level when the SDK supports it | Unknown |
| 11 | Low | **Phase names remain in code paths.** The CLI module is `migrationproof.phase2`. The comparison script is `run-phase2.ps1` and writes `benchmarks/phase2-live-*`, and the image tag is `migrationproof-eval:phase2`. | Source and scripts | Add `migrationproof.cli` and keep `phase2` as an alias, rename the script output and default paths, update docs | 1 to 2 hours |
| 12 | Addressed | Earlier CLI versions required an existing output directory. | [Original walkthrough](../benchmarks/handover-20261203/fresh-clone.log) | The SQL entry point, replay and optional audit output create their parent directories. | Done |
