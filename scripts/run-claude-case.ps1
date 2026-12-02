param(
    [ValidateSet('sqlglot-8541', 'sqlglot-8315', 'sqlglot-8946')][string]$Case = 'sqlglot-8541',
    [ValidateSet('none', 'lexical', 'sie_embeddings', 'sie_rerank')][string]$Mode = 'none',
    [ValidateRange(1, 30)][int]$MaxSteps = 30,
    [ValidateRange(1, 1800)][int]$WallSeconds = 900,
    [switch]$BuildEvaluator,
    [string]$ImageId = "",
    [string]$PythonExe = ""
)
# One evidence run of the repository agent with Claude as the reasoning model and the
# offline Docker evaluator as the verifier. Keys come from this session or from .env
# (which git ignores); they are loaded into this process only and never printed.
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
if (-not $PythonExe) {
    $projectPython = Join-Path (Get-Location) '.venv/Scripts/python.exe'
    $PythonExe = if (Test-Path -LiteralPath $projectPython -PathType Leaf) { $projectPython } else { (Get-Command python -ErrorAction Stop).Source }
}
$PythonExe = (Resolve-Path -LiteralPath $PythonExe).Path
if (Test-Path -LiteralPath '.env' -PathType Leaf) {
    foreach ($line in Get-Content -LiteralPath '.env') {
        if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$') {
            $name = $Matches[1]
            $value = $Matches[2].Trim('"').Trim("'")
            if ($name -in @('ANTHROPIC_API_KEY', 'SIE_API_KEY') -and $value -and -not [Environment]::GetEnvironmentVariable($name, 'Process')) {
                [Environment]::SetEnvironmentVariable($name, $value, 'Process')
            }
        }
    }
}
if (-not $env:ANTHROPIC_API_KEY) { throw "Add ANTHROPIC_API_KEY to .env (git ignores it) or set it in this session." }
if ($Mode -like 'sie*' -and -not $env:SIE_API_KEY) { throw "Mode $Mode needs SIE_API_KEY in .env or in this session." }
$env:MIGRATIONPROOF_REASONING_PROVIDER = 'anthropic'
if (-not $env:MIGRATIONPROOF_MODEL_TIMEOUT_SECONDS) { $env:MIGRATIONPROOF_MODEL_TIMEOUT_SECONDS = '150' }

docker version --format '{{.Server.Version}}' | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Start Docker Desktop with the Linux engine and retry." }
if ($BuildEvaluator -or -not $ImageId) {
    if ($BuildEvaluator) {
        docker build -t migrationproof-eval:phase2 evaluator
        if ($LASTEXITCODE -ne 0) { throw "Evaluator image build failed." }
    }
    $ImageId = (docker image inspect migrationproof-eval:phase2 --format '{{.Id}}').Trim()
}
if ($ImageId -notmatch '^sha256:[a-f0-9]{64}$') { throw "Evaluator image not found. Rerun with -BuildEvaluator." }

$manifest = "cases/repository/$Case.json"
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$preparedPath = "work/phase2/$stamp-$Case-prepared.json"
$report = "benchmarks/$stamp-$Case-claude-$Mode.json"
New-Item -ItemType Directory -Force work/phase2, benchmarks | Out-Null
& $PythonExe -m migrationproof.phase2 prepare --case $manifest --workspace work/phase2 --output $preparedPath
if ($LASTEXITCODE -ne 0) { throw "Pinned checkout preparation failed. Read $preparedPath." }
$prepared = Get-Content -LiteralPath $preparedPath -Raw | ConvertFrom-Json
Write-Output "Running $Case with Claude, retrieval mode $Mode. Report: $report"
& $PythonExe -m migrationproof.phase2 run-repository --case $manifest --checkout $prepared.checkout --image $ImageId --mode $Mode --max-steps $MaxSteps --context-chars 100000 --attempts 3 --output-tokens 4096 --wall-seconds $WallSeconds --output $report
$result = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
$verification = $result.verification
Write-Output ("Status: {0}  Error: {1}  Attempts: {2}  Seconds: {3:N0}" -f $result.status, $result.error, $result.attempts, $result.seconds)
if ($verification) {
    Write-Output ("Independent check: {0}  Regression: {1}/{2}  ({3})" -f $verification.independent_passed, $verification.regression_passed, $verification.regression_total, $verification.diagnostic)
}
if ($result.metrics) { Write-Output ("Model calls: {0}  Cost (USD, list-price estimate): {1}" -f $result.metrics.model_calls, $result.metrics.cost_usd) }
if ($result.status -eq 'verified_repair') { Write-Output "Patch:"; Write-Output $result.patch }
