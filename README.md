# MigrationProof

**Workflow:** migrate SQL transformations between database engines.

**Input:** public source repositories, SQL, schemas and regression tests.

**Action:** investigate and repair a pinned defect with a bounded agent using Superlinked SIE retrieval.

**Proof:** run hidden cross-dialect probes and the upstream regression suite, with isolated Docker translation and trusted host-side result comparison. Expose the exact diff for human approval.

MigrationProof is an engineering agent for SQL dialect migration. A query translated from one database engine to another can compile, pass its tests and still return different answers. MigrationProof investigates a defect like that in a real codebase, proposes a source patch, and accepts it only when independent checks outside the model agree. An approved apply re-verifies the exact diff and writes only to a disposable checkout.

Built for the Superlinked Infer-a-thon, Track 2 (Agentic Engineering).

## MigrationProof Studio

Run `./studio.sh` on Ubuntu or `.\studio.ps1` in Windows PowerShell from this checkout. Use Python 3.12, Node.js 22.12+ and npm. The launcher builds the React application, starts FastAPI on loopback and opens the browser.

Select **Guided demo** to review two successful repairs and one rejection in seven minutes. The default journey reads saved reports and requires no provider key or Docker. Fresh verification needs the evaluator image and access to the public SQLGlot revision. Both live inference modes require separate spending confirmation.

[Setup and diagnostics](docs/studio/README.md) · [Presenter runbook](docs/demo-runbook.md) · [Test results and limitations](docs/studio/results.md)

![Studio dashboard with independent outcomes](docs/studio/overview.png)

## Superlinked SIE Integration

In retrieval-assisted runs the agent asks SIE which parts of the pinned source tree to inspect. It passes ranked source snippets to DeepSeek through SIE Relay and executes the resulting restricted tool decisions. The independent verifier determines whether the proposed edit repairs the defect.

| Model | Production SDK call | Engineering work |
| --- | --- | --- |
| `BAAI/bge-m3` | [`SIEClient.encode`](src/migrationproof/sie.py#L27-L32) | Embed the issue query and revision-bound source chunks for cosine shortlisting. |
| `Qwen/Qwen3-Reranker-0.6B` | [`SIEClient.score`](src/migrationproof/sie.py#L22-L25) | Score shortlisted snippets against the query. Map item IDs back to source paths and line ranges. |
| `deepseek-ai/DeepSeek-V4.1-Flash-1017` | [`SIEClient.chat_completions`](src/migrationproof/reasoning.py#L621-L626) | Select a restricted tool, inspect source and propose a patch through SIE Relay. |

```mermaid
flowchart LR
    A[Pinned source + issue] --> B[BGE-M3 embeddings]
    B --> C[Cosine shortlist]
    C --> D[Qwen reranked source snippets]
    D --> E[DeepSeek via SIE Relay]
    E --> F[Restricted tools and proposed diff]
    F --> G[Independent probes and upstream tests]
```

**Inspect a real run.** For [SQLGlot #8946](benchmarks/20261202-235135-sqlglot-8946-deepseek-sie_rerank.json), SIE served 21 retrieval calls and 5 reasoning calls. The run recorded 7.29 s of retrieval latency, 84.87 s of model latency, 115.5 s elapsed and 3,559 credits. The [independent replay](benchmarks/20261203-113141-reverify-20261202-235135-sqlglot-8946-deepseek-sie_rerank.json) passed 51/51 upstream regressions. [#8541](benchmarks/20261202-234103-sqlglot-8541-deepseek-sie_rerank.json) is the second retrieval-assisted repair (16 model calls, 151.46 s model latency, 9,863 credits). These are single recorded runs. The accepted #8315 repair used Relay reasoning without retrieval.

**Run a genuine case on Windows.** In a disposable clone with the project environment installed, Docker Desktop running its Linux engine, and `SIE_API_KEY` set privately in the process environment, the following command starts paid inference. Reserve it for an explicitly approved full run.

```powershell
.\scripts\run-case.ps1 -Case sqlglot-8946 -Reasoner deepseek -Mode sie_rerank -BuildEvaluator -MaxSteps 8 -WallSeconds 300
```

For a recording, use the [four-request live demonstration, offline evidence path and production code trace](docs/sie-demonstration.md). The offline replay verifies an existing patch and spends zero SIE credits.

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

## Agent skill

[`skills/migrationproof`](skills/migrationproof/SKILL.md) packages the verification method as a standalone skill for coding agents. It compares a source and a migrated query by executing both, and needs no provider key or Docker. Build the marketplace ZIP with `python scripts/build-agensi-skill.py`; it is written to `artifacts/migrationproof.zip`. The listing copy and images are in [`agensi/`](agensi/listing.md).

## Status

The competition release candidate is [v0.1.0-rc.3](https://github.com/masthan85/migrationproof/tree/v0.1.0-rc.3) at `637991a`. Windows and Ubuntu each recorded 281 passes and one skip. Native Linux Docker acceptance took 29.07 seconds in [merge CI #131](https://github.com/masthan85/migrationproof/actions/runs/47463859939). The previous candidate [rc.2](https://github.com/masthan85/migrationproof/tree/v0.1.0-rc.2) remains the fallback.

## Licence

Apache License 2.0; see [LICENSE](LICENSE). SQLGlot is MIT-licensed and is fetched at run time, not copied into this repository.

Superlinked has permission to republish this project as an example.
