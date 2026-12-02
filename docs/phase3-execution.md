# Phase 3 execution and submission

The internal engineering target is 4 December 2026. The
[official brief](https://docs.google.com/document/d/1WWQrRUKV_aTIXQmEFK6JAyJlaMu_EO0FhKWhgwlS-L8/edit?tab=t.0)
sets 7 December 2026 as the submission deadline. The Phase 2 baseline is
`53780af1403974b6095035a72cd841838ae7dfd01649fb70a26e93ce79c6bcd2`.
Three defective source baselines are reproduced. No live autonomous source repair
has been verified. The SQL generation smoke and fixture replays are recorded separately.

## Start with SQLGlot #8541

Use the project virtual environment and Docker Desktop's Linux engine. The commands
below start one bounded live run, using the same SIE Qwen profile as the previous
diagnostic. The key is entered privately in PowerShell if it is not already set.
Install the project from the Phase 3 checkout before running this block.

```powershell
$python = (Resolve-Path '.\.venv\Scripts\python.exe').Path
& $python -m pip install -e '.[test]'
if ($LASTEXITCODE -ne 0) { throw 'Installation failed' }
docker version --format '{{.Server.Version}}'
if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop with the Linux engine' }
$imageId = docker image inspect migrationproof-eval:phase2 --format '{{.Id}}' 2>$null
if ($LASTEXITCODE -ne 0) {
    docker build -t migrationproof-eval:phase2 evaluator
    if ($LASTEXITCODE -ne 0) { throw 'Evaluator build failed' }
    $imageId = docker image inspect migrationproof-eval:phase2 --format '{{.Id}}'
}
if ($imageId -notmatch '^sha256:[0-9a-f]{64}$') { throw 'Missing evaluator image ID' }
if (-not $env:SIE_API_KEY) {
    $env:SIE_API_KEY = [System.Net.NetworkCredential]::new(
        '', (Read-Host 'SIE API key' -AsSecureString)
    ).Password
}
$env:MIGRATIONPROOF_REASONING_PROVIDER = 'sie'
$env:MIGRATIONPROOF_MODEL = 'Qwen/Qwen3.8-27B-FP8:h100-256k-batch-no-spec'
$env:MIGRATIONPROOF_REASONING_EFFORT = 'provider_default'
$env:MIGRATIONPROOF_MODEL_TIMEOUT_SECONDS = '150'

$run = Get-Date -Format 'yyyyMMdd-HHmmss'
$case = 'cases/repository/sqlglot-8541.json'
$preparedPath = "work/phase2/$run-8541-prepared.json"
& $python -m migrationproof.phase2 prepare --case $case --workspace work/phase2 --output $preparedPath
if ($LASTEXITCODE -ne 0) { throw 'Pinned checkout preparation failed' }
$checkout = (Get-Content -LiteralPath $preparedPath -Raw | ConvertFrom-Json).checkout
$reportPath = "benchmarks/$run-8541-phase3-none.json"
& $python -m migrationproof.phase2 run-repository --case $case --checkout $checkout --image $imageId --mode none --max-steps 30 --context-chars 100000 --attempts 2 --output-tokens 4096 --wall-seconds 600 --output $reportPath
$result = Get-Content -LiteralPath $reportPath -Raw | ConvertFrom-Json
$result | Select-Object status,error,error_details,invalid_argument_calls,attempts,source_inspected,verification,metrics | Format-List
$result.actions | Where-Object { $_.action -eq 'model_failure' } | Select-Object -ExpandProperty details | Format-List
```

The two saved Qwen runs on 53780af produced identical action and token traces
through a rejection at `tool_arguments`. They did not retain the argument
values, so the exact failing rule cannot be recovered from those reports.
The agent records a fixed reason code, argument names and types, string lengths,
and integer line numbers without recording argument text. It retries after an
invalid proposal without executing that tool; the third invalid proposal ends
the run with `repeated_invalid_arguments`. After the same successful read, find
or search repeats without new evidence, repository runs restrict the next tools
to `patch` or `stop`. The separate step, attempt and time limits still apply.
Provider failures and policy violations do not count as argument corrections.
A rejected provider call can still affect usage metrics.

After a real repair passes, rerun with `--mode sie_rerank`, a new output path and a
new `--cache` directory. Keep both reports. Repeat the SIE-backed process for
`sqlglot-8315` and `sqlglot-8946`. For #8946, the pinned release reproduces typed
SQLite-to-DuckDB division failure, and the public report describes a later
revision. Confirm the candidate is acceptable or record a more exact pinned
reproduction before using it in the demo. Keep any known upstream fix out of the
agent's context, workspace and retrieval corpus.

For human approval, inspect the generated diff and follow the updated
[`apply-reviewed` instructions](phase2-reproduction.md). The command checks the
reviewed digest and reconstructs and independently checks the edit in Docker
before writing to the prepared target. Capture the outcome alongside the repair.

## Evidence and demo

- Case manifests: [cases/repository](../cases/repository).
- Defective checkout and regression evidence: [baseline reports](../benchmarks/phase2-repository-baselines.json).
- Earlier gateway behavior: [failure review](live-failure-review.md) and [SIE support evidence](sie-support-evidence.md).
- Pending live results: preserve one fresh JSON and generated diff per case/condition.
  Record the model, revision, image, independent result, unchanged regression result,
  attempts, tokens, retrieval calls, timing and reported credits. Keep missing metrics
  null. Preserve the separate operator approval output when exercised.
- Show a refusal safely with the local fixture:
  `python -m pytest -q tests/test_orchestration_phase2.py::test_unsafe_tool_action_is_audited_and_refused`.
  State that the attempted unsafe action is scripted and the refusal is real.

Demo script: start with the workflow, input, action and proof from the README.
For each of the three cases, show its pinned revision, the original failing check,
the agent's SIE-backed investigation, the generated diff and the passing checks
after the edit. Show a measured number such as token count or time from a saved
successful case, then show the safety refusal and exact-diff approval. Use only
actual recorded outcomes when narrating.

Submission checklist:

- [ ] Three SIE-backed source repairs verified against the original failures and unchanged suites.
- [ ] Evidence files and model/runtime settings indexed. Measured number and safety example captured.
- [ ] Human approval for the exact verified diff demonstrated. Audit history saved.
- [ ] Public repository and Apache 2.0 license retained. README starts with Workflow, Input, Action and Proof.
- [ ] Repository owner approves the brief's README republication wording, then the wording is added.
- [ ] Final demo and evidence are submitted through the organizer's channel by 7 December.

Only run the broader comparison once the repair workflow succeeds. Keep the
reasoner, inputs, verifier, retry limits and context budget fixed across modes.
The brief requires a measured number. The full comparison is secondary to
obtaining three genuine autonomous repairs.
