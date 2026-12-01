param(
    [int]$Repeats = 3,
    [switch]$BuildEvaluator,
    [string]$ImageId = "",
    [string]$CacheRoot = "work/phase2-live-cache",
    [string]$PythonExe = "",
    [string]$OutputRoot = "",
    [ValidateRange(0,10)][int]$MaxModelFailures = 2,
    [ValidateRange(1,4096)][int]$OutputTokens = 2048,
    [ValidateRange(1,1800)][int]$WallSeconds = 180
)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
if (-not $PythonExe) {
    $projectPython = Join-Path (Get-Location) '.venv/Scripts/python.exe'
    if (Test-Path -LiteralPath $projectPython -PathType Leaf) {
        $PythonExe = $projectPython
    } else {
        $PythonExe = (Get-Command python -ErrorAction Stop).Source
    }
}
if (-not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) {
    throw "Python executable not found. Supply -PythonExe with your virtual environment's python.exe path."
}
$PythonExe = (Resolve-Path -LiteralPath $PythonExe).Path
$importCheck = @'
try:
    import migrationproof.phase2
except Exception:
    raise SystemExit(1)
'@
& $PythonExe -c $importCheck
if ($LASTEXITCODE -ne 0) {
    throw "MigrationProof is not installed in the selected Python environment. Run: & '$PythonExe' -m pip install -e '.[test]'"
}
Write-Output "Using Python: $PythonExe"
$provider = if ($env:MIGRATIONPROOF_REASONING_PROVIDER) { $env:MIGRATIONPROOF_REASONING_PROVIDER } else { 'sie' }
if ($provider -notin @('sie', 'chat')) { throw "Reasoning provider must be sie or chat." }
if ($provider -eq 'chat' -and (-not $env:MIGRATIONPROOF_MODEL_ENDPOINT -or -not $env:MIGRATIONPROOF_MODEL)) {
    throw "The optional chat provider requires MIGRATIONPROOF_MODEL_ENDPOINT and MIGRATIONPROOF_MODEL."
}
if (-not $env:SIE_API_KEY) { throw "Set SIE_API_KEY privately in this PowerShell session." }
if ($Repeats -lt 1 -or $Repeats -gt 10) { throw "Repeats must be 1 through 10." }
docker version --format '{{.Server.Version}}'
if ($LASTEXITCODE -ne 0) { throw "Start Docker Desktop with the Linux engine and retry locally." }
if ($BuildEvaluator) {
    docker build -t migrationproof-eval:phase2 evaluator
    if ($LASTEXITCODE -ne 0) { throw "Evaluator image build failed." }
    $ImageId = (docker image inspect migrationproof-eval:phase2 --format '{{.Id}}').Trim()
}
if ($ImageId -notmatch '^sha256:[a-f0-9]{64}$') {
    throw "Supply the local evaluator image ID or use -BuildEvaluator."
}
if (-not $OutputRoot) {
    $runId = [DateTimeOffset]::UtcNow.ToString('yyyyMMddTHHmmssZ') + '-' + [guid]::NewGuid().ToString('N').Substring(0,6)
    $OutputRoot = "benchmarks/phase2-live-$runId"
}
New-Item -ItemType Directory -Force work/phase2, $OutputRoot | Out-Null
Write-Output "Reports: $OutputRoot (checkpointed after every trial)"
foreach ($caseId in @('sqlglot-8541', 'sqlglot-8315', 'sqlglot-8946')) {
    Write-Output "Preparing pinned source checkout: $caseId"
    $manifest = "cases/repository/$caseId.json"
    $preparedPath = "work/phase2/$caseId-prepared.json"
    & $PythonExe -m migrationproof.phase2 prepare --case $manifest --workspace work/phase2 --output $preparedPath
    if ($LASTEXITCODE -ne 0) { throw "Pinned checkout preparation failed for $caseId. Read the redacted preparation report." }
    $prepared = Get-Content -LiteralPath $preparedPath -Raw | ConvertFrom-Json
    & $PythonExe -m migrationproof.phase2 evaluate-repository --case $manifest --checkout $prepared.checkout --image $ImageId --workspace work/phase2 --cache "$CacheRoot/$caseId" --repeats $Repeats --max-model-failures $MaxModelFailures --output-tokens $OutputTokens --wall-seconds $WallSeconds --output "$OutputRoot/$caseId.json"
    if ($LASTEXITCODE -eq 3) { throw "Stopped repeated model errors. Read $OutputRoot/$caseId.json before spending more credits." }
    if ($LASTEXITCODE -ne 0) { throw "Evaluation setup failed for $caseId. Read $OutputRoot/$caseId.json." }
}
Write-Output "Evaluation reports are in $OutputRoot. Review measured sample counts and blockers before drawing conclusions."
