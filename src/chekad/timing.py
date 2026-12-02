"""Measure callable execution with an explicit clock and caller-owned sink."""

from collections.abc import Callable, Coroutine, Generator
from contextlib import contextmanager, suppress
from cProfile import Profile
from functools import partial, wraps
from inspect import currentframe, isasyncgenfunction, iscoroutinefunction, isgeneratorfunction
from sys import getprofile, monitoring
from time import perf_counter_ns
from types import CodeType, FrameType, FunctionType

from chekad.domain import CallProfile, CallStatistics, FunctionTiming, LineTiming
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
        self.frame: FrameType | None = a_frame
        self.code = a_frame.f_code
        self.clock = a_clock
        self.status = a_status
        self.line: int | None = None
        self.started: int | None = None
        self.resumed = False
        self.failed = False
        self.totals: dict[int, tuple[int, int]] = {}

    def _matches(self, a_code: CodeType) -> bool:
        matches = False
        if self.frame is not None and a_code is self.code:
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


def _claim_monitor(a_name: str, a_status: StatusSink | None) -> int | None:
    tool = None
    checked = False
    # CPython reserves the other tool IDs for named debugger/coverage/profiler/optimizer clients.
    with suppress(Exception):
        for candidate in (3, 4):
            try:
                monitoring.use_tool_id(candidate, a_name)
                tool = candidate
                break
            except ValueError:
                continue
        checked = True
    if not checked:
        report_failure(a_status, "Async line timing could not claim monitoring")
    elif tool is None:
        report_failure(a_status, "Async line timing skipped because monitoring slots are occupied")
    return tool


def _monitor_action(
    a_tool: int, a_name: str, a_action: str, a_call: Callable[[], object], a_status: StatusSink | None
) -> bool:
    completed = False
    message = f"Async line timing could not {a_action}"
    # Host audit callbacks may reject a monitoring operation with any ordinary exception.
    with suppress(Exception):
        if monitoring.get_tool(a_tool) == a_name:
            a_call()
            completed = True
        else:
            message = f"Async line timing lost monitoring ownership before {a_action}"
    if not completed:
        report_failure(a_status, message)
    return completed


def _clean_monitor(a_tool: int, a_name: str, a_events: _AsyncLineEvents, a_flags: tuple[int, ...]) -> None:
    a_events.frame = None
    disabled = monitoring.events.NO_EVENTS
    actions = (
        ("disable global events", partial(monitoring.set_events, a_tool, disabled)),
        ("disable local events", partial(monitoring.set_local_events, a_tool, a_events.code, disabled)),
        *((f"unregister event {flag}", partial(monitoring.register_callback, a_tool, flag, None)) for flag in a_flags),
    )
    clean = True
    for action, operation in actions:
        clean = _monitor_action(a_tool, a_name, action, operation, a_events.status) and clean
    if clean:
        _monitor_action(
            a_tool, a_name, "release monitoring slot", partial(monitoring.free_tool_id, a_tool), a_events.status
        )
    else:
        report_failure(a_events.status, "Async line timing skipped slot release after incomplete cleanup")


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
    name = f"chekad async lines {id(a_events)}"
    tool = _claim_monitor(name, a_events.status)
    active = False
    if tool is None:
        yield active
    else:
        try:
            local = event.LINE | event.PY_RESUME | event.PY_YIELD | event.PY_RETURN
            actions = (
                *(
                    (f"register event {flag}", partial(monitoring.register_callback, tool, flag, callback))
                    for flag, callback in callbacks
                ),
                ("enable local events", partial(monitoring.set_local_events, tool, a_events.code, local)),
                ("enable global events", partial(monitoring.set_events, tool, event.PY_THROW | event.PY_UNWIND)),
            )
            active = all(
                _monitor_action(tool, name, action, operation, a_events.status) for action, operation in actions
            )
            yield active
        finally:
            _clean_monitor(tool, name, a_events, tuple(flag for flag, _ in callbacks))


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


def _start_call_profile(a_status: StatusSink | None) -> Profile | None:
    profiler = None
    message = "Call profiling could not start cProfile"
    with suppress(Exception):
        if getprofile() is not None or monitoring.get_tool(monitoring.PROFILER_ID) is not None:
            message = "Call profiling skipped because a profiler is active"
        else:
            candidate = Profile()
            candidate.enable()
            profiler = candidate
    if profiler is None:
        report_failure(a_status, message)
    return profiler


def _call_statistics(a_profiler: Profile, a_root: CodeType | None) -> tuple[CallStatistics, ...]:
    stats = {entry.code: entry for entry in a_profiler.getstats()}
    seen: set[CodeType | str] = set()
    pending: list[CodeType | str] = [a_root] if a_root is not None else list(stats)
    entries: list[CallStatistics] = []
    while pending:
        code = pending.pop()
        info = stats.get(code)
        if code not in seen and info is not None:
            seen.add(code)
            if a_root is not None and info.calls:
                pending.extend(call.code for call in info.calls)
            function = code.co_qualname if isinstance(code, CodeType) else code
            filename = code.co_filename if isinstance(code, CodeType) else None
            line = code.co_firstlineno if isinstance(code, CodeType) else None
            entries.append(
                CallStatistics(
                    function,
                    filename,
                    line,
                    info.callcount,
                    info.reccallcount,
                    round(info.inlinetime * 1_000_000_000),
                    round(info.totaltime * 1_000_000_000),
                )
            )
    return tuple(sorted(entries, key=lambda a_entry: (-a_entry.cumulative_ns, a_entry.function)))


def _end_call_profile(
    a_profiler: Profile,
    a_target: str,
    a_root: CodeType | None,
    a_sink: Callable[[CallProfile], None],
    a_status: StatusSink | None,
) -> None:
    tool = monitoring.PROFILER_ID
    disabled = False
    with suppress(Exception):
        if monitoring.get_tool(tool) == "cProfile":
            a_profiler.disable()
            disabled = True
    if not disabled:
        # A rejected native callback unregister can leave cProfile's events enabled.
        # Disable dispatch while retaining the slot because native callbacks may remain.
        with suppress(Exception):
            if monitoring.get_tool(tool) == "cProfile":
                monitoring.set_events(tool, monitoring.events.NO_EVENTS)
        report_failure(a_status, "Call profiling could not stop its cProfile session")
    else:
        delivered = False
        with suppress(Exception):
            a_sink(CallProfile(a_target, _call_statistics(a_profiler, a_root)))
            delivered = True
        if not delivered:
            report_failure(a_status, "Call profiling could not deliver statistics")


def profile_calls[**P, R](
    a_function: NamedFunction[P, R],
    a_sink: Callable[[CallProfile], None],
    *,
    a_status: StatusSink | None = None,
) -> Callable[P, R]:
    """Collect cProfile call statistics around a synchronous invocation.

    Args:
        a_function: Regular synchronous function or unbound method.
        a_sink: Callback receiving the invocation's call statistics.
        a_status: Optional callback receiving instrumentation diagnostics.

    Returns:
        A callable preserving the original call's result and exceptions.
    """
    target = f"{a_function.__module__}.{a_function.__qualname__}"
    code: object = getattr(a_function, "__code__", None)
    root = code if isinstance(code, CodeType) else None

    @wraps(a_function)
    def profiled(*a_args: P.args, **a_kwargs: P.kwargs) -> R:
        profiler = _start_call_profile(a_status)
        try:
            result = a_function(*a_args, **a_kwargs)
        finally:
            if profiler is not None:
                _end_call_profile(profiler, target, root, a_sink, a_status)
        return result

    return profiled


def _profile_descriptor(
    a_descriptor: object, a_sink: Callable[[CallProfile], None], a_status: StatusSink | None
) -> object | None:
    function: object = a_descriptor
    if type(a_descriptor) in (classmethod, staticmethod):
        function = getattr(a_descriptor, "__func__", None)
    replacement = None
    if (
        isinstance(function, FunctionType)
        and not iscoroutinefunction(function)
        and not isgeneratorfunction(function)
        and not isasyncgenfunction(function)
    ):
        wrapped = profile_calls(function, a_sink, a_status=a_status)
        if isinstance(a_descriptor, classmethod):
            replacement = classmethod(wrapped)
        elif isinstance(a_descriptor, staticmethod):
            replacement = staticmethod(wrapped)
        else:
            replacement = wrapped
    return replacement


def profile_class[T](
    a_class: type[T],
    a_sink: Callable[[CallProfile], None],
    *,
    a_status: StatusSink | None = None,
) -> tuple[str, type[T] | None]:
    """Profile synchronous methods defined by a plain class in place.

    Args:
        a_class: Class with the default metaclass. Inherited methods, properties
            and special methods other than `__init__` are left alone.
        a_sink: Callback receiving each top-level invocation's call profile.
        a_status: Optional callback receiving instrumentation diagnostics.

    Returns:
        A status and the original class on success.
    """
    msg = "success"
    result: type[T] | None = None
    if type(a_class) is not type:
        msg = "Class profiling requires the default metaclass"
    else:
        replacements: dict[str, object] = {}
        for name, descriptor in vars(a_class).items():
            if name == "__init__" or not (name.startswith("__") and name.endswith("__")):
                value = _profile_descriptor(descriptor, a_sink, a_status)
                if value is not None:
                    replacements[name] = value
        try:
            for name, value in replacements.items():
                setattr(a_class, name, value)
            result = a_class
        except (TypeError, AttributeError) as error:
            msg = f"Class profiling could not replace a method: {error}"
    return msg, result
