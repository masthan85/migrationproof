# Infer-a-thon engineering status

**Snapshot:** 3 December 2026. **Internal target:** 4 December. **Submission deadline supplied by the user:** 7 December.

This file is the authoritative status summary. Historical benchmark reports remain immutable evidence: a later verifier can reject an earlier accepted patch without rewriting the original report. Current verification status and status-at-run are therefore kept distinct.

## Current implementation

| Area | Status | Evidence |
| --- | --- | --- |
| Primary reasoner | DeepSeek-V4.1-Flash via Superlinked SIE Relay is the chosen configuration | Saved reports in [`benchmarks/`](../benchmarks/) identify `deepseek-ai/DeepSeek-V4.1-Flash-1017`. |
| Retrieval | BGE-M3 embeddings with Qwen3-Reranker-0.6B are implemented and used in live trials | Retrieval events and credit totals in successful and failed reports; provider call totals vary by case. |
| Agent and tools | Implemented: bounded repository reads/find/search, isolated source edits, restricted capabilities and structured audit history | [`orchestration.py`](../src/migrationproof/orchestration.py), [`repository_tools.py`](../src/migrationproof/repository_tools.py), and orchestration tests. |
| Independent verification | Implemented. Private probes and full regression output now stay out of model feedback; only aggregate status and safe diagnostics are sent | [`case_runner.py`](../src/migrationproof/case_runner.py), [`evaluator/probe.py`](../evaluator/probe.py), `test_hidden_verifier_details_stay_out_of_model_context_but_in_report`. |
| Verification probes | Strengthened locally: extrema arities 2–5, all 32 NULL masks over five columns, ties/duplicates/zero/mixed signs; division probes include reversed operands and a sum expression | User-run Docker replay on 3 December executed these probes against every saved proposal; outcomes are in the timestamped reports below. Docker is unavailable in this agent environment. |
| Regression exceptions | An upstream assertion rewritten by the fix is recorded as an explicit exception, never added to the passing count; other failing assertions remain failures | [`case_runner.py`](../src/migrationproof/case_runner.py), [`test_superseded_assertions.py`](../tests/test_superseded_assertions.py). |
| Human approval | Exact-diff review/application flow is present; live demonstration against a source repair is pending | [`phase2-reproduction.md`](phase2-reproduction.md), approval and safety tests. |
| Docker and live SIE | Not available in this execution environment on 3 December: Docker daemon unavailable and `SIE_API_KEY` absent | No Docker/SIE commands were counted as executed here. User runs below are required for live confirmation. |

## Three SQLGlot cases

All cases use the public MIT-licensed SQLGlot source at pinned revision `2e86ded7d0f6474e9041882058358616fb911464`. The baseline reproduction and historical provenance are recorded in [`phase2-cases-and-methodology.md`](phase2-cases-and-methodology.md) and [`benchmarks/phase2-repository-baselines.json`](../benchmarks/phase2-repository-baselines.json).

| Case | Defect and issue provenance | Saved autonomous source repair | Current status against strengthened probes |
| --- | --- | --- | --- |
| #8541 | SQLite scalar multi-argument `MAX`/`MIN` semantics emitted for DuckDB; [issue #8541](https://github.com/tobymao/sqlglot/issues/8541) | User-run strengthened replay verified both DeepSeek patches, with 58/58 upstream tests each. | Latest reports `20261203-113141-reverify-20261202-234103-...json` (SIE rerank) and `...235531-...json` (no retrieval) both say `verified_repair`; both baseline reproductions are confirmed. The earlier ParseError reports are retained. |
| #8315 | DuckDB/Postgres `GREATEST`/`LEAST` ignore NULL arguments; SQLite multi-argument `MAX`/`MIN` returns NULL if any argument is NULL. The two exact Postgres assertions were later rewritten by merged [PR #8320](https://github.com/tobymao/sqlglot/pull/8320). | User-run strengthened replay verified the no-retrieval patch on all hidden probes. The 13-test regression selection had 2 explicit superseded-assertion failures and 0 other failures (11 passed; the 2 are not counted as passes). The old reranked false positive was rejected by the probes. | `20261203-113141-reverify-20261203-005117-...json`: verified repair. `...004805-...json`: unverified proposal, probe failed. The separate `20261203-074423` rerank trial still records its Snowflake regression failure. |
| #8946 | The pinned commit is dated 3 September 2026; issue #8946 was filed 9 November. The local pinned baseline report reproduces the same typed SQLite-to-DuckDB missing-`NULLIF` defect documented by the issue. The issue page alone does not identify this SHA as the reporter's revision. Merged [PR #8950](https://github.com/tobymao/sqlglot/pull/8950) fixed the defect and added DuckDB, Snowflake and BigQuery coverage. | User-run strengthened replay verified both historical DeepSeek patches with independent probes and 51/51 upstream tests. | Reports `20261203-113141-reverify-20261202-235135-...json` (SIE rerank) and `...20261203-004109-...json` (no retrieval) both say `verified_repair`. |

## Official Track 2 requirement map

The official [Infer-a-Thon problem statement](https://docs.google.com/document/d/1WWQrRUKV_aTIXQmEFK6JAyJlaMu_EO0FhKWhgwlS-L8/edit?tab=t.0) was reviewed. This maps its Track 2 criteria to current evidence; a criterion is not marked complete merely because the capability exists in code.

| Official requirement | Evidence and status |
| --- | --- |
| Use a real repository of at least 50,000 lines with issue, history and CI context | **Met for the selected source.** SQLGlot is public, its pinned baseline has 138,932 tracked Python lines across 253 files, and the three cases reference upstream issues #8541, #8315 and #8946 plus upstream history/PRs. Measurement was run against the prepared pinned checkout. |
| Use SIE for an engineering capability; retrieval is optional | **Met.** User-run strengthened replay confirms SIE-rerank source repairs for #8541 and #8946. A new #8315 SIE-rerank repair is still a project completion goal, but is not required to establish that SIE was used as an engineering capability. |
| Use tools to search, inspect, edit, run tests, and produce a patch | **Implemented and exercised.** Saved live-agent reports show tool traces, edits and patches. The evidence branch is under review in PR #14; it has not been merged. |
| Check the result with tests/build or equivalent health checks | **Met for the three demonstrated repairs.** Both #8541 and #8946 repairs and the #8315 no-retrieval repair passed strengthened hidden probes. For #8315, the upstream regression run retains two exact superseded-assertion exceptions and zero other failures; those assertions are not counted as passes. The prior #8315 rerank false positive was rejected. |
| Restrict actions, require human approval before shared changes, block destructive actions, and log actions | **Implemented; offline tests pass.** Restricted tools, single-use exact-diff approval, destructive action refusal and audit history have test coverage. A live safety/approval demonstration remains pending. |
| Demonstrate three real cases end-to-end, explain verification, show measured comparisons, and show a blocked unsafe action or uncertainty | **Partly met.** Three real source repairs now have strengthened-verifier evidence, with #8315 explicitly retaining two superseded upstream assertion exceptions. Historical comparisons are documented. A new #8315 SIE-rerank repair and live safety/approval demonstration remain pending. |
| Publish a public repository under an accepted license and put Workflow/Input/Action/Proof at the start of README | **Met for the current repository.** GitHub serves the public repository README; local LICENSE is Apache-2.0 and README starts with the four required fields. |
| Include Superlinked republication permission wording | **Authorized and included.** The repository owner authorized the exact required sentence, now present in the README. |

The project is not yet submission-ready: a successful #8315 SIE-rerank repair and live safety demonstration remain open items. All saved accepted repairs other than the known #8315 false positive now have current strengthened-verifier evidence.

## Measured SIE results and limitations

These are single saved runs per condition (`n=1`), not a controlled repeated benchmark. Runtime includes agent and verification work. SIE credit consumption is provider-reported. Values below are not converted into USD, and retrieval conditions have their own retrieval calls and latency.

| Case / condition | Outcome at run time | Wall time | Model calls | Input / output tokens | Observed SIE credits |
| --- | --- | ---: | ---: | ---: | ---: |
| #8541, SIE rerank (`20261202-234103`) | verified; 58/58 | 212.5 s | 16 | 178,964 / 32,573 | 9,863 |
| #8541, no retrieval (`20261202-235531`) | verified; 58/58 | 276.1 s | 17 | 103,504 / 56,247 | 9,864 |
| #8946, SIE rerank (`20261202-235135`) | verified; 51/51 | 115.5 s | 5 | 44,945 / 17,670 | 3,559 |
| #8946, no retrieval (`20261203-004109`) | verified; 51/51 | 362.5 s | 21 | 110,500 / 75,396 | 12,373 |
| #8315, no retrieval (`20261203-005117`) | verified under then-current verifier; 13/13 | 535.3 s | 24 | 153,828 / 115,298 | 18,462 |
| #8315, SIE rerank (`20261203-074423`) | unresolved; Snowflake regression failed; no repair accepted | 448.2 s | 14 | 208,536 / 82,745 | 16,205 |

For the two cases with successful retrieval and no-retrieval pairs, the observed rerank run was 63.6 seconds faster and used one fewer model call for #8541, with essentially equal credits; for #8946 it was 247.0 seconds faster, used 16 fewer model calls and 8,814 fewer credits. The #8541 pair used different input/output token mixes. These small, unpaired samples do not establish a general SIE advantage or causality. Full trial details and failed runs are indexed in [`superlinked-reasoning-results.md`](superlinked-reasoning-results.md).

## Test status

Latest full offline validation after the parser-error fix: `python -m pytest -q` completed in 113.72 seconds with **252 passed, 1 skipped, 0 failed** (253 collected). Pytest emitted one cache-write permission warning; it did not affect test results. GitHub Actions CI passed on this code. User-run Docker replay outcomes are documented above; no new live SIE call was made.

## Required next steps

1. Complete a live `sie_rerank` run for #8315 with DeepSeek; use the strengthened no-retrieval repair and failed rerank report as evidence, not as a substitute for this run.
2. Demonstrate a denied destructive action and exact-diff human approval; retain the reports.
3. Run final GitHub CI for the evidence update, record the commit and workflow URL, and prepare the presentation using only verified results.

## Recheck saved patches locally (no model calls)

The script rebuilds the evaluator image, prepares clean pinned checkouts, and
replays five historical proposals plus the known #8315 rerank false positive
through the strengthened verifier. It never changes the pinned checkouts and does
not call SIE. After the parser-error handling fix, the user-run replay verified
both #8541 patches, both #8946 patches and the #8315 no-retrieval patch. It rejected
the old #8315 rerank false positive. Preserve and inspect every report and summary.

```powershell
.\scripts\verify-saved-repairs.ps1
```

## User-run live SIE verification

The saved-patch replay is complete; do not repeat it unless the verifier or saved proposals change. To produce the remaining live #8315 rerank result, from the repository root in PowerShell confirm Docker Desktop is running and set the existing SIE key privately (`SIE_API_KEY`) if needed. Do not paste it into chat. Use a fresh report path:

```powershell
$python = (Resolve-Path '.\.venv\Scripts\python.exe').Path
$env:PYTHONPATH = (Resolve-Path '.\src').Path
$env:MIGRATIONPROOF_REASONING_PROVIDER = 'sie'
$env:MIGRATIONPROOF_MODEL = 'deepseek-ai/DeepSeek-V4.1-Flash-1017'
$env:MIGRATIONPROOF_REASONING_EFFORT = 'provider_default'
$env:MIGRATIONPROOF_MODEL_TIMEOUT_SECONDS = '300'
docker version --format '{{.Server.Version}}'
if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop with the Linux engine' }
$imageId = (docker image inspect migrationproof-eval:phase2 --format '{{.Id}}').Trim()
if ($LASTEXITCODE -ne 0 -or $imageId -notmatch '^sha256:[0-9a-f]{64}$') { throw 'Build the evaluator image first' }
$prepared = Get-Content 'work/phase2/sqlglot-8315-prepared.json' -Raw | ConvertFrom-Json
$report = 'benchmarks/20261203-final-sqlglot-8315-deepseek-sie_rerank.json'
& $python -m migrationproof.phase2 run-repository --case cases/repository/sqlglot-8315.json --checkout $prepared.checkout --image $imageId --mode sie_rerank --max-steps 30 --context-chars 100000 --attempts 2 --output-tokens 4096 --wall-seconds 900 --output $report
if ($LASTEXITCODE -ne 0) { throw 'Repository trial command failed' }
$result = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
$result | Select-Object status,error,error_details,attempts,source_inspected,verification,metrics | Format-List
$result.patch
```

The local evaluator image should be rebuilt after source changes and its immutable image ID captured. Keep the report and `.diff`; do not rerun a report path that already contains evidence. Current execution here cannot validate Docker connectivity or access SIE credentials, so the command above is a user-side step, not a test claimed as completed.
