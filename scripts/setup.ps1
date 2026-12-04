$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    $venvPython = '.\.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $venvPython)) {
        if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
            throw 'Install Python 3.12 or later and add python to PATH.'
        }
        python -m venv .venv
        if ($LASTEXITCODE) { throw 'Could not create the project virtual environment.' }
    }
    & $venvPython -c "import sys; sys.exit(sys.version_info < (3, 12))"
    if ($LASTEXITCODE) { throw 'Use Python 3.12 or later to create .venv.' }
    & $venvPython -m pip install --disable-pip-version-check -c constraints.txt -e '.[test]'
    if ($LASTEXITCODE) { throw 'Installing project dependencies failed.' }
    & $venvPython -m pytest -q
    if ($LASTEXITCODE) { throw "Tests failed with exit code $LASTEXITCODE." }
} finally {
    Pop-Location
}
