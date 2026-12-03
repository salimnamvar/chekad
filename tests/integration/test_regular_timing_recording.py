"""Exercise the regular timing contract through the real collector and writer."""

from os import getpid
from pathlib import Path
from threading import get_ident
from uuid import uuid4

import duckdb

from chekad.domain import (
    ExecutionContext,
    ExecutionModel,
    FunctionTiming,
    RegularTimingObservation,
    SourceTarget,
    TargetKind,
    TimingMetric,
)
from chekad.duckdb_recording import DuckDBRecorder
from chekad.timing import time_function


def test_regular_elapsed_round_trip(tmp_path: Path) -> None:
    """A deterministic call survives collection, domain adaptation and readback."""

    def workload() -> str:
        return "host result"

    path = tmp_path / "timing.duckdb"
    msg, recorder = DuckDBRecorder.open(path)
    assert msg == "success"
    assert recorder is not None
    target = SourceTarget(
        TargetKind.FUNCTION, f"{workload.__module__}.{workload.__qualname__}", "test-rev", "host.py", 7
    )
    context = ExecutionContext(getpid(), get_ident())
    invocation = uuid4()
    observations: list[RegularTimingObservation] = []
    diagnostics: list[str] = []

    def record(a_sample: FunctionTiming) -> None:
        status, observation = RegularTimingObservation.from_timing(
            a_sample,
            a_session=recorder.session,
            a_invocation=invocation,
            a_target=target,
            a_context=context,
            a_captured_ns=123,
        )
        if observation is not None:
            observations.append(observation)
            status, _ = recorder.append_timing(observation)
        if status != "success":
            diagnostics.append(status)

    clock = iter((40, 57))
    try:
        measured = time_function(workload, record, a_clock=lambda: next(clock), a_status=diagnostics.append)
        assert measured() == "host result"
        assert not diagnostics
        assert len(observations) == 1
        assert observations[0].execution_model == ExecutionModel.REGULAR
        assert observations[0].metric == TimingMetric.INCLUSIVE_WALL_NS
        assert observations[0].elapsed_ns == 17
    finally:
        close_status = recorder.close()
    assert close_status == ("success", None)

    with duckdb.connect(str(path), read_only=True) as connection:
        assert connection.execute(
            """
            SELECT m.sequence, m.target, m.source_version, m.invocation, m.parent, s.process,
                   m.thread, m.task, m.timestamp_ns, m.kind, m.unit, m.semantics, m.scope,
                   m.value, m.source_file, m.line, s.state, s.committed, s.rejected
            FROM chekad_measurements m JOIN chekad_sessions s USING (session)
            WHERE session = ?
            """,
            [recorder.session],
        ).fetchall() == [
            (
                0,
                target.name,
                "test-rev",
                invocation,
                None,
                context.process,
                context.thread,
                None,
                123,
                "elapsed",
                "ns",
                "inclusive monotonic elapsed",
                "function",
                17,
                "host.py",
                7,
                "complete",
                1,
                0,
            )
        ]


def test_regular_timing_rejects_invalid_and_mismatched_samples() -> None:
    """Invalid durations and mismatched target metadata return neutral outputs."""
    session, invocation = uuid4(), uuid4()
    target = SourceTarget(TargetKind.FUNCTION, "host.work", "rev")
    context = ExecutionContext(1, 2)
    assert RegularTimingObservation.create(session, invocation, target, context, 3, -1) == (
        "Capture time and elapsed nanoseconds must be nonnegative",
        None,
    )
    assert RegularTimingObservation.from_timing(
        FunctionTiming("host.other", 0),
        a_session=session,
        a_invocation=invocation,
        a_target=target,
        a_context=context,
        a_captured_ns=3,
    ) == ("Timing sample does not match its target", None)
    msg, observation = RegularTimingObservation.create(session, invocation, target, context, 3, 0)
    assert msg == "success"
    assert observation is not None and observation.elapsed_ns == 0


def test_duckdb_rejects_unrepresentable_timing_without_losing_accepted_rows(tmp_path: Path) -> None:
    """An out-of-range observation is rejected before the batch reaches SQL."""
    path = tmp_path / "timing.duckdb"
    msg, recorder = DuckDBRecorder.open(path)
    assert msg == "success"
    assert recorder is not None
    target = SourceTarget(TargetKind.FUNCTION, "host.work", "rev")
    context = ExecutionContext(getpid(), get_ident())
    try:
        msg, oversized = RegularTimingObservation.create(recorder.session, uuid4(), target, context, 0, 2**63)
        assert msg == "success"
        assert oversized is not None
        assert recorder.append_timing(oversized) == (
            "Timing observation exceeds DuckDB version-one integer bounds",
            None,
        )
        msg, valid = RegularTimingObservation.create(recorder.session, uuid4(), target, context, 0, 0)
        assert msg == "success"
        assert valid is not None
        assert recorder.append_timing(valid) == ("success", None)
    finally:
        close_status = recorder.close()
    assert close_status == ("DuckDB recording incomplete: 1 observations rejected", None)
    with duckdb.connect(str(path), read_only=True) as connection:
        assert connection.execute("SELECT committed, rejected, state FROM chekad_sessions").fetchall() == [
            (1, 1, "incomplete")
        ]
        assert connection.execute("SELECT value FROM chekad_measurements").fetchall() == [(0,)]
