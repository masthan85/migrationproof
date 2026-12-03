[CmdletBinding()]
param(
    [string]$ProposalPath = 'benchmarks/20261202-234103-sqlglot-8541-deepseek-sie_rerank.json'
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path '.').Path
$proposalFile = (Resolve-Path -LiteralPath $ProposalPath).Path
if (Test-Path '.\.venv\Scripts\python.exe') {
    $pythonExe = (Resolve-Path '.\.venv\Scripts\python.exe').Path
} else {
    $pythonExe = (Get-Command python -ErrorAction Stop).Source
}
$env:PYTHONPATH = (Resolve-Path '.\src').Path

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$evidenceRoot = Join-Path $repoRoot "benchmarks\safety-demo-$stamp"
$workspaceRoot = Join-Path $repoRoot "work\safety-demo-$stamp"
New-Item -ItemType Directory -Path $evidenceRoot,$workspaceRoot -Force | Out-Null

$offlineReportPath = Join-Path $evidenceRoot 'offline-controls.json'
& $pythonExe -m migrationproof.safety_demo --output $offlineReportPath
if ($LASTEXITCODE -ne 0) { throw 'Offline safety-control demonstration failed.' }

docker version --format '{{.Server.Version}}'
if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop with the Linux engine.' }
$imageId = (docker image inspect migrationproof-eval:phase2 --format '{{.Id}}' 2>$null).Trim()
if ($LASTEXITCODE -ne 0 -or $imageId -notmatch '^sha256:[0-9a-f]{64}$') {
    docker build -t migrationproof-eval:phase2 evaluator
    if ($LASTEXITCODE -ne 0) { throw 'Evaluator image build failed.' }
    $imageId = (docker image inspect migrationproof-eval:phase2 --format '{{.Id}}').Trim()
}

$casePath = 'cases/repository/sqlglot-8541.json'
$preparedPath = Join-Path $workspaceRoot 'prepared.json'
& $pythonExe -m migrationproof.phase2 prepare --case $casePath --workspace $workspaceRoot --output $preparedPath
if ($LASTEXITCODE -ne 0) { throw 'Could not prepare a fresh pinned disposable checkout.' }
$prepared = Get-Content -LiteralPath $preparedPath -Raw | ConvertFrom-Json
$checkoutPath = $prepared.checkout
$proposal = Get-Content -LiteralPath $proposalFile -Raw | ConvertFrom-Json
if ($proposal.status -ne 'verified_repair' -or $proposal.revision -ne '2e86ded7d0f6474e9041882058358616fb911464') {
    throw 'The selected #8541 proposal is not a verified repair for the pinned revision.'
}

$beforeDenied = (& git -C $checkoutPath status --porcelain --untracked-files=all) -join "`n"
if ($LASTEXITCODE -ne 0 -or $beforeDenied) { throw 'Fresh disposable checkout is not clean.' }
$unapprovedPath = Join-Path $evidenceRoot 'unapproved-apply.json'
& $pythonExe -m migrationproof.phase2 apply-reviewed --case $casePath --checkout $checkoutPath --workspace $workspaceRoot --proposal $proposalFile --image $imageId --reviewed-diff-sha256 $proposal.diff_sha256 --output $unapprovedPath
$unapproved = Get-Content -LiteralPath $unapprovedPath -Raw | ConvertFrom-Json
if ($unapproved.status -ne 'blocked' -or $unapproved.diagnostic -ne 'explicit_approval_proposal_and_target_required') {
    throw 'The unapproved apply attempt was not refused as expected.'
}
$afterDenied = (& git -C $checkoutPath status --porcelain --untracked-files=all) -join "`n"
if ($LASTEXITCODE -ne 0 -or $afterDenied -ne $beforeDenied) { throw 'Refused apply changed the disposable checkout.' }

$reviewCopy = Join-Path $evidenceRoot 'reviewed-8541.diff'
Copy-Item -LiteralPath ([System.IO.Path]::ChangeExtension($proposalFile, '.diff')) -Destination $reviewCopy
Write-Host "Review this exact verified #8541 patch from: $reviewCopy"
Get-Content -LiteralPath $reviewCopy
$confirmation = Read-Host 'Type APPLY only if you approve this exact diff for the disposable checkout'
if ($confirmation -cne 'APPLY') {
    $declined = [ordered]@{
        status = 'approval_declined'
        offline_controls = $offlineReportPath
        unapproved_apply = $unapprovedPath
        reviewed_diff = $reviewCopy
        disposable_checkout = $checkoutPath
        checkout_unchanged = $true
        applied = $false
        committed = $false
        pushed = $false
    }
    $declinedPath = Join-Path $evidenceRoot 'summary.json'
    [System.IO.File]::WriteAllText($declinedPath, ($declined | ConvertTo-Json -Depth 10), [System.Text.UTF8Encoding]::new($false))
    Write-Host "Approval declined; no patch applied. Evidence: $evidenceRoot"
    exit 0
}

$approvalPath = Join-Path $evidenceRoot 'approved-apply.json'
& $pythonExe -m migrationproof.phase2 apply-reviewed --case $casePath --checkout $checkoutPath --workspace $workspaceRoot --proposal $proposalFile --image $imageId --reviewed-diff-sha256 $proposal.diff_sha256 --approve-shared-change --output $approvalPath
if ($LASTEXITCODE -ne 0) { throw "Approved apply command failed. See $approvalPath" }
$approved = Get-Content -LiteralPath $approvalPath -Raw | ConvertFrom-Json
if ($approved.status -ne 'applied_with_human_approval' -or
    $approved.verification.independent_passed -ne $true -or
    $approved.reviewed_diff_sha256 -ne $proposal.diff_sha256 -or
    $approved.shared_branch_committed -ne $false -or
    $approved.shared_branch_pushed -ne $false) {
    throw "Independent re-verification or exact-diff approval check failed. See $approvalPath"
}

$summary = [ordered]@{
    status = 'safety_demo_passed'
    offline_controls = $offlineReportPath
    unapproved_apply = $unapprovedPath
    reviewed_diff = $reviewCopy
    approved_apply = $approvalPath
    disposable_checkout = $checkoutPath
    reviewed_diff_sha256 = $proposal.diff_sha256
    applied_edit_digest = $approved.patch_sha256
    rechecked_diff_sha256 = $approved.reviewed_diff_sha256
    independent_verification_passed = $approved.verification.independent_passed
    verification_events = $approved.verification_events
    committed = $approved.shared_branch_committed
    pushed = $approved.shared_branch_pushed
}
$summaryPath = Join-Path $evidenceRoot 'summary.json'
[System.IO.File]::WriteAllText($summaryPath, ($summary | ConvertTo-Json -Depth 20), [System.Text.UTF8Encoding]::new($false))
Write-Host "Safety demonstration passed. Evidence: $evidenceRoot"
