"""Measure callable execution with an explicit clock and caller-owned sink."""

from collections.abc import Callable, Coroutine, Generator
from contextlib import contextmanager, suppress
from functools import wraps
from time import perf_counter_ns

from chekad.domain import FunctionTiming, LineTiming
from chekad.instrumentation import NamedFunction, PythonFunction, profile_lines, report_failure

type TimingSink = Callable[[FunctionTiming], None]
type StatusSink = Callable[[str], None]
type Clock = Callable[[], int]


def _read_clock(a_clock: Clock, a_status: StatusSink | None) -> int | None:
    timestamp = None
    with suppress(Exception):
        timestamp = a_clock()
    if timestamp is None:
        report_failure(a_status, "Timing clock failed")
    return timestamp


@contextmanager
def _measure(
    a_name: str,
    a_sink: TimingSink,
    a_clock: Clock,
    a_status: StatusSink | None,
) -> Generator[None]:
    start = _read_clock(a_clock, a_status)
    try:
        yield
    finally:
        if start is not None:
            end = _read_clock(a_clock, a_status)
            if end is not None:
                if end < start:
                    report_failure(a_status, "Timing clock moved backwards")
                else:
                    delivered = False
                    with suppress(Exception):
                        a_sink(FunctionTiming(a_name, end - start))
                        delivered = True
                    if not delivered:
                        report_failure(a_status, "Timing sink failed")


def time_function[**P, R](
    a_function: NamedFunction[P, R],
    a_sink: TimingSink,
    *,
    a_clock: Clock = perf_counter_ns,
    a_status: StatusSink | None = None,
) -> Callable[P, R]:
    """Wrap a regular synchronous function or method and emit one timing per call.

    Args:
        a_function: Function that executes its work during the call.
        a_sink: Callback receiving the measurement, including on exceptional exit.
        a_clock: Monotonic clock returning integer nanoseconds.
        a_status: Optional callback receiving instrumentation diagnostics.

    Returns:
        A callable preserving the wrapped function's result and exceptions.
    """
    name = f"{a_function.__module__}.{a_function.__qualname__}"

    @wraps(a_function)
    def timed(*a_args: P.args, **a_kwargs: P.kwargs) -> R:
        with _measure(name, a_sink, a_clock, a_status):
            result = a_function(*a_args, **a_kwargs)
        return result

    return timed


def time_async_function[**P, R](
    a_function: NamedFunction[P, Coroutine[object, object, R]],
    a_sink: TimingSink,
    *,
    a_clock: Clock = perf_counter_ns,
    a_status: StatusSink | None = None,
) -> Callable[P, Coroutine[object, object, R]]:
    """Wrap a coroutine function and measure wall elapsed during its await.

    Args:
        a_function: Coroutine function to instrument.
        a_sink: Callback receiving the measurement, including on cancellation.
        a_clock: Monotonic clock returning integer nanoseconds.
        a_status: Optional callback receiving instrumentation diagnostics.

    Returns:
        A coroutine function preserving the wrapped await's result and exceptions.
    """
    name = f"{a_function.__module__}.{a_function.__qualname__}"

    @wraps(a_function)
    async def timed(*a_args: P.args, **a_kwargs: P.kwargs) -> R:
        with _measure(name, a_sink, a_clock, a_status):
            result = await a_function(*a_args, **a_kwargs)
        return result

    return timed


def time_lines[**P, R](
    a_function: PythonFunction[P, R],
    a_sink: Callable[[LineTiming], None],
    *,
    a_clock: Clock = perf_counter_ns,
    a_status: StatusSink | None = None,
) -> Callable[P, R]:
    """Profile source lines in a synchronous Python function.

    Args:
        a_function: Regular Python function, including unbound methods.
        a_sink: Callback receiving one sample per executed line per invocation.
        a_clock: Monotonic clock returning integer nanoseconds.
        a_status: Optional callback for clock, sink and tracing diagnostics.

    Returns:
        A callable returning the original result and preserving exceptions.
    """
    name = f"{a_function.__module__}.{a_function.__qualname__}"

    def emit(a_line: int, a_hits: int, a_elapsed: int) -> None:
        a_sink(LineTiming(name, a_line, a_hits, a_elapsed))

    return profile_lines(a_function, a_clock, emit, a_status, a_monotonic=True)
