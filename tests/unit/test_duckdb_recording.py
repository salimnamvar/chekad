"""Verify DuckDB recording durability and completeness."""

from pathlib import Path
from uuid import uuid4

import duckdb

from chekad.duckdb_recording import DuckDBRecorder, Measurement


def test_batches_and_explicit_overflow(tmp_path: Path) -> None:
    """Retain every accepted observation and mark overflow as incomplete."""
    path = tmp_path / "profile.duckdb"
    msg, recorder = DuckDBRecorder.open(path, 2)
    assert msg == "success"
    assert recorder is not None
    parent = uuid4()
    invocation = uuid4()
    event = Measurement(
        "module.target",
        "revision",
        invocation,
        parent,
        1,
        "task",
        123,
        "allocation_delta",
        "bytes",
        "traced process allocations",
        "process",
        -5,
    )
    assert recorder.append(event) == ("success", None)
    assert recorder.append(event) == ("success", None)
    assert recorder.append(event) == ("DuckDB recording buffer is full", None)
    assert recorder.flush() == ("success", None)
    assert recorder.append(event) == ("success", None)
    assert recorder.close() == ("DuckDB recording incomplete: 1 observations rejected", None)
    with duckdb.connect(str(path), read_only=True) as connection:
        assert connection.execute("SELECT committed, rejected, state FROM chekad_sessions").fetchall() == [
            (3, 1, "incomplete")
        ]
        assert connection.execute(
            "SELECT sequence, invocation, parent, value FROM chekad_measurements ORDER BY sequence"
        ).fetchall() == [(sequence, invocation, parent, -5) for sequence in range(3)]


def test_database_open_failure(tmp_path: Path) -> None:
    """Report an unreachable database path through the status contract."""
    msg, recorder = DuckDBRecorder.open(tmp_path / "missing" / "profile.duckdb")
    assert msg.startswith("Cannot open DuckDB recording:")
    assert recorder is None


def test_failed_batch_is_atomic(tmp_path: Path) -> None:
    """A failed conversion rolls back the batch and seals the session."""
    path = tmp_path / "profile.duckdb"
    _, recorder = DuckDBRecorder.open(path)
    assert recorder is not None
    event = Measurement(
        "target",
        "revision",
        None,
        None,
        1,
        None,
        123,
        "elapsed",
        "ns",
        "monotonic",
        "line",
        5,
        line=2**32,
    )
    assert recorder.append(event) == ("success", None)
    msg, _ = recorder.flush()
    assert msg.startswith("Cannot flush DuckDB recording:")
    assert recorder.close() == (msg, None)
    with duckdb.connect(str(path), read_only=True) as connection:
        assert connection.execute("SELECT count(*) FROM chekad_measurements").fetchall() == [(0,)]
        assert connection.execute("SELECT committed, rejected, state FROM chekad_sessions").fetchall() == [
            (0, 1, "incomplete")
        ]
