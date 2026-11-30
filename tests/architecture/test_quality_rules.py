"""Test the ast-grep policy with isolated source fixtures."""

import subprocess
from pathlib import Path

import pytest

CONFIG = Path("sgconfig.yml").resolve()
INVARIANT = """\
from dataclasses import dataclass

@dataclass
class Value:
    value: int

    def __post_init__(self) -> None:
        if self.value < 0:
            raise ValueError("negative")

    @classmethod
    def create(cls, value: int) -> tuple[str, Value | None]:
        try:
            result = ("success", cls(value))
        except ValueError as exc:
            result = (str(exc), None)
        return result
"""


@pytest.mark.parametrize(
    ("a_source", "a_rule"),
    [
        ("def operation():\n    raise ValueError('bad')\n", "no-explicit-raise"),
        ("import sys as system\nsystem.exit(1)\n", "no-process-exit"),
        ("import os\nos._exit(1)\n", "no-process-exit"),
        ("from sys import exit as terminate\nterminate(1)\n", "no-process-exit"),
        ("def operation():\n    return ('failure', None)\n", ""),
        (INVARIANT, ""),
        (INVARIANT.replace("except ValueError", "except TypeError"), "no-explicit-raise"),
        (INVARIANT.replace("raise ValueError", "raise TypeError"), "no-explicit-raise"),
    ],
)
def test_restricted_operations(tmp_path: Path, a_source: str, a_rule: str) -> None:
    """Distinguish a permitted invariant from routine explicit termination."""
    source = tmp_path / "fixture.py"
    source.write_text(a_source, encoding="utf-8")
    result = subprocess.run(
        ["ast-grep", "scan", "--config", str(CONFIG), str(source)],
        capture_output=True,
        text=True,
        check=False,
    )
    if a_rule:
        assert result.returncode == 1, result.stderr
        assert a_rule in result.stdout + result.stderr
    else:
        assert result.returncode == 0, result.stdout + result.stderr
