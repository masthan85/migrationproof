# MigrationProof

**Workflow:** migrate SQL transformations between database engines.

**Input:** public source repositories, SQL, schemas and regression tests.

**Action:** investigate and repair a pinned defect with a bounded agent using Superlinked SIE retrieval.

**Proof:** run hidden cross-dialect probes and the upstream regression suite, with isolated Docker translation and trusted host-side result comparison. Expose the exact diff for human approval.

MigrationProof is an engineering agent for SQL dialect migration. A query translated from one database engine to another can compile, pass its tests and still return different answers. MigrationProof investigates a defect like that in a real codebase, proposes a source patch, and accepts it only when independent checks outside the model agree. An approved apply re-verifies the exact diff and writes only to a disposable checkout.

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
- Ubuntu (macOS setup is unverified): `sh scripts/setup.sh`

Setup creates or reuses `.venv`, installs the project and its tested dependency versions, and runs the offline tests. It needs no API key or Docker. Re-run setup after pulling updates. Manual commands and the saved evidence check are in [setup and operations](docs/operations.md#install).

To replay the saved repairs or run the safety demonstration, start the Linux Docker engine and see [setup and operations](docs/operations.md). Agent runs need an `SIE_API_KEY` and spend SIE credits.

## User journeys

| Journey | Command | Needs |
| --- | --- | --- |
| Check the saved evidence | `.\.venv\Scripts\python.exe -m migrationproof.evidence` (Unix: `.venv/bin/python -m migrationproof.evidence`) | Python |
| Replay the saved repairs under the current verifier | `.\scripts\verify-saved-repairs.ps1` | Docker |
| Watch an unsafe change get blocked, then approve the exact diff | `.\scripts\run-safety-demo.ps1` | Docker |
| Run the agent on a case | `.\scripts\run-case.ps1 -Case sqlglot-8541 -Reasoner deepseek -Mode sie_rerank` | Docker, `SIE_API_KEY` |
| Repair a single SQL statement with the original engine | `python -m migrationproof --sql "SELECT 5 / 2" --output single.json` | Python |

For the credential-free Docker demonstration on Windows or native Linux, use the [deployment runbook](docs/deployment.md). It checks the host, replays three saved repairs and rejects a known incorrect patch. The [deployment evidence manifest](docs/deployment-evidence.md) records actual runs and remaining platform limits.

## Deployment checks for operators

| Environment | Validation |
| --- | --- |
| Windows with Docker Desktop in Linux-container mode | Local saved-repair replay and approval controls exercised. Windows CI separately runs the automated suite. |
| Ubuntu with native Docker Engine | Hosted CI builds the pinned evaluator and checks three accepted proposals and a rejected control. |
| macOS | The shell setup script is available. Installation and Docker replay remain unverified. |
| Azure | The [VM reference design](docs/azure-deployment.md) describes proposed deployment. The competition evidence covers no Azure VM, Key Vault integration or Azure Monitor export. |

After setup, build the evaluator with `docker build -t migrationproof-eval:phase2 evaluator`. Run the existing host check before replay:

- Windows PowerShell: `.\.venv\Scripts\python.exe -m migrationproof.doctor`
- Ubuntu: `.venv/bin/python -m migrationproof.doctor`

The doctor checks dependencies, Docker, the local evaluator image and writable paths. Exit 0 indicates readiness. On exit 2, inspect the individual checks. Use `docker version` to identify the client and server on your host. The historical Ubuntu 24.04 handover recorded Engine 29.9.3 with an adapted evaluator. Supported Docker version ranges and a minimum Docker Desktop version have not been established. See the [testing record](docs/testing.md).

**Capacity and concurrency.** Run one operator job per dedicated host. The evaluator is limited to one CPU, 512 MiB of memory and 64 MiB of temporary filesystem space. Host memory and disk must also cover Docker images, checkouts and retained reports. Measured host minima and concurrent throughput are unknown. The [Azure sizing estimate](docs/azure-deployment.md) is for planning. Use `docker system df` to inspect Docker storage before and after a replay.

**Credentials.** Offline checks and saved-repair replay need no SIE key. Live calls read host credentials at runtime. The evaluator receives no provider credentials. The doctor records key presence only. Tests exercise provider refusal with sentinel credentials. Keep full reports private and share the deployment summary. [Configuration](docs/operations.md#configuration) · [Credential tests](tests/test_deployment.py)

**Recovery.** A verification failure cannot authorize an apply. Completed reports survive a handled interruption. Preserve the evidence, restart in a fresh workspace and obtain fresh approval for the exact diff. A hard kill or full disk can leave incomplete evidence or a partially written disposable target. [Recovery procedure](docs/deployment.md#interruption-and-restart)

## Evidence for judges

| Judge's question | Open |
| --- | --- |
| Which repairs passed, and which candidates failed? | [Results and linked case reports](docs/results.md) |
| Where did the Docker replay run? | [Deployment evidence](docs/deployment-evidence.md) |
| Which revision did CI test? | [Testing record](docs/testing.md#competition-quality-check) |
| How was an unsafe apply blocked? | [Recorded safety summary](benchmarks/safety-demo-20261203-184950/summary.json) and [demo runbook](docs/demo-runbook.md) |
| Where are the original submission records? | [Historical rc.1 manifest](https://github.com/masthan85/migrationproof/blob/v0.1.0-rc.1/docs/submission-evidence-manifest.md) |

For implementation details, see the [architecture](docs/architecture.md), [repair agent](docs/agent.md), [operations guide](docs/operations.md) and [known limitations](docs/limitations.md).

## Status

The competition release candidate is [v0.1.0-rc.3](https://github.com/masthan85/migrationproof/tree/v0.1.0-rc.3) at `637991a`. Windows and Ubuntu each recorded 281 passes and one skip. Native Linux Docker acceptance took 29.07 seconds in [merge CI #131](https://github.com/masthan85/migrationproof/actions/runs/47463859939). The previous candidate [rc.2](https://github.com/masthan85/migrationproof/tree/v0.1.0-rc.2) remains the fallback.

## Licence

Apache License 2.0; see [LICENSE](LICENSE). SQLGlot is MIT-licensed and is fetched at run time, not copied into this repository.

Superlinked has permission to republish this project as an example.
