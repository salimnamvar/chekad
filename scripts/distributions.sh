#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
artifact_dir=${1:?Specify a new artifact directory}
mkdir "$artifact_dir"
export SOURCE_DATE_EPOCH
SOURCE_DATE_EPOCH=$(git log -1 --format=%ct)
python -m build --no-isolation --outdir "$artifact_dir"
python -m twine check --strict "$artifact_dir"/*
python scripts "$artifact_dir"
