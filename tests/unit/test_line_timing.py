"""Check scoped line timing intervals and tracer restoration."""

from sys import gettrace, settrace
from types import FrameType

import pytest

from chekad import instrumentation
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


def test_recursive_frames_have_independent_intervals() -> None:
    """Record base-case lines and sum repeated hits across recursive frames."""
    samples: list[LineTiming] = []
    ticks = iter(range(0, 1000, 10))

    def target(a_depth: int) -> int:
        if a_depth == 0:
            result = 0
            result += 0
        else:
            result = 1 + target(a_depth - 1)
        return result

    assert time_lines(target, samples.append, a_clock=lambda: next(ticks))(2) == 2
    first = target.__code__.co_firstlineno
    assert {sample.line - first: sample.hits for sample in samples} == {1: 3, 2: 1, 3: 1, 5: 2, 6: 3}
    assert all(sample.elapsed_ns > 0 for sample in samples)


@pytest.mark.parametrize("a_fail_install", [True, False])
def test_trace_audit_rejection_preserves_exception(a_fail_install: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    """Surface lifecycle failures without replacing the application exception."""
    diagnostics: list[str] = []
    samples: list[LineTiming] = []
    failure = LookupError("from application")

    def audited_settrace(a_callback: object) -> None:
        if (a_callback is None) != a_fail_install:
            raise RuntimeError("rejected by audit")
        settrace(a_callback)

    def target() -> None:
        raise failure

    previous = gettrace()
    monkeypatch.setattr(instrumentation, "settrace", audited_settrace)
    try:
        with pytest.raises(LookupError) as captured:
            time_lines(target, samples.append, a_status=diagnostics.append)()
        assert captured.value is failure
    finally:
        settrace(previous)
    assert len(diagnostics) == 1
    assert ("install" if a_fail_install else "remove") in diagnostics[0]


def test_same_code_nested_wrapper_is_reported_without_extra_hits() -> None:
    """A different wrapper around identical code must not masquerade as recursion."""
    outer_samples: list[LineTiming] = []
    inner_samples: list[LineTiming] = []
    diagnostics: list[str] = []
    ticks = iter(range(0, 1000, 10))

    def target(a_depth: int) -> int:
        if a_depth:
            value = nested(a_depth - 1)
        else:
            value = 9
            value += 1
        return value

    nested = time_lines(target, inner_samples.append, a_status=diagnostics.append)
    outer = time_lines(target, outer_samples.append, a_clock=lambda: next(ticks))
    assert outer(1) == 10
    assert not inner_samples
    assert diagnostics == ["Line profiling skipped because a different wrapper owns the thread tracer"]
    assert [sample.hits for sample in outer_samples] == [1, 1, 1]
