# Case provenance, qualification and benchmark methodology

Three public SQLGlot defects are registered in `cases/repository/`, all pinned to
MIT-licensed revision `2e86ded7d0f6474e9041882058358616fb911464` (v30.18.0).
Full-checkout baselines reproduced the defect behavior; see
[`benchmarks/phase2-repository-baselines.json`](../benchmarks/phase2-repository-baselines.json).
Historical generated-SQL snapshot replays are not counted as autonomous source
repairs.

- [#8541](https://github.com/tobymao/sqlglot/issues/8541): SQLite scalar
  multi-argument `MAX`/`MIN` changes shape or NULL behavior when emitted for DuckDB.
- [#8315](https://github.com/tobymao/sqlglot/issues/8315): DuckDB/Postgres
  `GREATEST`/`LEAST` ignore NULL arguments, while SQLite multi-argument `MAX`/`MIN`
  returns NULL if any input is NULL. The exact two Postgres assertions later
  rewritten by merged [PR #8320](https://github.com/tobymao/sqlglot/pull/8320) are
  tracked as explicit exceptions, never counted as passing tests.
- [#8946](https://github.com/tobymao/sqlglot/issues/8946): typed integer division
  loses the zero-divisor `NULLIF` guard. Pinned commit
  `2e86ded7d0f6474e9041882058358616fb911464` is dated 3 September 2026, before the
  issue was filed on 9 November. The local full-checkout baseline reproduces the
  same typed SQLite-to-DuckDB behavior. The issue page does not name this exact SHA
  as its original revision, so we make no claim that the reporter used this commit.
  Merged [PR #8950](https://github.com/tobymao/sqlglot/pull/8950) fixed the defect
  and added DuckDB, Snowflake and BigQuery coverage.

All three cases have historical autonomous DeepSeek source-patch reports. #8541
and #8946 each have successful rerank and no-retrieval runs with recorded independent
checks and upstream test totals (58/58 and 51/51). #8315 no-retrieval recorded a
source diff and 13/13 tests under the verifier then in use. These are successful
historical outcomes, not automatically results under the stronger verifier added
after the false-positive rerank patch. The current evidence and blockers are in
[`inferathon-status.md`](inferathon-status.md). Preserve the unsuccessful and
false-positive reports as well.

## Hidden verification

The evaluator resides outside the model-readable checkout. It generates private
probe SQL at runtime and executes source and candidate translations independently.
The current hidden suite covers scalar extrema at argument counts 2–5, all 32 NULL
masks over five columns, duplicate rows, ties, zero and mixed signs. Division probes
include reversed operands and a sum expression with NULL/zero/negative rows. The
model receives only aggregate statuses and safe diagnostics; detailed SQL, schemas,
fixture values and individual regression assertions remain in the human report.
Offline tests verify these protections. User-run Docker replays verified both #8541
and #8946 patches and the #8315 no-retrieval patch. The old #8315 rerank false
positive was rejected by the strengthened probes. The latest #8315 SIE-rerank run
passed all eight independent queries but failed one unrelated Snowflake SQL
generation regression; the patch remains unaccepted. A third successful reranked
repair is desirable but is not required for the competition release.

## Upstream regression accounting

The verifier reports suite status, total tests run, exact failing assertion names,
unjustified failure count and explicit superseded assertions independently. It never
increments the pass count for superseded failures. Only the two exact Postgres
assertions rewritten by PR #8320 can be treated as justified exceptions, and only
when no other upstream failure exists. Snowflake failures and all other assertions
remain failures. `regression_passed` is null whenever the suite did not fully pass.

## Controlled measurements

`evaluation.compare` creates fresh state per case, condition and repeat, and rejects
changed inputs, model identities, tools or retrieval modes. Reports preserve runtime,
model calls, tokens, usage/credits, retrieval events and verifier outcome. Missing
metrics stay null. Failed and blocked conditions remain visible.

Recorded DeepSeek pairs are single observations (`n=1` per condition). Reranking was
associated with lower time, fewer calls and credits for #8946 and a small time/call
difference with essentially equal credits for #8541. The samples do not establish
causality or general SIE benefit. Detailed values are in
[`superlinked-reasoning-results.md`](superlinked-reasoning-results.md).

The official [Infer-a-Thon problem statement](https://docs.google.com/document/d/1WWQrRUKV_aTIXQmEFK6JAyJlaMu_EO0FhKWhgwlS-L8/edit?tab=t.0)
has been reviewed; its Track 2 criteria are mapped in
[`inferathon-status.md`](inferathon-status.md). PR #15 is merged at `73821fd`;
the safety/approval demonstration and main-branch CI passed. Final release work is
review of the release-candidate documentation PR, presentation preparation and
submission. The repository-owner-authorized republication sentence is in README.
A third SIE-reranked repair for #8315 remains optional.
