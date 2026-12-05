param(
    [ValidateSet('sqlglot-8541', 'sqlglot-8315', 'sqlglot-8946')][string]$Case = 'sqlglot-8541',
    [ValidateSet('claude', 'glm', 'deepseek')][string]$Reasoner = 'deepseek',
    [ValidateSet('none', 'lexical', 'sie_embeddings', 'sie_rerank')][string]$Mode = 'none',
    [ValidateRange(1, 30)][int]$MaxSteps = 30,
    [ValidateRange(1, 1800)][int]$WallSeconds = 900,
    [switch]$BuildEvaluator,
    [string]$ImageId = "",
    [string]$PythonExe = "",
    [string]$Model = "",
    [switch]$ContractOnly
)
# One evidence run of the repository agent, reasoning with Claude Sonnet 5.5 (Anthropic) or a model
# served by SIE (GLM-5.3-Flash or DeepSeek-V4.1-Flash through SIE Relay, or any catalogue model given
# with -Model), with the offline Docker evaluator as the verifier. -ContractOnly runs the two-file
# tool-calling contract instead of a SQLGlot case. Keys come from this session or from .env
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
if ($Mode -like 'sie*' -and -not $env:SIE_API_KEY) { throw "Mode $Mode needs SIE_API_KEY in .env or in this session." }
if ($Reasoner -eq 'claude') {
    if (-not $env:ANTHROPIC_API_KEY) { throw "Add ANTHROPIC_API_KEY to .env (git ignores it) or set it in this session." }
    $env:MIGRATIONPROOF_REASONING_PROVIDER = 'anthropic'
    $env:MIGRATIONPROOF_MODEL_TIMEOUT_SECONDS = '150'
    if ($Model) { $env:MIGRATIONPROOF_ANTHROPIC_MODEL = $Model }
} else {
    if (-not $env:SIE_API_KEY) { throw "The $Reasoner reasoner runs on SIE and needs SIE_API_KEY in .env or in this session." }
    # As in SIE's own coding-agent recipe (examples/coding-agent-opencode, cloud): room for 32,768
    # output tokens of private reasoning before the tool call, and the model's own sampling. The agent
    # stops waiting for any one model call after 300 seconds and retries that call once.
    $sieModels = @{ 'glm' = 'zai-org/GLM-5.3-Flash:relay'; 'deepseek' = 'deepseek-ai/DeepSeek-V4.1-Flash-1017' }
    $env:MIGRATIONPROOF_REASONING_PROVIDER = 'sie'
    $env:MIGRATIONPROOF_MODEL = if ($Model) { $Model } else { $sieModels[$Reasoner] }
    $env:MIGRATIONPROOF_SIE_REQUEST_MAX_TOKENS = '32768'
    $env:MIGRATIONPROOF_SIE_SAMPLING = 'provider'
    $env:MIGRATIONPROOF_MODEL_TIMEOUT_SECONDS = '300'
    if (-not $PSBoundParameters.ContainsKey('WallSeconds')) { $WallSeconds = 1800 }
}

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
$report = "benchmarks/$stamp-$Case-$Reasoner-$Mode.json"
New-Item -ItemType Directory -Force work/phase2, benchmarks | Out-Null
if ($ContractOnly) {
    $report = "benchmarks/$stamp-contract-$Reasoner.json"
    Write-Output "Running the two-file tool-calling contract with $Reasoner, up to $WallSeconds seconds. Report: $report"
    & $PythonExe -m migrationproof.provider_contract --image $ImageId --output $report --wall-seconds $WallSeconds | Out-Null
    $result = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
    Write-Output ("Contract: {0}  Model: {1}  Model calls: {2}  Error: {3}" -f $result.status, $result.model_id, $result.steps_used, $result.error)
    if ($result.checks) { $result.checks.PSObject.Properties | ForEach-Object { Write-Output ("  {0}: {1}" -f $_.Name, $_.Value) } }
    return
}
& $PythonExe -m migrationproof.phase2 prepare --case $manifest --workspace work/phase2 --output $preparedPath
if ($LASTEXITCODE -ne 0) { throw "Pinned checkout preparation failed. Read $preparedPath." }
$prepared = Get-Content -LiteralPath $preparedPath -Raw | ConvertFrom-Json
Write-Output "Running $Case with $Reasoner, retrieval mode $Mode, up to $WallSeconds seconds. Report: $report"
& $PythonExe -m migrationproof.phase2 run-repository --case $manifest --checkout $prepared.checkout --image $ImageId --mode $Mode --max-steps $MaxSteps --context-chars 100000 --attempts 3 --output-tokens 4096 --wall-seconds $WallSeconds --output $report
$result = Get-Content -LiteralPath $report -Raw | ConvertFrom-Json
$verification = $result.verification
Write-Output ("Status: {0}  Error: {1}  Attempts: {2}  Seconds: {3:N0}" -f $result.status, $result.error, $result.attempts, $result.seconds)
if ($verification) {
    Write-Output ("Independent check: {0}  Regression: {1}/{2}  ({3})" -f $verification.independent_passed, $verification.regression_passed, $verification.regression_total, $verification.diagnostic)
}
if ($result.metrics -and $Reasoner -eq 'claude') { Write-Output ("Model calls: {0}  Cost (USD, list-price estimate): {1}" -f $result.metrics.model_calls, $result.metrics.cost_usd) }
if ($result.metrics -and $Reasoner -ne 'claude') { Write-Output ("Model calls: {0}  SIE credits: {1}" -f $result.metrics.model_calls, $result.metrics.observed_sie_credits) }
if ($result.status -eq 'verified_repair') { Write-Output "Patch:"; Write-Output $result.patch }
