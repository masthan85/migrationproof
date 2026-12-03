# MigrationProof

**Workflow:** migrate SQL transformations between database engines.

**Input:** public source repositories, SQL, schemas and regression tests.

**Action:** investigate and repair a pinned defect with a bounded agent using Superlinked SIE retrieval.

**Proof:** run hidden cross-dialect probes and the upstream regression suite in an isolated Docker evaluator; expose the exact diff for human approval.

## Current project status — 3 December 2026

DeepSeek-V4.1-Flash through Superlinked SIE Relay is the primary reasoning model. BGE-M3 embeddings and Qwen reranking remain the retrieval stack. Three SQLGlot repair reports are recorded as successful under the verifier and regression results at the time of those runs: #8541 with reranking and without retrieval, #8946 with reranking and without retrieval, and #8315 without retrieval. These are real agent-generated source diffs, not snapshot replays.

The old #8315 verifier allowed feedback from visible probes and accepted a two-argument-only false positive. Its private verifier now covers 2–5 arguments, every NULL mask, ties, duplicate rows, zero and mixed signs; the model receives only aggregate verifier feedback. User-run strengthened replay verified both #8541 repairs and both #8946 repairs, plus the #8315 no-retrieval patch with two explicit upstream assertion exceptions. A later #8315 SIE-rerank run passed all eight independent queries but was correctly rejected after one unjustified Snowflake regression failure. The live exact-diff safety demonstration has now passed on the user's Docker Desktop: the #8541 diff was approved, independently reverified at 58/58, and applied only to a disposable checkout. A third reranked repair is desirable but is not required for the submission. See the [authoritative status and evidence index](docs/inferathon-status.md).

## Start locally

Use Python 3.12+, install the test extras, configure SIE credentials in the process environment, and use Docker Desktop's Linux engine for repository execution:

```powershell
python -m pip install -e ".[test]"
python -m pytest -q
docker version --format '{{.Server.Version}}'
```

Never commit API credentials. The agent runs against an isolated checkout, restricts available tools, rejects unsafe actions, verifies the exact generated patch independently and supports explicit human approval. See [architecture and trust boundaries](docs/phase2-architecture.md), [local reproduction](docs/phase2-reproduction.md), and [SIE run evidence](docs/superlinked-reasoning-results.md).

## Competition preparation

- [Authoritative status, case-by-case evidence, blockers and user actions](docs/inferathon-status.md)
- [Evidence index and SIE measurements](docs/superlinked-reasoning-results.md)
- [Three-case demonstration and video script](docs/submission-demo.md)
- [Case provenance and verifier methodology](docs/phase2-cases-and-methodology.md)

The internal engineering target is 4 December 2026; the submission deadline is 7 December 2026. The official Track 2 brief has been reviewed and mapped in the [authoritative status report](docs/inferathon-status.md). PR #14 was merged to `main` as commit `41822ea`. Current case verification and release blockers are recorded in the evidence index. Use [the safety demonstration script](scripts/run-safety-demo.ps1) to review and approve the previously verified #8541 diff in a disposable checkout; no model API key is needed.

Superlinked has permission to republish this project as an example.
