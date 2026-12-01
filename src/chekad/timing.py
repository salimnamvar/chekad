"""Measure callable execution with an explicit clock and caller-owned sink."""

from collections.abc import Callable, Coroutine, Generator
from contextlib import contextmanager, suppress
from functools import wraps
from inspect import currentframe
from sys import monitoring
from time import perf_counter_ns
from types import CodeType, FrameType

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


class _AsyncLineEvents:
    def __init__(self, a_frame: FrameType, a_clock: Clock, a_status: StatusSink | None) -> None:
        self.frame = a_frame
        self.clock = a_clock
        self.status = a_status
        self.line: int | None = None
        self.started: int | None = None
        self.resumed = False
        self.failed = False
        self.totals: dict[int, tuple[int, int]] = {}

    def _matches(self, a_code: CodeType) -> bool:
        matches = False
        if a_code is self.frame.f_code:
            with suppress(Exception):
                own_frame = currentframe()
                callback = own_frame.f_back if own_frame is not None else None
                matches = callback is not None and callback.f_back is self.frame
                del own_frame, callback
        return matches

    def _timestamp(self) -> int | None:
        now = None
        if not self.failed:
            now = _read_clock(self.clock, self.status)
            self.failed = now is None
        return now

    def _close(self, a_now: int) -> None:
        if self.line is not None and self.started is not None:
            hits, elapsed = self.totals[self.line]
            if a_now < self.started:
                self.failed = True
                report_failure(self.status, "Async line timing clock moved backwards")
            else:
                self.totals[self.line] = (hits, elapsed + a_now - self.started)

    def enter_line(self, a_code: CodeType, a_line: int) -> None:
        if self._matches(a_code):
            if not self.resumed or a_line != self.line:
                now = self._timestamp()
                if now is not None:
                    self._close(now)
                    hits, elapsed = self.totals.get(a_line, (0, 0))
                    self.totals[a_line] = (hits + 1, elapsed)
                    self.line = a_line
                    self.started = now
            self.resumed = False

    def pause(self, a_code: CodeType, _a_offset: int, _a_value: object) -> None:
        if self._matches(a_code) and self.started is not None:
            now = self._timestamp()
            if now is not None:
                self._close(now)
            self.started = None

    def resume(self, a_code: CodeType, _a_offset: int, *_a_exception: object) -> None:
        if self._matches(a_code) and self.line is not None:
            self.started = self._timestamp()
            self.resumed = True


def _claim_monitor() -> int | None:
    tool = None
    # CPython reserves the other tool IDs for named debugger/coverage/profiler/optimizer clients.
    for candidate in (3, 4):
        with suppress(ValueError):
            monitoring.use_tool_id(candidate, "chekad async lines")
            tool = candidate
            break
    return tool


@contextmanager
def _monitor_lines(a_events: _AsyncLineEvents) -> Generator[bool]:
    event = monitoring.events
    callbacks = (
        (event.LINE, a_events.enter_line),
        (event.PY_RESUME, a_events.resume),
        (event.PY_THROW, a_events.resume),
        (event.PY_YIELD, a_events.pause),
        (event.PY_RETURN, a_events.pause),
        (event.PY_UNWIND, a_events.pause),
    )
    tool = _claim_monitor()
    active = False
    code = a_events.frame.f_code
    if tool is None:
        report_failure(a_events.status, "Async line timing skipped because monitoring slots are occupied")
        yield active
    else:
        try:
            # Registration is auditable and an application hook can reject it.
            with suppress(Exception):
                for flag, callback in callbacks:
                    monitoring.register_callback(tool, flag, callback)
                monitoring.set_local_events(tool, code, event.LINE | event.PY_RESUME | event.PY_YIELD | event.PY_RETURN)
                monitoring.set_events(tool, event.PY_THROW | event.PY_UNWIND)
                active = True
            if not active:
                report_failure(a_events.status, "Async line timing could not register monitoring")
            yield active
        finally:
            monitoring.set_events(tool, event.NO_EVENTS)
            monitoring.set_local_events(tool, code, event.NO_EVENTS)
            for flag, _ in callbacks:
                with suppress(Exception):
                    monitoring.register_callback(tool, flag, None)
            monitoring.free_tool_id(tool)


def time_async_lines[**P, R](
    a_function: PythonFunction[P, Coroutine[object, object, R]],
    a_sink: Callable[[LineTiming], None],
    *,
    a_clock: Clock = perf_counter_ns,
    a_status: StatusSink | None = None,
) -> Callable[P, Coroutine[object, object, R]]:
    """Profile active source-line intervals in a native coroutine function.

    Args:
        a_function: Native coroutine function whose own frame is measured.
        a_sink: Callback receiving one sample per executed line per invocation.
        a_clock: Monotonic clock returning integer nanoseconds.
        a_status: Optional callback for sampling and monitoring diagnostics.

    Returns:
        A coroutine function preserving the original result and cancellation.
    """
    name = f"{a_function.__module__}.{a_function.__qualname__}"

    @wraps(a_function)
    async def timed(*a_args: P.args, **a_kwargs: P.kwargs) -> R:
        coroutine = a_function(*a_args, **a_kwargs)
        frame: object = getattr(coroutine, "cr_frame", None)
        if isinstance(frame, FrameType):
            events = _AsyncLineEvents(frame, a_clock, a_status)
            active = False
            try:
                with _monitor_lines(events) as active:
                    result = await coroutine
            finally:
                if active and not events.failed:
                    for line, (hits, elapsed) in events.totals.items():
                        delivered = False
                        with suppress(Exception):
                            a_sink(LineTiming(name, line, hits, elapsed))
                            delivered = True
                        if not delivered:
                            report_failure(a_status, "Async line timing sink failed")
        else:
            report_failure(a_status, "Async line timing requires a native coroutine frame")
            result = await coroutine
        return result

    return timed
