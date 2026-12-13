$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath $PSScriptRoot
$studioKey = $env:SIE_API_KEY
try {
    Remove-Item Env:SIE_API_KEY -ErrorAction SilentlyContinue
    $python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
    if (-not (Test-Path $python)) {
        python -m venv .venv
        if ($LASTEXITCODE) { throw 'Python environment creation failed' }
    }
    $marker = '.venv\studio-ready'
    if (-not (Test-Path $marker) -or (Get-Item pyproject.toml).LastWriteTime -gt (Get-Item $marker).LastWriteTime -or (Get-Item constraints.txt).LastWriteTime -gt (Get-Item $marker).LastWriteTime) {
        & $python -m pip install -c constraints.txt -e '.[studio]'
        if ($LASTEXITCODE) { throw 'Python installation failed' }
        New-Item $marker -ItemType File -Force | Out-Null
    }
    Push-Location studio
    try {
        $lock = 'node_modules\.package-lock.json'
        if (-not (Test-Path $lock) -or (Get-Item package-lock.json).LastWriteTime -gt (Get-Item $lock).LastWriteTime) {
            npm.cmd ci --no-audit --no-fund
            if ($LASTEXITCODE) { throw 'Frontend installation failed' }
        }
        npm.cmd run build
        if ($LASTEXITCODE) { throw 'Frontend build failed' }
    } finally { Pop-Location }
    $env:SIE_API_KEY = $studioKey
    & $python -m migrationproof.studio
    if ($LASTEXITCODE) { throw 'Studio exited with an error' }
} finally {
    $env:SIE_API_KEY = $studioKey
    Pop-Location
}
