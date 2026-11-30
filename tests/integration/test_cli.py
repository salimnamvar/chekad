"""Verify the public source entry point in a fresh interpreter."""

import os
import subprocess
import sys
from pathlib import Path


def test_module_help() -> None:
    """The source entry point prints help."""
    result = subprocess.run(
        [sys.executable, "-m", "chekad", "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "usage: chekad" in result.stdout
    assert "Chekad performance tooling foundation" in result.stdout
    assert result.stderr == ""


def test_import_side_effects(tmp_path: Path) -> None:
    """Importing the package preserves the host's global instrumentation state."""
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            """
import logging
import sys
from pathlib import Path

before = (sys.stdout, sys.stderr, sys.gettrace(), sys.getprofile(), tuple(logging.root.handlers), tuple(sys.path))
import chekad
after = (sys.stdout, sys.stderr, sys.gettrace(), sys.getprofile(), tuple(logging.root.handlers), tuple(sys.path))
assert before == after
""",
        ],
        cwd=tmp_path,
        env=os.environ | {"PYTHONPATH": str(Path("src").resolve())},
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout == result.stderr == ""
    assert list(tmp_path.iterdir()) == []
