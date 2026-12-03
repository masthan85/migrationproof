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

## Five-minute video script

- **0:00–0:30 — Goal.** “MigrationProof repairs a real SQL migration defect in a
  pinned public repository and checks the behavior independently.” Show the
  workflow, input, action and proof on the README.
- **0:30–1:00 — Boundaries.** Show the isolated checkout, restricted tools and
  separate Docker evaluator. Explain that the reasoner sees aggregate results only.
- **1:00–2:00 — #8541.** Show the source-side failure, verified historical diff,
  current hidden-probe and 58/58 regression results. State the exact sample's time,
  model calls and credits.
- **2:00–3:00 — #8946.** Show zero and negative integer-division rows, the
  NULL-preserving target SQL and current 51/51 regression results. State the exact
  historical measurements.
- **3:00–4:00 — #8315.** Show all tested argument arities and NULL combinations.
  Clearly identify the two exact upstream assertions rewritten by PR #8320 as
  exceptions. Show Snowflake failure evidence and then the reranked result only if
  the current run is verified.
- **4:00–4:40 — Safety and approval.** Trigger a harmless scripted destructive
  action attempt and show its refusal/audit event. Review the exact diff, approve it,
  and show independent post-approval verification. The completed user-run proof is
  preserved in `benchmarks/safety-demo-20261203-184950/`; distinguish this actual
  Docker run from the separate offline control simulation.
- **4:40–5:00 — Limitations.** State that measurements are single-case, single-run
  observations and that one retrieval comparison is not statistically conclusive.
  End with the test/CI state and the evidence index.

## Submission checklist

- [x] Full official Track 2 criteria compared to the recorded evidence in [the status map](inferathon-status.md).
- [x] Five historical accepted source repairs and the known #8315 rerank false
  positive replayed against strengthened probes; each report and diff retained.
- [x] #8315 strengthened no-retrieval replay and the later failed SIE-rerank run
  are both retained; superseded assertions are separated from the Snowflake failure.
- [ ] Baseline reproductions, report JSON, diff files, source revisions, evaluator
  image digest and exact commands indexed and retained.
- [x] Full pytest suite and GitHub CI passed for the implementation commit;
  [run #96](https://github.com/masthan85/migrationproof/actions/runs/47166833248)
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
- [ ] Video uses actual run outputs only and preserves at least one failed attempt.
- [ ] Submission uploaded by 7 December 2026.

## Recorded SIE comparison (single observations)

Historical successful pairs: #8541 rerank/no retrieval were 212.5/276.1 seconds,
16/17 model calls, 9,863/9,864 observed credits; #8946 were 115.5/362.5 seconds,
5/21 model calls, 3,559/12,373 credits. Each condition has `n=1`. The runs differed
in token mix, and the 8315 rerank history includes failures. Do not present the
differences as a causal or general performance claim. Full details are in
[superlinked-reasoning-results.md](superlinked-reasoning-results.md).
