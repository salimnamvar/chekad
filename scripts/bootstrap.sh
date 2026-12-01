#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
scripts/environment.sh python -c '
import subprocess
import sys
import tomllib
from pathlib import Path

if sys.version_info[:2] != (3, 13):
    sys.exit("Chekad requires Python 3.13")
config = tomllib.loads(Path("pyproject.toml").read_text())
dependencies = config["project"]["dependencies"] + config["project"]["optional-dependencies"]["dev"]
subprocess.run([sys.executable, "-m", "pip", "install", "--constraint", "scripts/dev-constraints.txt", *config["build-system"]["requires"], *dependencies], check=True)
'
