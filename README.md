# MigrationProof

**Workflow:** migrate SQL transformations between database engines.

**Input:** public source repositories, SQL, schemas and regression tests.

**Action:** investigate and repair a pinned defect with a bounded agent using Superlinked SIE retrieval.

**Proof:** run hidden cross-dialect probes and the upstream regression suite in an isolated Docker evaluator; expose the exact diff for human approval.

MigrationProof is an engineering agent for SQL dialect migration. A query translated from one database engine to another can compile, pass its tests and still return different answers. MigrationProof investigates a defect like that in a real codebase, proposes a source patch, and accepts it only when independent checks outside the model agree. Nothing reaches a shared checkout until a person approves the exact diff.

It was built for Track 2 of the Superlinked Infer-a-Thon. The model is DeepSeek V4.1 Flash through SIE Relay, with BGE-M3 embeddings and Qwen3 reranking for retrieval.

## Results at a glance

- **Three verified source repairs.** These fix three public [SQLGlot](https://github.com/tobymao/sqlglot) defects (#8541, #8946 and #8315) at release v30.18.0, a codebase of 138,932 Python lines. #8541 and #8946 were repaired both with SIE reranking and without retrieval; #8315 was repaired without retrieval.
- **Independent proof.** Each repair passed hidden cross-dialect probes executed on the host, plus the unchanged upstream regression suites (58 of 58, 51 of 51, and 11 of 13 for #8315, where the other two are upstream-rewritten assertions kept as explicit exceptions). Every repair was re-verified again during the handover check.
- **Failures kept in the record.** One #8315 patch passed the original probes but was wrong; the strengthened probes reject it. Every unresolved #8315 attempt with reranking is listed with its cost.
- **Blocked unsafe actions.** Unlisted actions are refused, edits without approval are refused, and an approved patch is re-verified before it is applied to a disposable checkout, with no commit or push.

The details, with links to every report, are in [results](docs/results.md).

## Quick start

Install Python 3.12 or later. From the repository root run one command:

- Windows PowerShell: `.\scripts\setup.ps1`
- Linux or macOS: `sh scripts/setup.sh`

Setup creates or reuses `.venv`, installs the project and its tested dependency versions, and runs the offline tests. It needs no API key or Docker. Re-run setup after pulling updates. Manual commands and the saved evidence check are in [setup and operations](docs/operations.md#install).

To replay the saved repairs or run the safety demonstration, start Docker Desktop and see [setup and operations](docs/operations.md). Agent runs need an `SIE_API_KEY` and spend SIE credits.

## User journeys

| Journey | Command | Needs |
| --- | --- | --- |
| Check the saved evidence | `.\.venv\Scripts\python.exe -m migrationproof.evidence` (Unix: `.venv/bin/python -m migrationproof.evidence`) | Python |
| Replay the saved repairs under the current verifier | `.\scripts\verify-saved-repairs.ps1` | Docker |
| Watch an unsafe change get blocked, then approve the exact diff | `.\scripts\run-safety-demo.ps1` | Docker |
| Run the agent on a case | `.\scripts\run-case.ps1 -Case sqlglot-8541 -Reasoner deepseek -Mode sie_rerank` | Docker, `SIE_API_KEY` |
| Repair a single SQL statement with the original engine | `python -m migrationproof --sql "SELECT 5 / 2" --output single.json` | Python |

For the credential-free Docker demonstration on Windows or native Linux, use the [deployment runbook](docs/deployment.md). It checks the host, replays three saved repairs and rejects a known incorrect patch. The [deployment evidence manifest](docs/deployment-evidence.md) records actual runs and remaining platform limits.

## Documentation

- [Architecture](docs/architecture.md): components, data flow, trust boundaries, verification and design decisions.
- [The repair agent](docs/agent.md): tools, decision flow, budgets and failure handling.
- [Setup and operations](docs/operations.md): installation, configuration, every journey and troubleshooting.
- [Testing](docs/testing.md): the test suite, CI and the latest verification run with its evidence.
- [Results and evidence](docs/results.md): cases, every recorded run, replays, measurements and safety checks.
- [Limitations and follow-up work](docs/limitations.md): limits of the approach and known defects.
- [Three-minute demo runbook](docs/demo-runbook.md).

## Status

The stable competition release is [v0.1.0-rc.2](https://github.com/masthan85/migrationproof/tree/v0.1.0-rc.2) at `13696e3`. Windows and Ubuntu each recorded 276 passes and one skip; native Linux Docker acceptance took 28.47 seconds in [rc.2 tag CI #126](https://github.com/masthan85/migrationproof/actions/runs/47370896668). The original submission evidence remains pinned to [rc.1](https://github.com/masthan85/migrationproof/blob/v0.1.0-rc.1/docs/submission-evidence-manifest.md).

The follow-up quality revision `8e3f692` recorded **281 passed and one skipped on each CI platform**. It aligns the DeepSeek defaults and tightens the evidence required to reproduce a baseline defect. See the [testing record](docs/testing.md#competition-quality-check) and [PR quality run #128](https://github.com/masthan85/migrationproof/actions/runs/47462449742).

## Licence

Apache License 2.0; see [LICENSE](LICENSE). SQLGlot is MIT-licensed and is fetched at run time, not copied into this repository.

Superlinked has permission to republish this project as an example.
