"""Exercise command parsing with a controlled argument vector."""

import sys

import pytest

from chekad.__main__ import main


def test_main_rejects_unknown_option(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Invalid arguments terminate only at the CLI boundary."""
    monkeypatch.setattr(sys, "argv", ["chekad", "--unknown"])
    with pytest.raises(SystemExit) as caught:
        main()
    assert caught.value.code == 2
    assert "unrecognized arguments" in capsys.readouterr().err


def test_main_prints_help(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """Running without options displays the supported usage."""
    monkeypatch.setattr(sys, "argv", ["chekad"])
    main()
    captured = capsys.readouterr()
    assert "usage: chekad" in captured.out
    assert captured.err == ""
