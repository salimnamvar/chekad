"""Check scoped line timing intervals and tracer restoration."""

from sys import gettrace, settrace
from types import FrameType

import pytest

from chekad.domain import LineTiming
from chekad.timing import time_lines


def test_line_entries_and_terminal_interval() -> None:
    """Count repeated line entries and end the last interval at return."""
    samples: list[LineTiming] = []
    clock = iter(range(0, 100, 10))

    def target() -> int:
        total = 0
        for value in (1, 2):
            total += value
        return total

    measured = time_lines(target, samples.append, a_clock=lambda: next(clock))
    assert measured() == 3
    first = target.__code__.co_firstlineno
    assert [(sample.line - first, sample.hits, sample.elapsed_ns) for sample in samples] == [
        (1, 1, 10),
        (2, 3, 30),
        (3, 2, 20),
        (4, 1, 10),
    ]
    assert gettrace() is None


def test_exception_closes_line_and_restores_trace() -> None:
    """Preserve the original exception while recording the unwind interval."""
    samples: list[LineTiming] = []
    clock = iter([10, 15])
    failure = LookupError("application failure")

    def target() -> None:
        raise failure

    with pytest.raises(LookupError) as captured:
        time_lines(target, samples.append, a_clock=lambda: next(clock))()
    assert captured.value is failure
    assert [sample.elapsed_ns for sample in samples] == [5]
    assert gettrace() is None


def test_existing_tracer_is_preserved() -> None:
    """Leave an existing trace callback installed and report the skipped sample."""
    samples: list[LineTiming] = []
    diagnostics: list[str] = []

    def tracer(_a_frame: FrameType, _a_event: str, _a_value: object) -> None:
        pass

    def target() -> int:
        return 1

    previous = gettrace()
    settrace(tracer)
    try:
        assert time_lines(target, samples.append, a_status=diagnostics.append)() == 1
        assert gettrace() is tracer
    finally:
        settrace(previous)
    assert not samples
    assert diagnostics == ["Line profiling skipped because a thread tracer is active"]
