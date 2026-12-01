# Case provenance, qualification and benchmark interpretation

Three public engineering defect **candidates** are registered in
`cases/repository/`. All use SQLGlot, MIT licensed, at release v30.18.0's exact
commit `2e86ded7d0f6474e9041882058358616fb911464`. The commit and licence were
verified through the connected GitHub API. This reuses a genuinely defective
source revision, not a generated-SQL snapshot as the patch target.

- [Issue 8541](https://github.com/tobymao/sqlglot/issues/8541): scalar SQLite
  MAX/MIN changes shape and meaning when emitted for DuckDB. The evaluator checks
  both functions across multiple rows and NULL patterns.
- [Issue 8315](https://github.com/tobymao/sqlglot/issues/8315): DuckDB
  GREATEST/LEAST NULL behavior changes during SQLite translation. Both directions
  of extrema and all-NULL cases are included.
- [Issue 8946](https://github.com/tobymao/sqlglot/issues/8946): typed division
  loses safe zero behavior. The earlier pinned release reproduces the same defect
  class, not necessarily the exact code or emitted SQL at the report's later main
  revision. Qualification must review whether that historical revision is accepted.

The earlier 30.18.0 wheel experiments establish historical reproduction evidence
only. Subsequent approved Phase 2 execution fetched full pinned checkouts and
reproduced all three behavioral failures, while their upstream regression suites
passed (58/58, 13/13, 51/51). This is recorded in
`benchmarks/phase2-repository-baselines.json`. Autonomous source patches remain
unverified because the SIE key is unavailable to this process. The case harness
can complete those trials locally with the same Docker image and a model.
Do not count a candidate as completed until its recorded baseline fails, its
agent-generated source diff passes independent engine checks, and its unchanged
original regression suites pass. No known upstream solution is placed in the
agent's files, retrieval corpus or prompt. Evaluator fixtures remain outside its
file capabilities. Pretrained solution knowledge cannot be ruled out.

## Qualification is pending

No case is marked competition-qualified. Public organiser pages were checked on
1 December 2026:

- [Geek Room event page](https://www.geekroom.co.in/event/infer-a-thon)
- [Official Luma registration page](https://luma.com/f7ef30j2)

These describe the Agentic Engineering track and meaningful SIE use but contain
conflicting schedule information and say detailed briefs would be released later.
The user has supplied a 7 December submission deadline; the working engineering
deadline is 4 December. The detailed case-qualification checklist was not
available in the supplied task text. Confirm it against the actual problem brief
before changing qualification fields. No unsupported three-case rule or case
eligibility claim is attributed to the public previews.

## Controlled measurements

`evaluation.compare` creates fresh model/workspace/verifier state per condition
and trial. It rejects changed problem fingerprints, model identities, file/tool
controls and retrieval-mode mismatches. Step, candidate, context and output-token
limits are identical for the four reasoning conditions. Deterministic repair is
reported separately because its capabilities differ.

Reports retain per-trial attempts, runtime, model usage, evidence references,
verifier pass counts and retrieval events. Relevance remains null unless explicit
relevance labels are supplied. Provider-absent metrics stay null. Cached results
do not get charged with historical provider usage; cache hits are explicit.
Fresh mode/trial cache directories prevent the embeddings condition from warming
the reranker condition. Reusing a run cache creates a disclosed warm-cache run.

Blocked trials are excluded from measured sample sizes. Failed candidate attempts
count against the budget; denied unsafe actions are auditable tool refusals, not
successful repairs. A stopped or exhausted model cannot claim equivalence.
Report sample sizes and individual cases, not just aggregate percentages. Three
cases and a few repeated trials cannot establish broad superiority. No measured
SIE advantage is claimed by the Phase 2 implementation or its offline tests.

The user's live Phase 1 result (SIE 3/3 snapshot repairs) is useful integration
evidence. It remains separate from full repository patch evaluation and does not
fill missing Phase 2 trials.
