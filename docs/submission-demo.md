# Infer-a-thon demonstration and submission checklist

## Architecture overview

```mermaid
flowchart LR
  A[Issue and pinned source] --> B[Restricted repository tools]
  B --> C[DeepSeek-V4.1-Flash via SIE Relay]
  B --> D[BGE-M3 retrieval shortlist]
  D --> E[Qwen reranker]
  C --> F[Isolated candidate patch]
  F --> G[Offline Docker evaluator]
  G --> H[Private cross-dialect probes]
  G --> I[Original upstream regressions]
  H --> J[Aggregate result only to model]
  I --> J
  H --> K[Detailed evidence report]
  I --> K
  F --> L[Exact diff human review]
  L --> M[Independent patch re-verification]
```

The model cannot read the evaluator probes, hidden fixtures or individual
regression assertions. Its tool set is deterministic and restricted to approved
files. Candidate source edits run in an isolated checkout, with no repository
network access in the evaluator. A patch is not accepted because the model claims
success; the independent verification result controls the outcome.

## Three-case demonstration order

1. **#8541, SQLite to DuckDB scalar extrema.** Show the pinned failing baseline,
   the two historical DeepSeek source-repair reports, the generated diff, and the
   current verifier's argument counts and NULL matrix. Both user-run saved patches
   now pass the strengthened probes and 58/58 upstream tests; show those current reports.
2. **#8946, typed integer division.** Show the pinned baseline's dropped zero guard,
   the historical repairs, and tests for NULL, zero denominators, negative operands
   and integer truncation. The user-run strengthened replay verified both #8946
   patches with 51/51 upstream tests. The issue and merged upstream #8950 directly
   document and fix the same defect; see the [status report](inferathon-status.md).
3. **#8315, `GREATEST`/`LEAST` NULL semantics.** Show the no-retrieval successful
   patch with 11 of 13 regression assertions passing, 0 other failures, and two
   exact superseded upstream assertion exceptions (not counted as passes). Show
   the old rerank patch rejected by the strengthened probes and the latest
   rerank run's one unjustified Snowflake regression failure. Do not present that
   patch as accepted; a third successful rerank repair is optional for submission.

For each case, display revision, original reproduction, agent action trace, exact
patch, private-verifier aggregate result, upstream regression outcome, SIE usage,
and human approval. Keep failed trials visible; do not splice them out of the story.

## Presentation content outline

1. **Business and engineering problem:** SQL translations can compile yet silently change row shape, NULL semantics or divide-by-zero behavior.
2. **Limits of existing tools:** syntax-only migration misses behavior; a coding assistant's patch claim is not independent proof.
3. **MigrationProof architecture:** pinned public repo, restricted agent tools, isolated candidate checkout and separate Docker verifier.
4. **Superlinked SIE:** DeepSeek-V4.1-Flash reasoning; BGE-M3 embeddings; Qwen reranking. Retrieval is optional and was not used for every case.
5. **Three real cases:** #8541 and #8946 with SIE reranking; #8315 with no retrieval. Distinguish three defects from multiple condition-specific repair reports.
6. **Independent verification:** hidden arities/NULL masks and upstream regressions; show #8315's false-positive rejection.
7. **Measured results:** latency, model calls, tokens and credits, with `n=1` per condition and no causal claim.
8. **Security and approval:** refused unapproved apply; exact diff SHA approval; network-isolated Docker verification; disposable checkout and audit evidence.
9. **Limits and future work:** #8315 SIE rerank unresolved after a Snowflake regression; two explicit PostgreSQL exceptions; no repeated benchmark.
10. **Conclusion:** three repaired defects, two retrieval-assisted, verifier-controlled acceptance and reproducible evidence.

## Exact five-minute demonstration runbook

Run PowerShell from the repository root. These commands inspect saved reports only; they do not call SIE, require API credentials, or apply a patch.

### 0:00–0:30 — Opening and release identity

**Screen:** README header, release commit and evidence manifest.

```powershell
git describe --tags
python -m migrationproof.evidence | Select-Object -Last 1
Get-Content README.md -TotalCount 18
Get-Content docs/submission-evidence-manifest.md -TotalCount 35
```

**Narration:** “MigrationProof repairs real cross-database SQL behavior defects in pinned public source, then checks each patch independently before approval.”

**Expected:** the checkout is at or after release tag `v0.1.0-rc.1` (`8655b5b`); README shows Workflow, Input, Action and Proof.

### 0:30–1:00 — Problem and baseline reproductions

**Screen:** baseline JSON for the three cases.

```powershell
$baseline = Get-Content .\benchmarks\phase2-repository-baselines.json -Raw | ConvertFrom-Json
$baseline.cases | Select-Object case,revision,image,seconds,@{Name='Failure';Expression={$_.baseline.diagnostic}} | Format-Table
```

**Narration:** “The three failures reproduce at one pinned SQLGlot revision. Upstream tests alone did not expose every semantic defect, so the evaluator compares source and target behavior.”

**Expected:** identical pinned revision, baseline image digest and typed-result or target-execution failures.

### 1:00–1:35 — Architecture and SIE retrieval

**Screen:** architecture diagram in this file and one original SIE trace.

```powershell
$r = Get-Content .\benchmarks\20261202-234103-sqlglot-8541-deepseek-sie_rerank.json -Raw | ConvertFrom-Json
[pscustomobject]@{Model=$r.model; Provider=$r.model_settings.provider; Calls=$r.metrics.model_calls; RetrievalCalls=$r.metrics.retrieval_provider_calls; Credits=$r.metrics.observed_sie_credits} | Format-List
```

**Narration:** “The primary run uses DeepSeek through SIE. BGE-M3 builds a retrieval shortlist and Qwen reranks it. The agent can edit only allowlisted files; hidden verifier details stay private.”

**Expected:** model `deepseek-ai/DeepSeek-V4.1-Flash-1017`, SIE provider, and nonzero model and retrieval call counts.

### 1:35–2:45 — Three cases and verification

**Screen:** strengthened-verifier reports and a small section of the #8541 diff.

```powershell
$reports = @(
  'benchmarks/20261203-113141-reverify-20261202-234103-sqlglot-8541-deepseek-sie_rerank.json',
  'benchmarks/20261203-113141-reverify-20261202-235135-sqlglot-8946-deepseek-sie_rerank.json',
  'benchmarks/20261203-113141-reverify-20261203-005117-sqlglot-8315-deepseek-none.json'
)
foreach ($path in $reports) {
  $r = Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
  [pscustomobject]@{Case=$r.case; Status=$r.status; Independent=$r.verification.independent_passed; RegressionPassed=$r.verification.regression_passed; RegressionTotal=$r.verification.regression_total; Exceptions=($r.verification.regression_exceptions -join '; ')} | Format-List
}
Get-Content .\benchmarks\20261202-234103-sqlglot-8541-deepseek-sie_rerank.diff -TotalCount 24
```

**Narration:** “#8541 and #8946 are the two retrieval-assisted repairs. #8315's verified repair used no retrieval. Its 13 selected assertions mean 11 passes and two exact PostgreSQL exceptions; the exceptions are not counted as passes.”

**Expected:** #8541 `verified_repair`, 58/58; #8946 `verified_repair`, 51/51; #8315 `verified_repair`, hidden probes passed, 11 actual regression passes and two exceptions.

### 2:45–3:35 — False-positive rejection and measurements

**Screen:** latest #8315 rerank failure and recorded benchmark table.

```powershell
$bad = Get-Content .\benchmarks\20261203-155750-final-sqlglot-8315-deepseek-sie_rerank.json -Raw | ConvertFrom-Json
[pscustomobject]@{Status=$bad.status; Error=$bad.error; ModelCalls=$bad.metrics.model_calls; PatchAttempts=$bad.attempts; IndependentPassed=$bad.verification.independent_passed; CreditsObserved=$bad.metrics.observed_sie_credits; CreditsComplete=$bad.metrics.credits_complete} | Format-List
Get-Content docs\superlinked-reasoning-results.md -TotalCount 29
```

**Narration:** “The later reranked #8315 candidate passed its independent query set but changed Snowflake semantics, so it was rejected. The two PostgreSQL exceptions are separate. Each retrieval comparison is one run; this is not causal or statistical evidence.”

**Expected:** unresolved; 24 model calls; 900 seconds, the full budget; one patch attempt; incomplete final credit/token usage; one unjustified Snowflake failure.

### 3:35–4:30 — Human approval and safety

**Screen:** actual Docker demo summary, refused apply and approved verification report.

```powershell
$s = Get-Content .\benchmarks\safety-demo-20261203-184950\summary.json -Raw | ConvertFrom-Json
$a = Get-Content .\benchmarks\safety-demo-20261203-184950\approved-apply.json -Raw | ConvertFrom-Json
$u = Get-Content .\benchmarks\safety-demo-20261203-184950\unapproved-apply.json -Raw | ConvertFrom-Json
[pscustomobject]@{Demo=$s.status; Unapproved=$u.status; Approved=$a.status; ApprovedDiff=$s.reviewed_diff_sha256; RecheckedDiff=$s.rechecked_diff_sha256; Independent=$a.verification.independent_passed; Regression="$($a.verification.regression_passed)/$($a.verification.regression_total)"; SharedCommit=$s.committed; SharedPush=$s.pushed} | Format-List
```

**Narration:** “An apply without approval was blocked. The user approved this exact diff; Docker rechecked that hash and passed 58 of 58 tests before changing only a disposable checkout. Offline scripted refusal and audit evidence are distinct from this live demonstration.”

**Expected:** `safety_demo_passed`; unapproved `blocked`; approved `applied_with_human_approval`; matching hashes; 58/58; shared commit/push both false.

### 4:30–5:00 — Release and conclusion

**Screen:** main CI run and the final manifest checklist.

```powershell
Get-Content docs\inferathon-status.md | Select-String -Pattern 'run #101|254 passed|255 passed'
Get-Content docs\submission-evidence-manifest.md -Tail 28
```

**Narration:** “GitHub CI passed 255 tests on the commit the release was cut from, and the local run had one symlink-privilege skip. Anyone can recheck every saved report's audit chain offline with one command. Three defects have verified repairs; two used retrieval; the optional #8315 reranked repair is unresolved and remains explicitly rejected.”

**Expected:** CI run #101, 255 passed/no skips; local 254 passed/1 skipped; video and final upload remain submission actions.

## Submission checklist

- [x] Full official Track 2 criteria compared to the recorded evidence in [the status map](inferathon-status.md).
- [x] Five condition-specific successful source repair reports cover three
  distinct defects; the known #8315 rerank false positive was rejected and retained.
- [x] #8315 strengthened no-retrieval replay and the later failed SIE-rerank run
  are both retained; superseded assertions are separated from the Snowflake failure.
- [x] Baseline reproductions, report JSON, diff files, source revisions, evaluator
  image digests and exact commands are indexed in [the manifest](submission-evidence-manifest.md).
- [x] Main full pytest suite and GitHub CI passed;
  [run #101](https://github.com/masthan85/migrationproof/actions/runs/47180634324)
  passed 255 tests with no skips or failures.
- [x] Offline restricted-tool refusal, destructive-action prevention, hash-chained
  audit event and unapproved-edit refusal demonstrated in the saved evidence.
- [x] User ran `scripts/run-safety-demo.ps1`: exact-diff approval, Docker
  independent re-verification (58/58), and application to a disposable checkout
  are recorded under `benchmarks/safety-demo-20261203-184950/`.
- [x] README republication permission authorized by the repository owner; exact
  wording required by the official brief is included in README.md.
- [x] SIE usage, model calls, tokens, latency and credits shown with sample sizes
  and limits.
- [ ] Pitch deck finished and exported for the Luma form.
- [ ] Video uses actual run outputs only and preserves at least one failed attempt.
- [ ] Repository link, video and deck submitted by 7 December 2026.

## Recorded SIE comparison (single observations)

Historical successful pairs: #8541 rerank/no retrieval were 212.5/276.1 seconds,
16/17 model calls, 9,863/9,864 observed credits; #8946 were 115.5/362.5 seconds,
5/21 model calls, 3,559/12,373 credits. Each condition has `n=1`. The runs differed
in token mix, and the 8315 rerank history includes failures. Do not present the
differences as a causal or general performance claim. Full details are in
[superlinked-reasoning-results.md](superlinked-reasoning-results.md).
