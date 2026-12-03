param(
    [string]$Python = ".\.venv\Scripts\python.exe",
    [string]$ImageTag = "migrationproof-eval:phase2"
)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $Python)) { throw "Python not found: $Python" }
$pythonPath = (Resolve-Path -LiteralPath $Python).Path

docker version --format '{{.Server.Version}}'
if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop with the Linux engine' }
docker build -t $ImageTag .\evaluator
if ($LASTEXITCODE -ne 0) { throw 'Evaluator image build failed' }
$imageId = (docker image inspect $ImageTag --format '{{.Id}}').Trim()
if ($LASTEXITCODE -ne 0 -or $imageId -notmatch '^sha256:[0-9a-f]{64}$') {
    throw 'Could not identify the immutable evaluator image'
}

$runId = Get-Date -Format 'yyyyMMdd-HHmmss'
$runs = @(
    @{ Case = 'sqlglot-8541'; Proposal = 'benchmarks/20261202-234103-sqlglot-8541-deepseek-sie_rerank.json'; Expected = 'verified_repair' },
    @{ Case = 'sqlglot-8541'; Proposal = 'benchmarks/20261202-235531-sqlglot-8541-deepseek-none.json'; Expected = 'verified_repair' },
    @{ Case = 'sqlglot-8946'; Proposal = 'benchmarks/20261202-235135-sqlglot-8946-deepseek-sie_rerank.json'; Expected = 'verified_repair' },
    @{ Case = 'sqlglot-8946'; Proposal = 'benchmarks/20261203-004109-sqlglot-8946-deepseek-none.json'; Expected = 'verified_repair' },
    @{ Case = 'sqlglot-8315'; Proposal = 'benchmarks/20261203-005117-sqlglot-8315-deepseek-none.json'; Expected = 'verified_repair' },
    @{ Case = 'sqlglot-8315'; Proposal = 'benchmarks/20261203-004805-sqlglot-8315-deepseek-sie_rerank.json'; Expected = 'unverified_proposal' }
)

foreach ($item in $runs) {
    $case = $item.Case
    $proposalPath = $item.Proposal
    if (-not (Test-Path -LiteralPath $proposalPath)) { throw "Saved proposal not found: $proposalPath" }
    $label = [IO.Path]::GetFileNameWithoutExtension($proposalPath)
    $preparedPath = "work/phase2/$runId-$case-prepared.json"
    $prepareArgs = @('-m','migrationproof.phase2','prepare','--case',"cases/repository/$case.json",
                     '--workspace','work/phase2','--output',$preparedPath)
    & $pythonPath @prepareArgs
    if ($LASTEXITCODE -ne 0) { throw "Pinned checkout preparation failed for $case" }
    $prepared = Get-Content -LiteralPath $preparedPath -Raw | ConvertFrom-Json

    $reportPath = "benchmarks/$runId-reverify-$label.json"
    $workspace = "work/phase2/$runId-reverify-$label"
    $verifyArgs = @('-m','migrationproof.phase2','verify-proposal','--case',"cases/repository/$case.json",
                    '--checkout',$prepared.checkout,'--image',$imageId,'--workspace',$workspace,
                    '--proposal',$proposalPath,'--wall-seconds','900','--output',$reportPath)
    & $pythonPath @verifyArgs
    if ($LASTEXITCODE -ne 0) { throw "Saved proposal replay command failed: $label" }
    $result = Get-Content -LiteralPath $reportPath -Raw | ConvertFrom-Json
    $verification = $result.verification
    [pscustomobject]@{
        Proposal = $label
        Status = $result.status
        Expected = $item.Expected
        BaselineReproduced = $result.baseline_reproduced
        ProbePassed = $verification.independent_passed
        RegressionStatus = $verification.regression_suite_status
        RegressionPasses = $verification.regression_passed
        RegressionTotal = $verification.regression_total
        RegressionFailures = $verification.regression_failures
        Exceptions = ($verification.regression_exceptions -join '; ')
        Report = $reportPath
    } | Format-List
    if ($result.status -ne $item.Expected) { throw "Unexpected verification result for $label" }
}
