# Infer-a-thon engineering status

**Snapshot:** 3 December 2026. **Tested commit:** merged main commit `73821fd66738382c197d2869156bb4104435bf47b1e80fe0da067ae453158833` (PR #15). **Release tag:** `v0.1.0-rc.1` at `8655b5b` (PR #16, documentation and evidence only). **Internal target:** 4 December. **Submission deadline supplied by the user:** 7 December.

This file is the release status summary. The single authoritative evidence index is [submission-evidence-manifest.md](submission-evidence-manifest.md). Historical benchmark reports remain immutable evidence: a later verifier can reject an earlier accepted patch without rewriting the original report. Current verification status and status-at-run are therefore kept distinct.

## Current implementation

| Area | Status | Evidence |
| --- | --- | --- |
| Primary reasoner | DeepSeek-V4.1-Flash via Superlinked SIE Relay is the chosen configuration | Saved reports in [`benchmarks/`](../benchmarks/) identify `deepseek-ai/DeepSeek-V4.1-Flash-1017`. |
| Retrieval | BGE-M3 embeddings with Qwen3-Reranker-0.6B are implemented and used in live trials | Retrieval events and credit totals in successful and failed reports; provider call totals vary by case. |
| Agent and tools | Implemented: bounded repository reads/find/search, isolated source edits, restricted capabilities and structured audit history | [`orchestration.py`](../src/migrationproof/orchestration.py), [`repository_tools.py`](../src/migrationproof/repository_tools.py), and orchestration tests. |
| Independent verification | Implemented. Private probes and full regression output now stay out of model feedback; only aggregate status and safe diagnostics are sent | [`case_runner.py`](../src/migrationproof/case_runner.py), [`evaluator/probe.py`](../evaluator/probe.py), `test_hidden_verifier_details_stay_out_of_model_context_but_in_report`. |
| Verification probes | Strengthened locally: extrema arities 2–5, all 32 NULL masks over five columns, ties/duplicates/zero/mixed signs; division probes include reversed operands and a sum expression | User-run Docker replay on 3 December executed these probes against every saved proposal; outcomes are in the timestamped reports below. Docker is unavailable in this agent environment. |
| Regression exceptions | An upstream assertion rewritten by the fix is recorded as an explicit exception, never added to the passing count; other failing assertions remain failures | [`case_runner.py`](../src/migrationproof/case_runner.py), [`test_superseded_assertions.py`](../tests/test_superseded_assertions.py). |
| Human approval | **Demonstrated locally.** User approved the exact #8541 diff; no-approval attempt was blocked; independent Docker verification passed 58/58 before application to a disposable checkout. Shared branch remained uncommitted and unpushed. | [Safety demo summary](../benchmarks/safety-demo-20261203-184950/summary.json), [approved verification](../benchmarks/safety-demo-20261203-184950/approved-apply.json), [unapproved refusal](../benchmarks/safety-demo-20261203-184950/unapproved-apply.json), [reviewed diff](../benchmarks/safety-demo-20261203-184950/reviewed-8541.diff), [offline controls](../benchmarks/safety-demo-20261203-184950/offline-controls.json). |
| Docker and live SIE | Docker daemon and SIE key were not available to this agent. The user subsequently completed the Docker safety demonstration locally; no additional live SIE call was made. | User-run safety evidence is linked above. |

## Three SQLGlot cases

All cases use the public MIT-licensed SQLGlot source at pinned revision `2e86ded7d0f6474e9041882058358616fb911464`. The baseline reproduction and historical provenance are recorded in [`phase2-cases-and-methodology.md`](phase2-cases-and-methodology.md) and [`benchmarks/phase2-repository-baselines.json`](../benchmarks/phase2-repository-baselines.json).

| Case | Defect and issue provenance | Saved autonomous source repair | Current status against strengthened probes |
| --- | --- | --- | --- |
| #8541 | SQLite scalar multi-argument `MAX`/`MIN` semantics emitted for DuckDB; [issue #8541](https://github.com/tobymao/sqlglot/issues/8541) | User-run strengthened replay verified both DeepSeek patches, with 58/58 upstream tests each. | Latest reports `20261203-113141-reverify-20261202-234103-...json` (SIE rerank) and `...235531-...json` (no retrieval) both say `verified_repair`; both baseline reproductions are confirmed. The earlier ParseError reports are retained. |
| #8315 | DuckDB/Postgres `GREATEST`/`LEAST` ignore NULL arguments; SQLite multi-argument `MAX`/`MIN` returns NULL if any argument is NULL. The two exact Postgres assertions were later rewritten by merged [PR #8320](https://github.com/tobymao/sqlglot/pull/8320). | User-run strengthened replay verified the no-retrieval patch on all hidden probes. Its 13-test selection had 11 passes, 2 explicit superseded-assertion failures and 0 other failures. The old reranked false positive was rejected. | Latest live SIE rerank report [`20261203-155750-final-sqlglot-8315-deepseek-sie_rerank.json`](../benchmarks/20261203-155750-final-sqlglot-8315-deepseek-sie_rerank.json): unresolved; 8/8 independent queries passed (36 rows each), but the regression suite had 1 unjustified failure: `test_sqlite [snowflake -> MIN(x, y, z)]`, plus the 2 known Postgres exceptions. Its unsafe patch is retained in the matching [diff](../benchmarks/20261203-155750-final-sqlglot-8315-deepseek-sie_rerank.diff). |
| #8946 | The pinned commit is dated 3 September 2026; issue #8946 was filed 9 November. The local pinned baseline report reproduces the same typed SQLite-to-DuckDB missing-`NULLIF` defect documented by the issue. The issue page alone does not identify this SHA as the reporter's revision. Merged [PR #8950](https://github.com/tobymao/sqlglot/pull/8950) fixed the defect and added DuckDB, Snowflake and BigQuery coverage. | User-run strengthened replay verified both historical DeepSeek patches with independent probes and 51/51 upstream tests. | Reports `20261203-113141-reverify-20261202-235135-...json` (SIE rerank) and `...20261203-004109-...json` (no retrieval) both say `verified_repair`. |

## Official Track 2 requirement map

The official [Infer-a-Thon problem statement](https://docs.google.com/document/d/1WWQrRUKV_aTIXQmEFK6JAyJlaMu_EO0FhKWhgwlS-L8/edit?tab=t.0) was reviewed. This maps its Track 2 criteria to current evidence; a criterion is not marked complete merely because the capability exists in code.

| Official requirement | Evidence and status |
| --- | --- |
| Use a real repository of at least 50,000 lines with issue, history and CI context | **Met for the selected source.** SQLGlot is public, its pinned baseline has 138,932 tracked Python lines across 253 files, and the three cases reference upstream issues #8541, #8315 and #8946 plus upstream history/PRs. Measurement was run against the prepared pinned checkout. |
| Use SIE for an engineering capability; retrieval is optional | **Met.** User-run strengthened replay confirms SIE-rerank source repairs for #8541 and #8946. A new #8315 SIE-rerank repair is still a project completion goal, but is not required to establish that SIE was used as an engineering capability. |
| Use tools to search, inspect, edit, run tests, and produce a patch | **Implemented and exercised.** Saved live-agent reports show tool traces, edits and patches. Core implementation and safety evidence are on `main` at merge commit `73821fd`; this branch adds release documentation and the evidence manifest. |
| Check the result with tests/build or equivalent health checks | **Met for the three demonstrated repairs.** Both #8541 and #8946 repairs and the #8315 no-retrieval repair passed strengthened hidden probes. For #8315, the upstream regression run retains two exact superseded-assertion exceptions and zero other failures; those assertions are not counted as passes. The prior #8315 rerank false positive was rejected. |
| Restrict actions, require human approval before shared changes, block destructive actions, and log actions | **Demonstrated.** The live #8541 diff matched its approved SHA before and after independent Docker verification (58/58); a missing-approval attempt was refused; the patch was applied only in a disposable checkout, with no shared commit or push. Offline refusal and hash-chained audit evidence is also retained. |
| Demonstrate three real cases end-to-end, explain verification, show measured comparisons, and show a blocked unsafe action or uncertainty | **Engineering evidence met; presentation remains.** Three real source repairs have strengthened-verifier evidence; #8315's exact upstream exceptions and later Snowflake failure remain explicit. Historical comparisons and the live blocked/approved safety flow are documented. The final presentation/video has not yet been recorded. |
| Publish a public repository under an accepted license and put Workflow/Input/Action/Proof at the start of README | **Met for the current repository.** GitHub serves the public repository README; local LICENSE is Apache-2.0 and README starts with the four required fields. |
| Include Superlinked republication permission wording | **Authorized and included.** The repository owner authorized the exact required sentence, now present in the README. |

The live safety demonstration and main-branch CI are complete. Remaining release work is review of the documentation/evidence PR, presentation/video preparation, confirming the current organizer brief, and submission upload. A third successful #8315 SIE-rerank repair is desirable, but is not a release blocker: there are already three distinct autonomous source repairs, including two strengthened-verifier-confirmed SIE-rerank repairs (#8541 and #8946). The latest #8315 rerank patch is not accepted.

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
| #8315, SIE rerank (`20261203-155750`, latest main run) | unresolved; 8/8 independent queries passed; one unjustified Snowflake regression failure; two superseded Postgres assertions remain exceptions | 900.0 s (full budget; model time 862.8 s) | 24 | 420,704 / 153,395 observed; final usage incomplete | 35,920 observed; final credit usage incomplete |

The latest trace had 5 reads, 7 finds, 8 searches and one patch. After that patch
failed the regression suite, the agent spent 9 further investigation decisions and
a truncated-response retry before its final model call timed out with only 2.25
seconds available. The model input grew from 5,086 tokens on the first decision to
about 31,000 on later decisions. One malformed read was safely rejected. The
recorded generated patch passed the independent query probes but altered Snowflake
`MIN(x, y, z)` behavior, triggering `test_sqlite [snowflake -> MIN(x, y, z)]`, and was not accepted.

Since PR #16, an available verifier failure after a repository patch
transitions directly to a correction-or-stop phase. The next decision exposes only
`patch` and `stop`, with the aggregate verifier diagnostic; it does not expose
hidden SQL, test names, or expected outputs. This bounded scheduling change is
covered by an offline regression test and makes time for the next repair decision
by stopping repetitive investigation. It does not affect the verifier or case
allowlists. No live model call was made for this change.

For the two cases with successful retrieval and no-retrieval pairs, the observed rerank run was 63.6 seconds faster and used one fewer model call for #8541, with essentially equal credits; for #8946 it was 247.0 seconds faster, used 16 fewer model calls and 8,814 fewer credits. The #8541 pair used different input/output token mixes. These small, unpaired samples do not establish a general SIE advantage or causality. Full trial details and failed runs are indexed in [`superlinked-reasoning-results.md`](superlinked-reasoning-results.md).

## Test status

On release baseline `main` at `73821fd66738382c197d2869156bb4104435bf47b1e80fe0da067ae453158833`, local `python -m pytest -q` completed with **254 passed, 1 skipped, 0 failed** (255 collected; pytest time 125.82 seconds, measured wall time 128.29 seconds). The skip is `test_link_swapping_refused`, which needs Windows symlink privilege. GitHub Actions [run #101](https://github.com/masthan85/migrationproof/actions/runs/47180634324) on the same main commit completed successfully: **255 passed in 43.19 seconds**, 0 skipped and 0 failed. The user-run Docker approval demonstration is recorded in the evidence manifest.

## Required next steps

1. Finish the pitch deck and record the demonstration video from saved evidence. No new #8315 SIE call is required.
2. Run `python -m migrationproof.evidence` and the test suite on the final commit, and tag it if anything changed since `v0.1.0-rc.1`.
3. Submit the repository link, video and deck on the Luma form by 7 December. The official brief was rechecked on 3 December; see the [evidence manifest](submission-evidence-manifest.md) for what the organizers have and have not specified.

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

## User-run safety and approval demonstration

The #8541 reranked repair is already verified under the strengthened probes (58/58 upstream tests). The following demonstration uses that saved diff, does not call a model, prepares a fresh disposable checkout, records refusal of an unapproved apply, prompts you to inspect the exact patch, then independently verifies it in Docker before applying it only to the disposable checkout. No API key is needed. In PowerShell from the repository root:

```powershell
python -m pip install -e ".[test]"
.\scripts\run-safety-demo.ps1
Get-Content (Get-ChildItem benchmarks -Directory -Filter 'safety-demo-*' | Sort-Object Name -Descending | Select-Object -First 1 | ForEach-Object { Join-Path $_.FullName 'summary.json' }) -Raw | ConvertFrom-Json | Format-List
```

The script builds or reuses the pinned local evaluator image and writes all refusal, review, approval and verification reports to a fresh `benchmarks/safety-demo-<timestamp>/` directory. It never commits, pushes or modifies an upstream repository or shared branch. Typing anything other than `APPLY` exits without applying the patch.
