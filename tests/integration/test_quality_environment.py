"""Verify that the shared quality gate rejects installed package metadata."""

import os
import subprocess
import sys
from pathlib import Path


def test_quality_rejects_installed_chekad(tmp_path: Path) -> None:
    """Simulate installed metadata in an isolated user site without installing Chekad."""
    site = tmp_path / "lib" / f"python{sys.version_info.major}.{sys.version_info.minor}" / "site-packages"
    metadata = site / "chekad-0.1.0.dist-info" / "METADATA"
    metadata.parent.mkdir(parents=True)
    metadata.write_text("Name: chekad\nVersion: 0.1.0\n", encoding="utf-8")
    env = os.environ | {"PYTHONUSERBASE": str(tmp_path)}
    env.pop("PYTHONNOUSERSITE", None)
    result = subprocess.run(["scripts/quality.sh", "commit"], env=env, capture_output=True, text=True, check=False)
    assert result.returncode == 1
    assert "An installed Chekad distribution is visible" in result.stderr
