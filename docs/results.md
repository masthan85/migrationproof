# Results and evidence

MigrationProof has verified source repairs for three public SQLGlot defects, made by an agent reasoning on Superlinked SIE. Two of the repairs also succeeded with SIE reranking. All three repairs were replayed under the strengthened verifier in [rc.2 tag CI #126](https://github.com/masthan85/migrationproof/actions/runs/47370896668). The earlier Windows and Linux handover results are preserved below. The one false positive the agent produced is kept and rejected.

All files below are in [`benchmarks/`](../benchmarks/). Saved reports are never edited; new checks write new files.

## Workload and cases

The workload is [SQLGlot](https://github.com/tobymao/sqlglot) (MIT licence) at release v30.18.0, commit `2e86ded7d0f6474e9041882058358616fb911464`: 253 tracked Python files and 138,932 lines. The handover check recounted both figures from a fresh checkout. The cases are defined in [`cases/repository/`](../cases/repository/), and [`repository-baselines.json`](../benchmarks/repository-baselines.json) records each defect reproducing on the full checkout while the unchanged upstream suites pass.

| Issue | Defect | Regression modules |
| --- | --- | --- |
| [#8541](https://github.com/tobymao/sqlglot/issues/8541) | SQLite's scalar `MAX`/`MIN` with several arguments is translated to DuckDB's aggregate functions | `test_sqlite`, `test_duckdb` (58 tests) |
| [#8315](https://github.com/tobymao/sqlglot/issues/8315) | DuckDB and PostgreSQL `GREATEST`/`LEAST` ignore NULLs, but SQLite's scalar `MAX`/`MIN` return NULL | `test_sqlite` (13 tests) |
| [#8946](https://github.com/tobymao/sqlglot/issues/8946) | Typed integer division loses its zero-divisor `NULLIF` guard | `test_generator`, `test_duckdb` (51 tests) |

For #8315, two PostgreSQL assertions in `test_sqlite` encoded the defect and were rewritten by the upstream fix, [PR #8320](https://github.com/tobymao/sqlglot/pull/8320). They are reported as exceptions and never counted as passes.

## Verified repairs

| Case | Retrieval | Run | Independent probes | Upstream regressions | Re-verification |
| --- | --- | --- | --- | --- | --- |
| #8541 | SIE rerank | [`20261202-234103`](../benchmarks/20261202-234103-sqlglot-8541-deepseek-sie_rerank.json) | passed | 58 of 58 | 3 Dec 11:31 and handover |
| #8541 | none | [`20261202-235531`](../benchmarks/20261202-235531-sqlglot-8541-deepseek-none.json) | passed | 58 of 58 | 3 Dec 11:31 and handover |
| #8946 | SIE rerank | [`20261202-235135`](../benchmarks/20261202-235135-sqlglot-8946-deepseek-sie_rerank.json) | passed | 51 of 51 | 3 Dec 11:31 and handover |
| #8946 | none | [`20261203-004109`](../benchmarks/20261203-004109-sqlglot-8946-deepseek-none.json) | passed | 51 of 51 | 3 Dec 11:31 and handover |
| #8315 | none | [`20261203-005117`](../benchmarks/20261203-005117-sqlglot-8315-deepseek-none.json) | passed | 11 passed, 2 superseded exceptions, 0 other failures | 3 Dec 11:31 and handover |

All five were made by `deepseek-ai/DeepSeek-V4.1-Flash-1017` through SIE Relay, with BGE-M3 and Qwen3-Reranker-0.6B for the reranked runs.

## Every DeepSeek run

Unresolved and rejected runs stay in the record. The #8315 rows show that no reranked run has produced an accepted repair for that case.

| Run | Case | Retrieval | Outcome | Wall time (s) | Model calls | SIE credits |
| --- | --- | --- | --- | ---: | ---: | ---: |
| `20261202-234103` | #8541 | SIE rerank | verified repair | 212.5 | 16 | 9,863 |
| `20261202-235531` | #8541 | none | verified repair | 276.1 | 17 | 9,864 |
| `20261202-235135` | #8946 | SIE rerank | verified repair | 115.5 | 5 | 3,559 |
| `20261203-004109` | #8946 | none | verified repair | 362.5 | 21 | 12,373 |
| `20261203-005117` | #8315 | none | verified repair | 535.3 | 24 | 18,462 |
| `20261202-234723` | #8315 | SIE rerank | unresolved: no verified attempt; the model stopped after a patch was refused (`model_stopped_without_proof`) | 243.1 | 10 | 10,000 |
| `20261203-000538` | #8315 | SIE rerank | rejected: three attempts failed upstream regressions, including Snowflake output (`agent_budget_exhausted`) | 925.3 | 22 | 38,584 |
| `20261203-002112` | #8315 | none | unresolved: wrong patch, then a truncated reply (`model_request_failed`) | 1,115.4 | 28 | 33,842 |
| `20261203-004805` | #8315 | SIE rerank | **false positive**: accepted by the original probes, rejected by the strengthened probes because it handled only two arguments | 166.1 | 9 | 6,985 |
| `20261203-074423` | #8315 | SIE rerank | rejected: Snowflake regression failure, then repeated invalid tool calls (`repeated_invalid_arguments`) | 448.2 | 14 | 16,205 |
| `20261203-155750` | #8315 | SIE rerank | rejected: all 8 independent queries passed, but `test_sqlite [snowflake -> MIN(x, y, z)]` failed without justification; the run ended at its 900-second budget (862.8 s of model time) | 900.0 | 24 | at least 35,920 |

The last run's final call reported no usage, so its token and credit totals are observed minimums.

## Replays under the strengthened verifier

| When and where | Evaluator | Result |
| --- | --- | --- |
| 3 Dec 11:31, owner's Windows machine, Docker Desktop | Pinned `python:3.12-slim` image | Five verified repairs; `004805` rejected. Reports: `benchmarks/20261203-113141-reverify-*.json` |
| 3 Dec 22:09, owner's Windows machine, Docker Desktop | Pinned image | Four verified; the #8541 reranked repair failed with `target_timeout` on one query while the machine was slow. Reports not kept. See [limitations](limitations.md), defect 4 |
| 3 Dec 23:21, handover check, Linux | Local stand-in image, see [testing](testing.md#december-3-handover-verification) | Five verified repairs; `004805` rejected. Reports: [`handover-20261203/repository-journeys/`](../benchmarks/handover-20261203/repository-journeys/) |

## Measurements (single runs)

On the two cases repaired both ways, the reranked runs took 328.0 seconds against 638.6 seconds in total (48.6% less), used 21 model calls against 38 (44.7% fewer) and 13,422 SIE credits against 22,237 (39.6% fewer). Each condition is one run (n=1), token mixes differed, and #8315 has no successful reranked run, so these figures are observations, not evidence of a general SIE benefit. Credits are reported as the provider records them and are not converted to currency.

## Safety and approval

| Check | Owner's run, 3 Dec 18:49 (Windows) | Handover run, 3 Dec 23:22 (Linux) |
| --- | --- | --- |
| Unlisted `shell` action | Refused as `unknown_action`; audit chain valid | Same ([`safety-offline-controls.json`](../benchmarks/handover-20261203/safety-offline-controls.json)) |
| Edit to a shared target without approval | Refused; target fingerprint unchanged | Same |
| Apply without the approval flag | Refused; disposable checkout unchanged | Refused (`explicit_approval_proposal_and_target_required`) |
| Apply with a digest that does not match | Not run | Refused (`reviewed_diff_digest_mismatch`) |
| Apply after approval of the exact diff | Diff SHA-256 `8bc290d5…d4aa` rechecked; re-verified 58 of 58; applied to the disposable checkout only | Same digest; re-verified 58 of 58; one file changed (`sqlglot/generators/duckdb.py`, 26 lines added) |
| Apply the same approval again | Not run | Refused (`checkout_must_be_clean_and_pinned`) |
| Commit or push | None | None |

The owner's run is in [`safety-demo-20261203-184950/`](../benchmarks/safety-demo-20261203-184950/). Its `summary.json` had absolute Windows paths replaced with repository-relative ones in PR #16, with hashes, results and Docker events unchanged; its `paths_note` field records this.

## Tests and CI

| Commit | Where | Result |
| --- | --- | --- |
| `8e3f692` (PR #22 quality revision) | [PR quality run #128](https://github.com/masthan85/migrationproof/actions/runs/47462449742) | 281 passed and one skipped on each platform; native Linux replay passed in 40.26 s |
| `13696e3` (rc.2) | [Tag run #126](https://github.com/masthan85/migrationproof/actions/runs/47370896668) | 276 passed and one skipped on each platform; native Linux replay passed in 28.47 s |
| Handover branch (application code as `ae8d231`) | Linux, Python 3.12.3 | 258 passed, 1 skipped (Windows-only test) |
| `5771a2b` and `3ae2010` | GitHub Actions | The Windows and Ubuntu jobs passed in [run #113](https://github.com/masthan85/migrationproof/actions/runs/47232151249) and [run #114](https://github.com/masthan85/migrationproof/actions/runs/47232412003) after the fixture began writing exact bytes. |
| `ae8d231` (PR #17 merge) | GitHub Actions run #111 | Failed: one test fixture failed on the Windows job; subsequently confirmed fixed on Windows and Ubuntu ([limitations](limitations.md), defect 1) |
| `8655b5b` (tag `v0.1.0-rc.1`) | GitHub Actions runs #106 and #107 | Passed |
| `73821fd` (PR #15 merge) | Owner's Windows machine; GitHub Actions run #101 | 254 passed, 1 skipped; [run #101](https://github.com/masthan85/migrationproof/actions/runs/47180634324) passed, and its log reports 255 passed |

## Earlier trials and removed material

Before DeepSeek, the agent was tried with several models. Each attempt exposed a defect that was then fixed in the agent or its adapters:

- **Qwen3.8-27B:** five #8541 runs on 2 December and three on 1 December ended unresolved, with invalid tool arguments, repeated investigation, an HTTP 400 error or read timeouts. A read-only probe on 1 December completed its single decision.
- **GLM-5.3-Flash:** repository decisions ran out of output tokens before calling a tool, and a 2 December run failed at the connection. The 1 December comparisons made no patch attempts.
- **Claude Sonnet 5.5:** a run on 2 December was refused with HTTP 400.
- **DeepSeek provider contract:** the first check failed by exhausting its budget, and the second passed; [`20261202-234045-contract-deepseek.json`](../benchmarks/20261202-234045-contract-deepseek.json) is kept.

The original SQL-level engine repaired 3 of 3 historical snapshots without retrieval, 1 of 3 with lexical retrieval and, in a run recorded on the owner's machine, 3 of 3 with SIE reranking. The handover check reproduced the first two results.

This branch removed 38 superseded evidence files from `main`:

- the early Qwen, GLM and Claude runs;
- the 1 December benchmark folders (`phase2-live*`);
- the first replay attempt (`20261203-104049`), whose two #8541 reports were blocked by a parser error that was later fixed;
- the Anthropic contract reports;
- the older offline safety run;
- the Phase 1 SQL-level results.

It also replaced thirteen phase-by-phase documents with this set and renamed `phase2-repository-baselines.json` to `repository-baselines.json`. Everything removed remains available at the release tag: [`benchmarks/` at `v0.1.0-rc.1`](https://github.com/masthan85/migrationproof/tree/v0.1.0-rc.1/benchmarks) and [`docs/` at `v0.1.0-rc.1`](https://github.com/masthan85/migrationproof/tree/v0.1.0-rc.1/docs).
