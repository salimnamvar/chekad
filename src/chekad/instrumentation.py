"""Shared callable and scoped thread-tracing support for measurement engines."""

from collections.abc import Callable
from contextlib import suppress
from functools import wraps
from sys import gettrace, settrace
from types import CodeType, FrameType
from typing import Protocol

type StatusSink = Callable[[str], None]


class NamedFunction[**P, R](Protocol):
    """Callable with function identity and a preserved signature."""

    __module__: str
    __qualname__: str

    def __call__(self, *a_args: P.args, **a_kwargs: P.kwargs) -> R:
        """Invoke the function."""
        ...


def report_failure(a_status: StatusSink | None, a_message: str) -> None:
    """Deliver a diagnostic without propagating status sink exceptions."""
    if a_status is not None:
        # A user callback may throw any ordinary exception.
        with suppress(Exception):
            a_status(a_message)


class PythonFunction[**P, R](NamedFunction[P, R], Protocol):
    """Python callable exposing its instrumentable code object."""

    @property
    def __code__(self) -> CodeType:
        """Return the associated Python code."""
        ...


type _Trace = Callable[[FrameType, str, object], _Trace | None]


class _LineTrace:
    def __init__(self, a_code: CodeType, a_sample: Callable[[], int | None], a_monotonic: bool) -> None:
        self.code = a_code
        self.sample = a_sample
        self.monotonic = a_monotonic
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
            now = None
            with suppress(Exception):
                now = self.sample()
            if now is None:
                self.failed = True
            elif self.line is not None:
                number, start = self.line
                hits, elapsed = self.totals.get(number, (0, 0))
                self.failed = self.monotonic and now < start
                self.totals[number] = (hits + 1, elapsed + now - start)
            if a_event == "line" and now is not None:
                self.line = (a_frame.f_lineno, now)
        return self.event


def profile_lines[**P, R](
    a_function: PythonFunction[P, R],
    a_sample: Callable[[], int | None],
    a_sink: Callable[[int, int, int], None],
    a_status: StatusSink | None,
    *,
    a_monotonic: bool,
) -> Callable[P, R]:
    """Accumulate sample deltas between line entry and terminal trace events."""
    code = a_function.__code__

    @wraps(a_function)
    def measured(*a_args: P.args, **a_kwargs: P.kwargs) -> R:
        if gettrace() is None:
            trace = _LineTrace(code, a_sample, a_monotonic)
            settrace(trace.enter)
            try:
                result = a_function(*a_args, **a_kwargs)
            finally:
                # Respect a tracer explicitly installed by the application.
                if gettrace() == trace.enter:
                    settrace(None)
                if trace.failed:
                    report_failure(a_status, "Line sample unavailable or monotonic clock moved backwards")
                else:
                    for line, (hits, delta) in trace.totals.items():
                        delivered = False
                        with suppress(Exception):
                            a_sink(line, hits, delta)
                            delivered = True
                        if not delivered:
                            report_failure(a_status, "Line sample sink failed")
        else:
            report_failure(a_status, "Line profiling skipped because a thread tracer is active")
            result = a_function(*a_args, **a_kwargs)
        return result

    return measured
