# Run Phase 2 locally

Engineering completion target: **4 December 2026**. Submission target supplied by
the user: **7 December 2026**. These are separate deadlines.

Run commands from the MigrationProof feature checkout, using your existing Python
3.12 virtual environment. No additional Python dependency is needed beyond the
project's existing test extras.

```powershell
python -m pip install -e ".[test]"
python -m pytest -q
```

The PowerShell runner prefers `.venv\Scripts\python.exe` automatically, even
when the environment is not activated. It checks the MigrationProof import
before Docker builds or case preparation. You can choose another environment
explicitly with `-PythonExe C:\path\to\venv\Scripts\python.exe`. If import fails,
install the project using that same executable:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[test]"
```

This is a generic live-run operator guide. If no model is selected, the current
application default is `zai-org/GLM-5.3-Flash:relay`; it is not the competition
benchmark profile. The recorded competition runs use DeepSeek-V4.1-Flash through
SIE, and the evidence-first demo commands in
[`submission-evidence-manifest.md`](submission-evidence-manifest.md) do not call
a model or require credentials. Do not run paid live examples below unless a new
SIE experiment is explicitly approved. Never put a real key in command history,
source files, this chat or a committed report.

```powershell
$env:MIGRATIONPROOF_REASONING_PROVIDER = 'sie'
$env:MIGRATIONPROOF_MODEL = 'zai-org/GLM-5.3-Flash:relay'
# Only if SIE_API_KEY is not already set in this PowerShell session:
$env:SIE_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host 'SIE API key' -AsSecureString)).Password
```

For an optional alternative provider, set `MIGRATIONPROOF_REASONING_PROVIDER=chat`,
`MIGRATIONPROOF_MODEL_ENDPOINT`, `MIGRATIONPROOF_MODEL`, and its optional
`MIGRATIONPROOF_MODEL_API_KEY`. These are not required for Superlinked reasoning.

The model sees public source code and explicit case inputs. Confirm that your
chosen provider is appropriate before sending private inputs. This workflow is
configured for public engineering cases only.

With Docker Desktop's Linux engine running:

```powershell
docker version --format '{{.Server.Version}}'
docker run --rm hello-world
& .\scripts\run-phase2.ps1 -BuildEvaluator -Repeats 3 -CacheRoot work/phase2-cold-run-1
```

This builds the trusted evaluator image, records its resolved immutable image ID,
prepares all three pinned checkouts and runs five conditions per case. Each
reasoning condition uses the same model, case input, file permissions, attempt
limit and context budget. The four reasoning conditions are no retrieval,
lexical retrieval, BGE-M3 embeddings, and embeddings plus Qwen3 reranking. The
fifth is the existing deterministic baseline. That baseline cannot generate
repository source patches; it reports `unsupported_repository_patch`, not a SQL
snapshot success disguised as a repository repair. Its separate SQL capability
can be measured with the smoke command below.

For one explicit repository trial and a reviewable patch:

```powershell
docker build -t migrationproof-eval:phase2 evaluator
$imageId = (docker image inspect migrationproof-eval:phase2 --format '{{.Id}}').Trim()
python -m migrationproof.phase2 prepare --case cases/repository/sqlglot-8541.json --workspace work/phase2 --output work/prepared-8541.json
$prepared = Get-Content work/prepared-8541.json -Raw | ConvertFrom-Json
python -m migrationproof.phase2 index --case cases/repository/sqlglot-8541.json --checkout $prepared.checkout --output work/corpus-8541.json
python -m migrationproof.phase2 run-repository --case cases/repository/sqlglot-8541.json --checkout $prepared.checkout --image $imageId --mode sie_rerank --output benchmarks/case-8541.json
Get-Content benchmarks/case-8541.diff
```

Repeat with 8315 and 8946. A `.diff` is generated only when source files changed;
inspect the report status before treating it as verified. Unsuccessful candidates
can still have diffs. After reviewing a **verified** proposal, the following
explicit approval applies its approved files to the prepared target checkout:

```powershell
$proposal = Get-Content benchmarks/case-8541.json -Raw | ConvertFrom-Json
$proposal.patch
# After reviewing the displayed patch:
python -m migrationproof.phase2 apply-reviewed --case cases/repository/sqlglot-8541.json --checkout $prepared.checkout --proposal benchmarks/case-8541.json --image $imageId --reviewed-diff-sha256 $proposal.diff_sha256 --approve-shared-change --output benchmarks/approval-8541.json
```

That command recomputes the diff and reruns the independent verifier in a fresh
isolated copy before writing the target. It does not commit, push or merge.
Omit the approval flag and it refuses the change. Any target edit after proposal
creation invalidates approval.

To exercise the reasoning transport before paying for full repository trials:

```powershell
python -m migrationproof.phase2 run-sql --problem cases/reasoning-division.json --output benchmarks/model-smoke.json
python -m migrationproof.phase2 evaluate-sql --problem cases/reasoning-division.json --corpus work/corpus-8541.json --repeats 3 --output benchmarks/sql-smoke-modes.json
```

These last two commands are **smoke tests**, never qualifying repository cases.
For a long or failing run, see [evaluation troubleshooting](evaluation-troubleshooting.md).
The updated runner shows per-trial progress, checkpoints results, preserves
previous runs in separate timestamped directories and stops repeated model
request failures. Diagnose one model smoke call before restarting a full run.
`benchmarks/phase2-availability.json` records this environment's two-repeat
availability run: reasoning conditions are blocked, while deterministic SQL
repair is actually measured. Missing conditions have null success rates and zero
measured samples, not fabricated failure rates.

## What was and was not executed here

The existing engine tests and new offline model-contract, orchestration,
repository-capability, cache, approval, security and evaluation tests were run.
The scripted models in those tests are explicitly test doubles; they are not
live reasoning measurements. A real SQLite/DuckDB integration verifies a model
proposal through independent engine execution.

Initial Phase 2 local run: **103 passed, 1 skipped in 42.37 seconds**. The skipped
test requires Windows symlink-creation privilege. All original 36 regressions are
included. The PowerShell runner also passed its parser check. SIE reasoning
tests use SDK-contract test doubles and do not claim a live generation result.

The subsequent full-request review passed **111 tests, with one skip, in 48.77
seconds**, plus all 16 focused final retrieval checks. See `request-review.md`
and `benchmarks/prompt-review-verification.json` for the latest review results.

The initial restricted run could not access Docker or fetch Git repositories.
During the subsequent request review, approved execution successfully accessed
Docker, built the evaluator image, fetched three complete pinned checkouts and
reproduced all three independent behavioral failures. The unchanged upstream
regression modules passed: 58/58 for 8541, 13/13 for 8315, and 51/51 for 8946.
These counts overlap across case suites and are not 122 unique tests.
See `benchmarks/phase2-repository-baselines.json` for actual SQL, comparison
counts, safe error classes, image identity and container timings. The missing
SIE key still prevents autonomous model-generated patch validation here. Run
the commands above locally to complete those trials.

This process lacks the SIE key, so default SIE reasoning and retrieval are blocked. No key was
searched for, printed or committed. The user's previously successful live SIE
snapshot results are recorded separately as user-reported evidence, not rerun
measurements or repository-level successes.
