# Deployment evidence manifest and release decision

**Release.** The competition release candidate is [v0.1.0-rc.3](https://github.com/masthan85/migrationproof/tree/v0.1.0-rc.3) at `637991a`. Windows and Ubuntu each recorded 281 passes and one skip. Native Linux Docker acceptance took 29.07 seconds in [merge CI #131](https://github.com/masthan85/migrationproof/actions/runs/47463859939). The fallback candidate is [v0.1.0-rc.2](https://github.com/masthan85/migrationproof/tree/v0.1.0-rc.2) at `13696e3`. Windows and Ubuntu each recorded 276 passes and one skip; native Linux Docker acceptance took 28.47 seconds in [rc.2 tag CI #126](https://github.com/masthan85/migrationproof/actions/runs/47370896668). The [rc.1 manifest](https://github.com/masthan85/migrationproof/blob/v0.1.0-rc.1/docs/submission-evidence-manifest.md) preserves the original submission evidence at `8655b5b`.

## Initial gap and validation

The merged baseline passed Windows and Ubuntu unit CI. The baseline workflow had no native Docker acceptance job. A separate Linux filesystem check reproduced two failures: an explicitly selected tracked link was refused with `link_path` and UID 65534 could not read an isolated root created with mode 0700. Earlier native Linux reports match these mechanisms. The current selector ignores Git links; the staged public tree is mount-readable under a private outer directory. The evaluator's restrictions and exact-diff approval still apply. [Baseline CI](https://github.com/masthan85/migrationproof/actions/runs/47253426940) · [Baseline handover reports](../benchmarks/handover-20261203/)

| Environment and revision | Recorded outcome | Evidence |
| --- | --- | --- |
| Ubuntu hosted runner, first integration revision `88cf856` | 266 passed, one skipped in 32.79 s. Pinned evaluator built. Acceptance run took 38.49 s. | [CI #121](https://github.com/masthan85/migrationproof/actions/runs/47254724499) · [Linux summary](../benchmarks/deployment-20261204/linux-run-121.json) |
| Windows hosted runner, same revision | 267 passed in 48.28 s. Saved evidence checker passed. | [CI #121 Windows job](https://github.com/masthan85/migrationproof/actions/runs/47254724499/job/144778996741) |
| Windows Docker Desktop, local initial integration run | All four expected replay verdicts, clean target after both refusals, 199.86 s. | [Windows summary](../benchmarks/deployment-20261204/windows-local.json) |

The earlier rows document PR #21 during development. Fallback acceptance is recorded in [rc.2 tag CI #126](https://github.com/masthan85/migrationproof/actions/runs/47370896668).

## Follow-up quality validation

At `8e3f692`, the verifier requires case-specific failure details from the host probes and a satisfied upstream regression policy before a registered baseline counts as reproduced. Ubuntu repeated the four expected deployment verdicts in 40.26 seconds. Windows Docker Desktop completed them locally in 277.58 seconds. The 12 archived agent reports remained consistent. See [full suite counts and release comparison](testing.md#competition-quality-check) and [PR quality run #128](https://github.com/masthan85/migrationproof/actions/runs/47462449742).

## What a passing replay establishes

- #8541 and #8946 each replay a retrieval-assisted saved repair, with 58/58 and 51/51 upstream results. #8315 uses its no-retrieval proposal. It retains the documented 11 passes plus two exact PostgreSQL assertion exceptions, zero unjustified failures and a null raw pass counter. The underlying suite counts 13 test methods and reports two failed subtests under one method.
- The known earlier #8315 rerank is rejected for differing typed results. The later unresolved rerank remains rejected separately for its Snowflake regression. This deployment replay does not generate any new autonomous repairs or new n=1 provider measurements.
- Each accepted saved diff is checked against its replayed edits. The missing-approval and wrong-digest paths are refused and leave the target clean. The recorded operator-approved positive path remains available, and the interactive demonstration lets an operator review and approve a fresh disposable apply. [Original approval evidence](../benchmarks/safety-demo-20261203-184950/)
- The historical 255-pass CI record belongs to engineering revision `73821fd`. Current CI counts belong to their own jobs. [Historical CI](https://github.com/masthan85/migrationproof/actions/runs/47180634324)

## Operational acceptance and limitations

Use [the runbook](deployment.md) to repeat the doctor, safety controls, offline replays, simulated outage and human review. Regression tests cover provider refusals with sentinel credentials, bounded retries, deadlines, unavailable verification, interrupted approval and audit checkpointing, atomic replacement on disk errors and separate concurrent workspaces. Published summaries omit private verifier data. The local hash chain detects internal inconsistencies; an operator able to replace the whole archive can replace its hashes.

The [Azure guide](azure-deployment.md) is a reference design. macOS, rootless Docker, VM sizing, credential rotation on a real vault, Azure telemetry export, host power-loss recovery and distributed scheduling remain unverified. Restart from scratch on interruption. Keep rc.2 as the stable fallback for subsequent changes.
