# Repair results with reasoning on Superlinked SIE

Reasoning: DeepSeek-V4.1-Flash (`deepseek-ai/DeepSeek-V4.1-Flash-1017`) served through SIE Relay. Retrieval, where used: SIE embeddings (BAAI/bge-m3) and reranking (Qwen3-Reranker-0.6B). Verification: the issue-derived probes compare typed results between the source and target engines in an offline Docker evaluator, and the unchanged upstream regression modules must pass. For sqlglot-8315, the two assertions that upstream itself rewrote in PR #8320 may fail. All cases are pinned at SQLGlot revision 2e86ded. Reports are in `benchmarks/superlinked-reasoning/`.

| Case | Retrieval | Report | Verdict when run | Under the current probes | Time | Model calls | SIE credits |
| --- | --- | --- | --- | --- | --- | --- | --- |
| sqlglot-8541 | SIE rerank | 20261202-234103 | verified, regression 58/58 | verified | 212 s | 16 | 9,863 |
| sqlglot-8541 | none | 20261202-235531 | verified, regression 58/58 | verified | 276 s | 17 | 9,864 |
| sqlglot-8946 | SIE rerank | 20261202-235135 | verified, regression 51/51 | verified | 115 s | 5 | 3,559 |
| sqlglot-8946 | none | 20261203-004109 | verified, regression 51/51 | verified | 362 s | 21 | 12,373 |
| sqlglot-8315 | SIE rerank | 20261202-234723 | unresolved: patch tool refused the patch (tool bug, since fixed) | not applicable | 243 s | 10 | 10,000 |
| sqlglot-8315 | SIE rerank | 20261203-000538 | rejected: patches broke a Snowflake regression case | not applicable | 925 s | 22 | 38,584 |
| sqlglot-8315 | none | 20261203-002112 | rejected: wrong patch, then a reply cut off at the output limit | not applicable | 1,115 s | 28 | 33,842 |
| sqlglot-8315 | SIE rerank | 20261203-004805 | verified, regression 13/13 | rejected: three-argument probes fail | 166 s | 9 | 6,985 |
| sqlglot-8315 | none | 20261203-005117 | verified, regression 13/13 | verified | 535 s | 24 | 18,462 |
| sqlglot-8315 | SIE rerank | 20261203-074423 | rejected: probes passed, Snowflake regression case failed | rejected | 448 s | 14 | 16,205 |

One SIE credit is about $0.00001, so a run cost 4 to 39 cents. The column "Under the current probes" re-runs each stored patch through the evaluator's own steps (probe.py, the regression modules and the typed comparison), locally rather than in Docker.

Each case has at least one verified repair that is also correct on cases beyond the probes, checked against real DuckDB and SQLite. The sqlglot-8315 fix without retrieval uses the expression's `ignore_nulls` flag, as the upstream fix does. The sqlglot-8541 fix changes DuckDB output, whereas upstream changed SQLite parsing: it is correct for the case but narrower. Both sqlglot-8946 fixes are correct, including for mixed-sign operands and zero divisors.

## What the verifier caught, and what it missed

- Three sqlglot-8315 runs produced patches that made SQLite's MIN and MAX ignore NULLs for every source dialect. They passed the issue's probes, but the unchanged upstream test `snowflake -> MIN(x, y, z)` rejected them: Snowflake's LEAST returns NULL when any argument is NULL.
- One sqlglot-8315 patch (20261203-004805) special-cased two arguments and was accepted. Checked against real engines, three-argument DuckDB input stayed wrong (4 of 8 rows) and two-argument Snowflake input became wrong (2 of 8 rows). The probes then used two arguments only. They now also probe three arguments, and this patch is rejected.
- Naming the failing test cases in the verifier's feedback helped one run find the principled fix, but it let another fit its patch to the visible tests. The probe queries also reach the model after a failed patch. Hidden probes, reported only as pass or fail, are the next step.

## Comparison: GLM-5.3-Flash through SIE Relay

With SIE's recommended settings (32,768 output tokens, temperature 1.0), sqlglot-8541 without retrieval (20261202-171152) produced seven valid tool calls at 30 to 214 seconds and up to 32,000 private reasoning tokens per step. A model call then ran 1,782 seconds and the run ended without a patch. The agent now enforces a hard limit on every model call.
