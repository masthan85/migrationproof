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

Python 3.12 or later is required. These steps need no API keys, Docker or model calls:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # Linux or macOS: source .venv/bin/activate
python -m pip install -e ".[test]"
python -m pytest -q                   # 258 passed, 1 skipped (a Windows-only test) on Linux
python -m migrationproof.evidence     # rechecks every saved report's audit chain and diff
```

To replay the saved repairs or run the safety demonstration, start Docker Desktop and see [setup and operations](docs/operations.md). Agent runs need an `SIE_API_KEY` and spend SIE credits.

## User journeys

| Journey | Command | Needs |
| --- | --- | --- |
| Check the saved evidence | `python -m migrationproof.evidence` | Python |
| Replay the saved repairs under the current verifier | `.\scripts\verify-saved-repairs.ps1` | Docker |
| Watch an unsafe change get blocked, then approve the exact diff | `.\scripts\run-safety-demo.ps1` | Docker |
| Run the agent on a case | `.\scripts\run-case.ps1 -Case sqlglot-8541 -Reasoner deepseek -Mode sie_rerank` | Docker, `SIE_API_KEY` |
| Repair a single SQL statement with the original engine | `python -m migrationproof --sql "SELECT 5 / 2" --output single.json` | Python |

The repository journeys are tested on Windows with Docker Desktop. Two defects currently stop them on Linux and macOS; workarounds are in [operations](docs/operations.md#platform-support).

## Documentation

- [Architecture](docs/architecture.md): components, data flow, trust boundaries, verification and design decisions.
- [The repair agent](docs/agent.md): tools, decision flow, budgets and failure handling.
- [Setup and operations](docs/operations.md): installation, configuration, every journey and troubleshooting.
- [Testing](docs/testing.md): the test suite, CI and the latest verification run with its evidence.
- [Results and evidence](docs/results.md): cases, every recorded run, replays, measurements and safety checks.
- [Limitations and follow-up work](docs/limitations.md): limits of the approach and known defects.
- [Three-minute demo runbook](docs/demo-runbook.md).

## Status

Release candidate `v0.1.0-rc.1` points at `8655b5b`, and CI passed there. From 3 December, CI on `main` failed on a new Windows job because one test fixture wrote a Windows-style diff in text mode, which Windows translates a second time. This branch fixes the fixture; the next CI run will confirm the Windows job ([follow-up work](docs/limitations.md#defects-for-follow-up), item 1). The repository uses SHA-256 commit IDs, so full commit IDs are 64 characters.

## Licence

Apache License 2.0; see [LICENSE](LICENSE). SQLGlot is MIT-licensed and is fetched at run time, not copied into this repository.

Superlinked has permission to republish this project as an example.
