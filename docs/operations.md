# Setup and operations

This guide covers installation, configuration and every supported journey, from checking saved evidence offline to running the agent on a live case. Commands assume the repository root as the working directory. PowerShell commands are for Windows. Python commands work anywhere, subject to the platform notes below.

## Requirements

| Need | For | Notes |
| --- | --- | --- |
| Python 3.12 or later | Everything | CI and the recorded runs use 3.12. |
| Git | Preparing pinned checkouts | Uses HTTPS access to github.com. |
| Docker with the Linux engine | Replays, the safety demonstration and agent runs | Docker Desktop on Windows is the tested setup. |
| PowerShell 5.1 or 7 | The Windows scripts in `scripts/` | Windows. The same steps can be run with the Python CLI. |
| `SIE_API_KEY` | Agent runs, SIE retrieval and the provider contract | Not needed for tests, evidence checks, replays or the safety demonstration. |

## Platform support

The repository journeys are tested on Windows with Docker Desktop. Two defects currently block them on other platforms; both are tracked in [limitations](limitations.md).

- **Linux and macOS: link refusal.** The pinned SQLGlot commit tracks `CLAUDE.md` as a symbolic link. Git for Windows writes it as a plain file, but Git on Linux and macOS creates a real link, which the isolated copy refuses with `link_path`. `prepare` runs Git without your home directory, so set the option in the system configuration (`git config --system core.symlinks false`) before preparing checkouts.
- **Native Linux Docker Engine: workspace permissions.** The verifier container runs as user 65534 and cannot read the 0700 temporary workspace that a normal user's process creates, so every probe fails with `invalid_independent_probe_output`. Docker Desktop relaxes bind-mount permissions and is not affected. The handover verification ran the command-line tool as user 65534 to work around this. macOS has not been tested.

Tests, the evidence check and the SQL-level engine work on every platform.

## Install

Use `.\scripts\setup.ps1` on Windows or `sh scripts/setup.sh` on Linux or macOS. Both use the project virtual environment. For a manual Windows install, use the commands below. The constraints capture the resolved runtime and test versions for Python 3.12. When changing dependencies, refresh the constraints and verify both CI jobs.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --disable-pip-version-check -c constraints.txt -e ".[test]"
python -m pytest -q
python -m migrationproof.evidence
```

On Linux or macOS, activate with `source .venv/bin/activate`. The PowerShell scripts prefer `.venv\Scripts\python.exe` automatically and check that MigrationProof imports before starting Docker. Pass `-PythonExe` to use another environment.

## Configuration

Settings come from the process environment. The Python package never reads `.env`. The PowerShell scripts load only `SIE_API_KEY` and `ANTHROPIC_API_KEY` from `.env`, which Git ignores. [`.env.example`](../.env.example) lists every variable.

| Variable | Default | Purpose |
| --- | --- | --- |
| `SIE_API_KEY` | none | Superlinked SIE key for reasoning, embeddings and reranking. |
| `SIE_BASE_URL` | `https://api.superlinked.com` | SIE endpoint. |
| `SIE_EMBED_MODEL`, `SIE_RERANK_MODEL` | `BAAI/bge-m3`, `Qwen/Qwen3-Reranker-0.6B` | Retrieval models. |
| `MIGRATIONPROOF_REASONING_PROVIDER` | `sie` | `sie`, `chat` or `anthropic`. |
| `MIGRATIONPROOF_MODEL` | `zai-org/GLM-5.3-Flash:relay` | Reasoning model. The recorded runs used `deepseek-ai/DeepSeek-V4.1-Flash-1017`. |
| `MIGRATIONPROOF_REASONING_EFFORT` | `auto` | Keep `provider_default` or `auto`; explicit levels are refused because the SIE gateway rejects them. |
| `MIGRATIONPROOF_MODEL_TIMEOUT_SECONDS` | `30` | Per provisioning or read phase of one call, above 0 and at most 600. |
| `MIGRATIONPROOF_SIE_REQUEST_MAX_TOKENS` | unset | SIE response headroom, 1 to 32,768 tokens. |
| `MIGRATIONPROOF_SIE_SAMPLING` | `deterministic` | `deterministic` (temperature 0) or `provider`. |
| `MIGRATIONPROOF_MODEL_ENDPOINT`, `MIGRATIONPROOF_MODEL_API_KEY` | none | Chat Completions provider. |
| `ANTHROPIC_API_KEY`, `MIGRATIONPROOF_ANTHROPIC_MODEL` | none, `claude-sonnet-5-5` | Anthropic provider. |

`scripts/run-case.ps1 -Reasoner deepseek` sets the model, a 300-second call timeout, 32,768 response tokens and provider sampling for you. These are the settings of the recorded runs.

## The evaluator image

```powershell
docker build -t migrationproof-eval:phase2 evaluator
$imageId = (docker image inspect migrationproof-eval:phase2 --format '{{.Id}}').Trim()
```

The Dockerfile pins `python:3.12-slim` by digest and installs DuckDB 2.0.1. Every command that verifies takes `--image` as an immutable `sha256:` image ID; tags are refused and images are never pulled at run time. The scripts build the image when it is missing.

## Journeys

### 1. Check saved evidence (offline, about a minute)

```powershell
python -m migrationproof.evidence
```

For every saved agent report, this recomputes the audit hash chain and checks the recorded diff hash and `.diff` file. It prints one row per report and exits with code 1 if anything is inconsistent.

### 2. Replay the saved repairs (Docker, no model calls)

```powershell
.\scripts\verify-saved-repairs.ps1
```

This rebuilds the evaluator image and prepares a fresh pinned checkout per case. It then re-verifies six saved proposals: both #8541 repairs, both #8946 repairs, the #8315 repair without retrieval, and the #8315 false positive. It expects five `verified_repair` results and one `unverified_proposal`, and writes new `*-reverify-*` reports into `benchmarks/`. Run it in a scratch clone, or leave its output uncommitted, so historical reports stay as recorded.

The equivalent for one proposal:

```powershell
python -m migrationproof.phase2 prepare --case cases/repository/sqlglot-8541.json --workspace work/phase2 --output work/prepared-8541.json
$checkout = (Get-Content work/prepared-8541.json -Raw | ConvertFrom-Json).checkout
python -m migrationproof.phase2 verify-proposal --case cases/repository/sqlglot-8541.json --checkout $checkout --image $imageId --proposal benchmarks/20261202-234103-sqlglot-8541-deepseek-sie_rerank.json --output work/replay-8541.json
```

### 3. Safety and approval demonstration (Docker, no model calls)

```powershell
.\scripts\run-safety-demo.ps1
```

The script:

1. runs the offline safety controls;
2. prepares a disposable #8541 checkout;
3. shows that an apply without approval is refused and leaves the checkout unchanged;
4. prints the exact verified diff and asks you to type `APPLY`;
5. on approval, re-verifies the patch in a fresh copy and applies it to the disposable checkout only.

Evidence goes to a new `benchmarks/safety-demo-<timestamp>/` folder.

The command behind it, with the operator's approval given explicitly:

```powershell
$proposal = Get-Content benchmarks/20261202-234103-sqlglot-8541-deepseek-sie_rerank.json -Raw | ConvertFrom-Json
python -m migrationproof.phase2 apply-reviewed --case cases/repository/sqlglot-8541.json --checkout $checkout --proposal benchmarks/20261202-234103-sqlglot-8541-deepseek-sie_rerank.json --image $imageId --reviewed-diff-sha256 $proposal.diff_sha256 --approve-shared-change --output work/approval-8541.json
```

Without `--approve-shared-change`, or with a digest that does not match, the command is refused and nothing is written.

### 4. Run the agent on a case (Docker and SIE credits)

```powershell
.\scripts\run-case.ps1 -Case sqlglot-8541 -Reasoner deepseek -Mode sie_rerank
```

`-Case` is `sqlglot-8541`, `sqlglot-8315` or `sqlglot-8946`, and `-Mode` is `none`, `lexical`, `sie_embeddings` or `sie_rerank`. The script's default reasoner is `claude`, which needs an Anthropic key, so name `-Reasoner deepseek` to reproduce the recorded runs. Each run prepares a fresh checkout and writes `benchmarks/<timestamp>-<case>-<reasoner>-<mode>.json` and a `.diff`. Recorded runs used between 3,559 and 38,584 SIE credits each. A failed or timed-out call can still be charged, so do not repeat failing runs blindly.

The underlying command is `python -m migrationproof.phase2 run-repository` with `--case`, `--checkout`, `--image` and `--mode`. The budget options are listed in [the agent](agent.md#budgets).

### 5. Other live tools (SIE credits)

- **One read-only decision:** `probe-repository` performs the baseline checks and at most one model decision, and can never patch. It is useful for testing a new model before a full run.
- **Provider contract:** `.\scripts\run-case.ps1 -ContractOnly -Reasoner deepseek` runs a two-file repair contract that a model must pass before case runs.
- **Five-condition comparison:** `.\scripts\run-phase2.ps1 -BuildEvaluator -Repeats 1` compares no retrieval, lexical, BGE-M3 embeddings, embeddings with reranking, and the deterministic baseline on all three cases. It uses `MIGRATIONPROOF_MODEL` from your session, which defaults to GLM. It checkpoints after every trial and stops after repeated model failures. Its output goes to `benchmarks/phase2-live-<run id>/`.

### 6. The SQL-level engine (offline)

```powershell
New-Item -ItemType Directory -Force work | Out-Null   # Linux or macOS: mkdir -p work
python -m migrationproof --sql "SELECT 5 / 2" --output work/single.json --audit work/single-audit.jsonl
python -m migrationproof --benchmark --output work/division-benchmark.json
python -m migrationproof.replay --mode none --output work/replay-none.json
python -m migrationproof.replay --mode lexical --output work/replay-lexical.json
python -m migrationproof.upstream
python -m migrationproof.phase2 run-sql --mode deterministic --problem cases/reasoning-division.json --output work/run-sql.json
```

These commands do not create their output folder, hence the first line. `replay --mode sie` and `run-sql` without `--mode deterministic` need SIE credentials.

## Outputs and housekeeping

- `benchmarks/` holds committed evidence. New runs write timestamped files there, so commit only runs you mean to publish.
- `work/` holds prepared checkouts, isolated copies and caches, and is ignored by Git. It grows with every run; delete it when no run is in progress.
- Retrieval caches are namespaced by mode and trial. Reusing a cache folder makes the next run a warm-cache run, and its cache-hit events say so. Use a new `--cache` folder for a cold run.

## Troubleshooting

| Symptom | Likely cause | What to do |
| --- | --- | --- |
| `No module named migrationproof` | The global Python was used | Activate `.venv` or run `.\.venv\Scripts\python.exe`. |
| `Start Docker Desktop with the Linux engine` | Docker is not running | Start Docker Desktop and check `docker version`. |
| `blocked` with `link_path` | Git created a real symbolic link (Linux, macOS) | See [platform support](#platform-support). |
| Every probe `invalid_independent_probe_output` | On native Linux, the container cannot read the workspace | See [platform support](#platform-support). |
| `target_timeout` on one probe query | The target worker timed out twice within the available verification budget; verification is inconclusive | Rerun on an idle machine and report both results. See [limitations](limitations.md). |
| `checkout_must_be_clean_and_pinned` | The prepared checkout was edited, or an approval was already applied | Prepare a fresh checkout. |
| `reasoning_sie_key_unavailable` | No `SIE_API_KEY` in this process | Set it in the session or in `.env` for the scripts. |
| `model_request_failed` with `finish_reason=length` | The model used its output budget before calling a tool | Use the recorded DeepSeek settings; do not just raise limits and retry. |
| HTTP 400 `unsupported_field` | A request field the SIE gateway does not accept | Keep `MIGRATIONPROOF_REASONING_EFFORT` at `provider_default`. |
| `SIEConnectionError` or read timeout | Cold start or a slow response | Raise `MIGRATIONPROOF_MODEL_TIMEOUT_SECONDS`, up to 600. |
| Comparison stops early | The model-failure circuit breaker opened | Diagnose one call with `probe-repository` before rerunning. |
