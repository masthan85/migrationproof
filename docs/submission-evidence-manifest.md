# Infer-a-thon submission evidence manifest

**Snapshot:** 3 December 2026

**Tested commit:** `main` at `73821fd66738382c197d2869156bb4104435bf47b1e80fe0da067ae453158833` (the PR #15 merge; this repository uses SHA-256 commit IDs, so full IDs are 64 characters).

**Release tag:** `v0.1.0-rc.1` at `8655b5b24978c0a9e3bcd04f442c2232ea10d439286728a4324c1b7159a1280d` (the PR #16 merge). Between the tested commit and the tag only documentation, README and evidence files changed; no source, test or verifier code did.

**Merged change:** PR [#15](https://github.com/masthan85/migrationproof/pull/15)
**Purpose:** One index for the case evidence, tests, safety proof, measurements, reproduction steps and release checklist. Paths below are relative to this repository. Every local link was rechecked against the tagged release on 3 December.

## How to read this evidence

Four kinds of statement appear in these documents, and they carry different weight.

**Verified facts** can be rechecked by anyone from the repository, offline and without keys: the test suite, `python -m migrationproof.evidence` (audit hash chains and diff integrity for every saved report), the case definitions and the numbers read straight out of the report files.

**Documented results** were produced on the owner's machine with Docker and live SIE calls and are recorded in the report files: the agent runs, the strengthened replays and the safety demonstration. Their integrity can be checked offline; rerunning them needs Docker, and rerunning the agent needs SIE credit.

**Untested claims** are statements nobody has measured. The main one is any general effect of SIE retrieval: each retrieval comparison here is a single run per condition.

**Unconfirmed organizer requirements** are details the brief does not settle, such as the demo video's length and the deck's file format.

## Release result at a glance

- There are **three distinct public SQLGlot defects with real autonomous source repairs** in the saved evidence: #8541, #8946 and #8315.
- **Two repairs used SIE reranking:** #8541 and #8946. Their saved patches passed strengthened verification and the selected upstream regressions.
- **The third verified repair, #8315, used no retrieval.** Its strengthened hidden probes passed. Its 13-test upstream selection had 11 actual passes and two explicitly justified PostgreSQL assertion exceptions; those exceptions are not counted as passes.
- A later #8315 SIE-rerank attempt remains **unresolved and rejected**. Although its eight independent queries passed, its patch caused one unjustified Snowflake regression: `test_sqlite [snowflake -> MIN(x, y, z)]`. The two PostgreSQL exceptions remain separately identified.
- The exact-diff human-approval demonstration passed on the user's Docker Desktop. The unapproved apply was refused, the approved diff hash was rechecked, Docker verification passed 58/58, and the patch was applied only to a disposable checkout.
- Main commit `73821fd` passed local and GitHub CI tests. See the [release status](inferathon-status.md) for the exact counts.

These are recorded engineering outcomes, not a claim that the later #8315 reranked repair succeeded. All retrieval performance comparisons are single-run observations (`n=1` per condition), not statistically established causal improvements.

## Repository, revision and evaluator

| Item | Recorded value | Evidence |
| --- | --- | --- |
| Source repository | [tobymao/sqlglot](https://github.com/tobymao/sqlglot), MIT license | Baseline report and case files |
| Pinned source revision | `2e86ded7d0f6474e9041882058358616fb911464` (v30.18.0) | [Baseline report](../benchmarks/phase2-repository-baselines.json) |
| Repository size at pinned revision | 138,932 lines of Python across 253 tracked Python files | Recounted from the pinned Git tree; methodology and status in [case methodology](phase2-cases-and-methodology.md) |
| Baseline evaluator image | `sha256:0c0a3f15c387a68179edabcc6058563257be5aceaad2af314ed78fcd8dd3ff52` | Baseline JSON, repeated for all three cases |
| Safety-demo evaluator image | `sha256:fed3bb9a37ff34366c205123ec8a3f100fbf183debf97394a63c058d5482f599` | [Approval report](../benchmarks/safety-demo-20261203-184950/approved-apply.json) |
| Pinned case definitions | [#8541](../cases/repository/sqlglot-8541.json), [#8315](../cases/repository/sqlglot-8315.json), [#8946](../cases/repository/sqlglot-8946.json) | Each definition locks repository, revision, allowed read/edit paths and regression modules |

The baseline report is a reproduction of the defects, not an autonomous repair result. Its historical `competition_qualified: false` fields predate the later live SIE repair runs; do not cite it as the count of verified repairs.

## Case ledger

| Issue and defect | Original failure | Verified repair(s) and current status |
| --- | --- | --- |
| [#8541](https://github.com/tobymao/sqlglot/issues/8541): SQLite multi-argument scalar `MAX/MIN` translated as DuckDB aggregate/top-N behavior | [Baseline](../benchmarks/phase2-repository-baselines.json): independent typed results differ for both MAX and MIN; pinned upstream suite 58/58 passes and does not itself catch the hidden behavioral defect. | **Verified with SIE reranking** and **verified without retrieval**. Strengthened replays passed independent probes and 58/58 regressions for both. Live originals: [rerank trace](../benchmarks/20261202-234103-sqlglot-8541-deepseek-sie_rerank.json), [no-retrieval trace](../benchmarks/20261202-235531-sqlglot-8541-deepseek-none.json). Current checks: [rerank](../benchmarks/20261203-113141-reverify-20261202-234103-sqlglot-8541-deepseek-sie_rerank.json), [no retrieval](../benchmarks/20261203-113141-reverify-20261202-235531-sqlglot-8541-deepseek-none.json). Canonical patches: [rerank diff](../benchmarks/20261202-234103-sqlglot-8541-deepseek-sie_rerank.diff), [no-retrieval diff](../benchmarks/20261202-235531-sqlglot-8541-deepseek-none.diff). |
| [#8946](https://github.com/tobymao/sqlglot/issues/8946): typed integer division loses a zero-divisor `NULLIF` guard | [Baseline](../benchmarks/phase2-repository-baselines.json): target execution raises `ConversionException`; pinned upstream suite 51/51 passes but misses the issue-derived execution probe. | **Verified with SIE reranking** and **verified without retrieval**. Strengthened replays passed independent probes and 51/51 regressions for both. Provenance limitation: pinned commit predates the issue, and the issue does not identify that exact SHA as the reporter's revision. Merged [upstream PR #8950](https://github.com/tobymao/sqlglot/pull/8950) addresses the same defect. Live originals: [rerank trace](../benchmarks/20261202-235135-sqlglot-8946-deepseek-sie_rerank.json), [no-retrieval trace](../benchmarks/20261203-004109-sqlglot-8946-deepseek-none.json). Current checks: [rerank](../benchmarks/20261203-113141-reverify-20261202-235135-sqlglot-8946-deepseek-sie_rerank.json), [no retrieval](../benchmarks/20261203-113141-reverify-20261203-004109-sqlglot-8946-deepseek-none.json). Canonical patches: [rerank diff](../benchmarks/20261202-235135-sqlglot-8946-deepseek-sie_rerank.diff), [no-retrieval diff](../benchmarks/20261203-004109-sqlglot-8946-deepseek-none.diff). |
| [#8315](https://github.com/tobymao/sqlglot/issues/8315): DuckDB/Postgres `GREATEST/LEAST` ignore NULLs while SQLite scalar `MAX/MIN` propagates NULL | [Baseline](../benchmarks/phase2-repository-baselines.json): issue-derived NULL-mask outputs differ for both functions. | **Verified without retrieval only.** Strengthened replay passed independent probes; upstream selection had 11 actual passes, 2 justified PostgreSQL exceptions, and 0 other failures. See [current verification](../benchmarks/20261203-113141-reverify-20261203-005117-sqlglot-8315-deepseek-none.json) and [canonical patch diff](../benchmarks/20261203-005117-sqlglot-8315-deepseek-none.diff). The two exact exceptions are `tests.dialects.test_sqlite.TestSQLite.test_sqlite [postgres -> SELECT MAX(a, b) FROM t]` and `... [postgres -> SELECT MIN(a, b) FROM t]`; merged [upstream PR #8320](https://github.com/tobymao/sqlglot/pull/8320) rewrote those assertions. The reranked case remains unresolved; the [latest report](../benchmarks/20261203-155750-final-sqlglot-8315-deepseek-sie_rerank.json) and [rejected diff](../benchmarks/20261203-155750-final-sqlglot-8315-deepseek-sie_rerank.diff) preserve the independent-query pass and unjustified Snowflake failure. |

### Regression accounting

The two PostgreSQL assertions above are the only justified exceptions. They are excluded from pass counts. The #8315 no-retrieval strengthened replay therefore has 11 passes, two exceptions and zero unjustified failures. The latest #8315 rerank run has the same two exceptions **plus one unjustified Snowflake failure**, so it is not a repair. No test was silently relabeled as passing.

## Reasoner, retrieval and benchmark evidence

**Primary model:** `deepseek-ai/DeepSeek-V4.1-Flash-1017` via Superlinked SIE Relay. Saved run settings: provider `sie`, reasoning effort `provider_default`, request timeout 300 seconds, maximum response 32,768 tokens, provider sampling. The retrieval path uses BGE-M3 (`BAAI/bge-m3`) embeddings and Qwen3-Reranker-0.6B for `sie_rerank`. No additional provider or paid experiment is part of this release candidate.

| Case/condition | Verified outcome | Wall seconds | Model calls | Input/output tokens | Observed SIE credits |
| --- | --- | ---: | ---: | ---: | ---: |
| #8541 SIE rerank | strengthened verification; 58/58 regressions | 212.5 | 16 | 178,964 / 32,573 | 9,863 |
| #8541 no retrieval | strengthened verification; 58/58 | 276.1 | 17 | 103,504 / 56,247 | 9,864 |
| #8946 SIE rerank | strengthened verification; 51/51 | 115.5 | 5 | 44,945 / 17,670 | 3,559 |
| #8946 no retrieval | strengthened verification; 51/51 | 362.5 | 21 | 110,500 / 75,396 | 12,373 |
| #8315 no retrieval | strengthened probes passed; 11 passes + 2 exceptions | 535.3 | 24 | 153,828 / 115,298 | 18,462 |
| #8315 latest SIE rerank | unresolved; one unjustified Snowflake failure; 8/8 queries passed | 900.0 (the full wall budget; model time 862.8) | 24 | 420,704 / 153,395 observed, incomplete final usage | 35,920 observed, incomplete |

Each retrieval/no-retrieval condition is one observed run. The comparison suggested less time and fewer calls for reranking in these samples, but **does not demonstrate causality or general SIE performance gains**. Credits are provider credits and are not converted to USD. Full trace/event data and earlier unsuccessful model trials are retained in [SIE results](superlinked-reasoning-results.md) and the [`benchmarks/`](../benchmarks/) folder.

## Safety, exact approval and audit

| Evidence | Result |
| --- | --- |
| Offline restricted tool/destructive action | Unadvertised `shell` refused as `unknown_action`; action history hash chain valid. |
| Offline unapproved source edit | Refused as `explicit_human_approval_required`; before/after target fingerprints match. |
| Live no-approval apply | Blocked; no patch applied. |
| Exact human approval | Approved/rechecked diff SHA-256 both `8bc290d5ce31bc6abbd5510a8f935d75691c6fa9b5a6e85304898f51ab26d4aa`. |
| Independent Docker re-verification | Passed 58/58, network disabled, evaluator image `sha256:fed3bb9a37ff34366c205123ec8a3f100fbf183debf97394a63c058d5482f599`. |
| Application boundary | Only disposable checkout modified; shared branch committed=false and pushed=false. |

All reports are under [the safety-demo evidence directory](../benchmarks/safety-demo-20261203-184950/). The offline scripted refusal evidence is deliberately distinguished from the user's actual Docker approval and re-verification run.

Two publication edits were made after recording, both in PR #16. In `summary.json`, machine-specific absolute Windows paths were replaced with repository-relative ones; the status, diff hashes and Docker events are unchanged, the file records this in its `paths_note` field, and the original is in history at the tested commit. Ten replay `.diff` files were removed because each was byte-for-byte the patch already saved with the original run; no report refers to them.

## Release tests and CI

- Release base commit: `73821fd66738382c197d2869156bb4104435bf47b1e80fe0da067ae453158833`.
- Local full suite on that commit: **254 passed, 1 skipped**, pytest-reported 125.82 seconds and measured wall time 128.29 seconds. The skip is the Windows symlink-privilege test.
- GitHub Actions [run #101](https://github.com/masthan85/migrationproof/actions/runs/47180634324) on the same main commit: the run page shows a successful push build of `73821fd` on `main`; its log reports **255 passed in 43.19 seconds**, no skips or failures. The tagged commit changed documentation and evidence only; a CI result for the tag itself was not confirmed during this review.
- CI uses Python 3.12 and checks out the exact pull-request/main revision before testing.

## Exact reproduction commands

Run PowerShell from the repository root. These commands read saved artifacts and do not invoke a reasoning model or spend SIE credits:

```powershell
git rev-parse HEAD
$baseline = Get-Content .\benchmarks\phase2-repository-baselines.json -Raw | ConvertFrom-Json
$baseline.cases | Select-Object case,revision,image,seconds,baseline | Format-List

$cases = @(
  'benchmarks/20261203-113141-reverify-20261202-234103-sqlglot-8541-deepseek-sie_rerank.json',
  'benchmarks/20261203-113141-reverify-20261202-235135-sqlglot-8946-deepseek-sie_rerank.json',
  'benchmarks/20261203-113141-reverify-20261203-005117-sqlglot-8315-deepseek-none.json',
  'benchmarks/20261203-155750-final-sqlglot-8315-deepseek-sie_rerank.json'
)
foreach ($path in $cases) {
  $r = Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
  [pscustomobject]@{ Path=$path; Status=$r.status; Case=$r.case; Revision=$r.revision; Verification=$r.verification } | Format-List
}

$safety = Get-Content .\benchmarks\safety-demo-20261203-184950\summary.json -Raw | ConvertFrom-Json
$safety | Select-Object status,reviewed_diff_sha256,rechecked_diff_sha256,independent_verification_passed,committed,pushed | Format-List
python -m pytest -q
```

The full source repair executions were already performed and are represented by the immutable agent reports and diffs above. Rerunning live reasoning is neither necessary nor authorized by this release-preparation task.

## Official requirement compliance and remaining actions

| Requirement | Status | Evidence / remaining work |
| --- | --- | --- |
| Real public repository with at least 50,000 source lines, issue history and CI | **Met for the selected source.** 138,932 Python lines / 253 files at the pinned revision; three issue pages and merged upstream fixes linked above. | SQLGlot is one repository with three distinct issue-based defects. |
| SIE used for engineering work; retrieval optional | **Met.** Two strengthened-verifier-confirmed SIE-reranked repairs. | Do not claim the third reranked repair; #8315 SIE-rerank remains unresolved. |
| Search/read/edit/test tools and a patch | **Met.** Three genuine agent-generated repairs and trace reports are linked above. | Distinct from historical snapshot replay. |
| Independent verifier and regression evidence | **Met with explicit exceptions/failure.** | Two exact PostgreSQL exceptions; one separate Snowflake failure for latest #8315 rerank. |
| Restricted tools, blocked destructive actions, exact human approval and audit | **Met in offline tests and live Docker demonstration.** | Offline scripted control is not represented as the live approval run. |
| Three source defects and measured comparison | **Evidence complete; presentation remains.** | Measurements are single-run observations; video still needs recording. |
| Public project, accepted license, required README structure and republication wording | **Met.** | Owner-authorized wording is in README. |
| Final release validation | **Met on main commit 73821fd.** | Local 254/1 skip and CI 255/0 are recorded above. |
| Competition brief and submission form | **Brief confirmed; form not yet published.** | The official Track 2 text was retrieved on 3 December and matches the rows above. The organizer's announcement, relayed by the repository owner, says the Luma form will ask for the GitHub repository link, a demo video and a pitch deck, plus team name, team leader's name and email, by 7 December; five teams per track qualify for the final on 20 December, after a mentoring and evaluation round on 12 December. Video length and deck format were not specified. |

### Final submission checklist

- [x] Three pinned failure reproductions and source provenance indexed.
- [x] Three autonomous repairs distinguished from two retrieval-assisted repairs and failed reranked #8315 attempt.
- [x] Verification counts, two PostgreSQL exceptions and the Snowflake failure stated separately.
- [x] SIE traces, models, settings, tokens, latency, credits, evaluator image digests and sample limitations indexed.
- [x] Offline safety evidence distinguished from the actual Docker approval demonstration.
- [x] Main commit, full local suite and latest main CI recorded.
- [x] Official Track 2 brief retrieved and rechecked on 3 December.
- [x] Offline evidence check added: `python -m migrationproof.evidence` recomputes every saved audit hash chain and matches each saved diff to its report.
- [ ] Pitch deck finished and exported for the submission form.
- [ ] Demonstration video recorded from actual reports, keeping at least one failed attempt.
- [ ] Repository link, video and deck submitted on the Luma form by 7 December 2026.

**Release tag:** `v0.1.0-rc.1` was published on 3 December at `8655b5b`. Leave it where it is. Ship later fixes under a new tag, such as `v0.1.0-rc.2`, so the submitted link can name an exact release.
