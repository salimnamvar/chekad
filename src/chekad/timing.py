"""Measure callable execution with an explicit clock and caller-owned sink."""

from collections.abc import Callable, Coroutine, Generator
from contextlib import contextmanager, suppress
from functools import wraps
from sys import gettrace, settrace
from time import perf_counter_ns
from types import CodeType, FrameType
from typing import Protocol

from chekad.domain import FunctionTiming, LineTiming

type TimingSink = Callable[[FunctionTiming], None]
type StatusSink = Callable[[str], None]
type Clock = Callable[[], int]


class _NamedFunction[**P, R](Protocol):
    __module__: str
    __qualname__: str

    def __call__(self, *a_args: P.args, **a_kwargs: P.kwargs) -> R: ...


def _report_failure(a_status: StatusSink | None, a_message: str) -> None:
    if a_status is not None:
        # A user callback may throw any ordinary exception.
        with suppress(Exception):
            a_status(a_message)


def _read_clock(a_clock: Clock, a_status: StatusSink | None) -> int | None:
    timestamp = None
    with suppress(Exception):
        timestamp = a_clock()
    if timestamp is None:
        _report_failure(a_status, "Timing clock failed")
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
                    _report_failure(a_status, "Timing clock moved backwards")
                else:
                    delivered = False
                    with suppress(Exception):
                        a_sink(FunctionTiming(a_name, end - start))
                        delivered = True
                    if not delivered:
                        _report_failure(a_status, "Timing sink failed")


def time_function[**P, R](
    a_function: _NamedFunction[P, R],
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
    a_function: _NamedFunction[P, Coroutine[object, object, R]],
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


class _PythonFunction[**P, R](_NamedFunction[P, R], Protocol):
    @property
    def __code__(self) -> CodeType: ...


type _Trace = Callable[[FrameType, str, object], _Trace | None]


class _LineTrace:
    def __init__(self, a_code: CodeType, a_clock: Clock) -> None:
        self.code = a_code
        self.clock = a_clock
        self.entered = False
        self.line: tuple[int, int] | None = None
        self.totals: dict[int, tuple[int, int]] = {}
        self.failed = False

    def enter(self, a_frame: FrameType, a_event: str, _a_arg: object) -> _Trace | None:
        callback = None
        if not self.entered and a_event == "call" and a_frame.f_code is self.code:
            self.entered = True
            callback = self.event
        return callback

    def event(self, a_frame: FrameType, a_event: str, _a_arg: object) -> _Trace | None:
        if not self.failed and a_event in {"line", "return"}:
            now = _read_clock(self.clock, None)
            if now is None:
                self.failed = True
            elif self.line is not None:
                number, start = self.line
                hits, elapsed = self.totals.get(number, (0, 0))
                self.failed = now < start
                self.totals[number] = (hits + 1, elapsed + now - start)
            if a_event == "line" and now is not None:
                self.line = (a_frame.f_lineno, now)
        return self.event


def time_lines[**P, R](
    a_function: _PythonFunction[P, R],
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
    code = a_function.__code__
    name = f"{a_function.__module__}.{a_function.__qualname__}"

    @wraps(a_function)
    def timed(*a_args: P.args, **a_kwargs: P.kwargs) -> R:
        if gettrace() is None:
            trace = _LineTrace(code, a_clock)
            settrace(trace.enter)
            try:
                result = a_function(*a_args, **a_kwargs)
            finally:
                # Respect a tracer explicitly installed by the application.
                if gettrace() == trace.enter:
                    settrace(None)
                if trace.failed:
                    _report_failure(a_status, "Line timing clock failed or moved backwards")
                else:
                    for line, (hits, elapsed) in trace.totals.items():
                        delivered = False
                        with suppress(Exception):
                            a_sink(LineTiming(name, line, hits, elapsed))
                            delivered = True
                        if not delivered:
                            _report_failure(a_status, "Line timing sink failed")
        else:
            _report_failure(a_status, "Line timing skipped because a thread tracer is active")
            result = a_function(*a_args, **a_kwargs)
        return result

    return timed
