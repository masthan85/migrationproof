# MigrationProof

**Workflow:** migrate SQL transformations between database engines.

**Input:** public source repositories, SQL, schemas and regression tests.

**Action:** investigate and repair a pinned defect with a bounded agent using Superlinked SIE retrieval.

**Proof:** run hidden cross-dialect probes and the upstream regression suite in an isolated Docker evaluator; expose the exact diff for human approval.

## Current project status — 3 December 2026

DeepSeek-V4.1-Flash through Superlinked SIE Relay is the primary reasoning model. BGE-M3 embeddings and Qwen reranking remain the retrieval stack. Three SQLGlot repair reports are recorded as successful under the verifier and regression results at the time of those runs: #8541 with reranking and without retrieval, #8946 with reranking and without retrieval, and #8315 without retrieval. These are real agent-generated source diffs, not snapshot replays.

The old #8315 verifier allowed feedback from visible probes and accepted a two-argument-only false positive. Its private verifier now covers 2–5 arguments, every NULL mask, ties, duplicate rows, zero and mixed signs; the model receives only aggregate verifier feedback. User-run replay verified both #8946 repairs and the #8315 no-retrieval patch, and rejected the earlier two-argument #8315 rerank false positive. Both #8541 replays stopped on a SQLGlot `ParseError`; parser-error handling has since been fixed, and those two runs need replaying again. A separate #8315 rerank trial still failed Snowflake behavior. See the [authoritative status and evidence index](docs/inferathon-status.md).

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

The internal engineering target is 4 December 2026; the submission deadline is 7 December 2026. The official Track 2 brief has been reviewed and mapped in the [authoritative status report](docs/inferathon-status.md). Current case verification is still incomplete. No changes are merged into `main` without the user's approval. Repository-owner confirmation is still needed before adding the required Superlinked republication permission wording.

Superlinked has permission to republish this project as an example.
