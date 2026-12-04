#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi
.venv/bin/python -c "import sys; sys.exit('MigrationProof requires Python 3.12 or later.' if sys.version_info < (3, 12) else 0)"
.venv/bin/python -m pip install --disable-pip-version-check -c constraints.txt -e '.[test]'
.venv/bin/python -m pytest -q
