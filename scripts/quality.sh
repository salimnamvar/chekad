#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mode=${1:-full}
case "$mode" in commit|full) ;; *) echo "Unknown quality mode $mode" >&2; exit 2 ;; esac
env -u PYTHONPATH python -c '
from importlib.metadata import PackageNotFoundError, distribution

try:
    installed = distribution("chekad")
except PackageNotFoundError:
    installed = None
if installed is not None:
    import sys
    sys.exit("An installed Chekad distribution is visible. Use a clean chekad Conda environment.")
'
export PYTHONPATH=src
python -m pip check
pre-commit validate-config
ruff check .
ruff check --select PLR0911 --ignore-noqa .
ruff format --check .
pylint --recursive=y src scripts
ast-grep scan src scripts
if [[ "$mode" == full ]]; then
    actionlint -shellcheck="" -pyflakes=""
    pyright --pythonpath "$(command -v python)"
    python -m pytest
fi
