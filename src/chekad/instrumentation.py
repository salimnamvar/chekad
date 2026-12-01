"""Shared callable and scoped thread-tracing support for measurement engines."""

from collections.abc import Callable
from contextlib import suppress
from functools import wraps
from sys import gettrace, settrace
from types import CodeType, FrameType, MethodType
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
    def __init__(
        self, a_code: CodeType, a_owner: object, a_sample: Callable[[], int | None], a_monotonic: bool
    ) -> None:
        self.code = a_code
        self.owner = a_owner
        self.sample = a_sample
        self.monotonic = a_monotonic
        self.enabled = True
        self.blocked_entries = 0
        self.lines: dict[FrameType, tuple[int, int]] = {}
        self.totals: dict[int, tuple[int, int]] = {}
        self.failed = False

    def enter(self, a_frame: FrameType, a_event: str, _a_arg: object) -> _Trace | None:
        callback = None
        if self.enabled and self.blocked_entries == 0 and a_event == "call" and a_frame.f_code is self.code:
            callback = self.event
        return callback

    def event(self, a_frame: FrameType, a_event: str, _a_arg: object) -> _Trace | None:
        if self.enabled and not self.failed and a_event in {"line", "return"}:
            previous = self.lines.pop(a_frame, None)
            now = None
            with suppress(Exception):
                now = self.sample()
            if now is None:
                self.failed = True
            elif previous is not None:
                number, start = previous
                hits, elapsed = self.totals.get(number, (0, 0))
                self.failed = self.monotonic and now < start
                self.totals[number] = (hits + 1, elapsed + now - start)
            if a_event == "line" and now is not None:
                self.lines[a_frame] = (a_frame.f_lineno, now)
        return self.event


def _set_thread_trace(a_callback: _Trace | None) -> bool:
    changed = False
    # Host audit callbacks may reject sys.settrace with any ordinary exception.
    with suppress(Exception):
        settrace(a_callback)
        changed = True
    return changed


def _finish_trace(a_trace: _LineTrace, a_sink: Callable[[int, int, int], None], a_status: StatusSink | None) -> None:
    a_trace.enabled = False
    a_trace.lines.clear()
    # Respect a tracer explicitly installed by the application.
    if gettrace() == a_trace.enter and not _set_thread_trace(None):
        report_failure(a_status, "Line profiler could not remove its disabled thread tracer")
    if a_trace.failed:
        report_failure(a_status, "Line sample unavailable or monotonic clock moved backwards")
    else:
        for line, (hits, delta) in a_trace.totals.items():
            delivered = False
            with suppress(Exception):
                a_sink(line, hits, delta)
                delivered = True
            if not delivered:
                report_failure(a_status, "Line sample sink failed")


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
    wrapper = object()

    @wraps(a_function)
    def measured(*a_args: P.args, **a_kwargs: P.kwargs) -> R:
        previous = gettrace()
        trace = None
        conflict = None
        if previous is None:
            candidate = _LineTrace(code, wrapper, a_sample, a_monotonic)
            if _set_thread_trace(candidate.enter):
                trace = candidate
            else:
                report_failure(a_status, "Line profiling could not install its thread tracer")
        else:
            owner: object = previous.__self__ if isinstance(previous, MethodType) else None
            if isinstance(owner, _LineTrace) and owner.enabled:
                if owner.owner is not wrapper:
                    conflict = owner
                    conflict.blocked_entries += 1
                    report_failure(
                        a_status, "Line profiling skipped because a different wrapper owns the thread tracer"
                    )
            else:
                report_failure(a_status, "Line profiling skipped because a thread tracer is active")
        try:
            result = a_function(*a_args, **a_kwargs)
        finally:
            if conflict is not None:
                conflict.blocked_entries -= 1
            if trace is not None:
                _finish_trace(trace, a_sink, a_status)
        return result

    return measured
