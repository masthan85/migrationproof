#!/bin/sh
set -eu
cd "$(dirname "$0")"
(
    unset SIE_API_KEY
    if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
    if [ ! -f .venv/studio-ready ] || [ pyproject.toml -nt .venv/studio-ready ] || [ constraints.txt -nt .venv/studio-ready ]; then
        .venv/bin/python -m pip install -c constraints.txt -e '.[studio]'
        touch .venv/studio-ready
    fi
    cd studio
    if [ ! -f node_modules/.package-lock.json ] || [ package-lock.json -nt node_modules/.package-lock.json ]; then
        npm ci --no-audit --no-fund
    fi
    npm run build
)
exec .venv/bin/python -m migrationproof.studio
