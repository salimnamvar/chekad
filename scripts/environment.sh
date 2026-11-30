#!/usr/bin/env bash
set -euo pipefail
if ! command -v conda >/dev/null; then
    echo 'Conda is required. Add it to PATH and create environment chekad from environment.yml.' >&2
    exit 1
fi
exec conda run --no-capture-output -n chekad "$@"
