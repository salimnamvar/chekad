#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH=src
mode=${1:-full}
case "$mode" in commit|full) ;; *) echo "Unknown quality mode $mode" >&2; exit 2 ;; esac
python -m pip check
pre-commit validate-config
ruff check .
ruff check --select PLR0911 --ignore-noqa .
ruff format --check .
pylint --recursive=y src scripts
ast-grep scan src scripts
if [[ "$mode" == full ]]; then
    pyright --pythonpath "$(command -v python)"
    python -m pytest
fi
