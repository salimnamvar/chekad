"""Verify exact elapsed durations and transparent callable behavior."""

import asyncio
from inspect import iscoroutinefunction

import pytest

from chekad.domain import FunctionTiming
from chekad.timing import time_async_function, time_function


def test_function_preserves_value_and_metadata() -> None:
    """Emit one inclusive elapsed sample and return the original object."""
    value = object()
    clock = iter([100, 147])
    samples: list[FunctionTiming] = []

    def target(a_value: object) -> object:
        return a_value

    measured = time_function(target, samples.append, a_clock=lambda: next(clock))
    assert measured(a_value=value) is value
    assert measured.__name__ == target.__name__
    assert samples == [FunctionTiming(f"{target.__module__}.{target.__qualname__}", 47)]


def test_exception_and_failing_sink() -> None:
    """Preserve the original exception when the measurement sink fails."""
    failure = ValueError("application error")
    diagnostics: list[str] = []
    clock = iter([1, 4])

    def target() -> None:
        raise failure

    def broken_sink(_a_sample: FunctionTiming) -> None:
        raise RuntimeError("sink error")

    measured = time_function(target, broken_sink, a_clock=lambda: next(clock), a_status=diagnostics.append)
    with pytest.raises(ValueError) as captured:
        measured()
    assert captured.value is failure
    assert diagnostics == ["Timing sink failed"]


def test_clock_failure_preserves_method_binding() -> None:
    """Run the bound method once when the clock is unavailable."""
    samples: list[FunctionTiming] = []
    diagnostics: list[str] = []

    def clock() -> int:
        raise OSError("clock error")

    class Target:
        def method(self) -> object:
            return self

        measured = time_function(method, samples.append, a_clock=clock, a_status=diagnostics.append)

    target = Target()
    assert target.measured() is target
    assert not samples
    assert diagnostics == ["Timing clock failed"]


def test_async_wall_time_and_cancellation() -> None:
    """Time actual coroutine execution and preserve cancellation through cleanup."""
    samples: list[FunctionTiming] = []
    clock = iter([100, 125, 150, 200])

    async def exercise() -> None:
        entered = asyncio.Event()
        blocked = asyncio.Event()

        async def target(a_wait: bool) -> object:
            if a_wait:
                entered.set()
                await blocked.wait()
            return blocked

        measured = time_async_function(target, samples.append, a_clock=lambda: next(clock))
        assert iscoroutinefunction(measured)
        pending = measured(False)
        assert not samples
        assert await pending is blocked
        task = asyncio.create_task(measured(True))
        await entered.wait()
        task.cancel("application cancellation")
        with pytest.raises(asyncio.CancelledError, match="application cancellation"):
            await task

    asyncio.run(exercise())
    assert [sample.elapsed_ns for sample in samples] == [25, 50]
