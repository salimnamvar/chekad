"""Values exchanged between profiling, recording and analysis."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FunctionTiming:
    """Elapsed nanoseconds for one call identified by module and qualified name."""

    function: str
    elapsed_ns: int


@dataclass(frozen=True, slots=True)
class LineTiming:
    """Elapsed nanoseconds and execution entries for a source line in one call."""

    function: str
    line: int
    hits: int
    elapsed_ns: int


@dataclass(frozen=True, slots=True)
class MemoryDelta:
    """Change in process-wide traced Python allocation bytes over one call."""

    function: str
    delta_bytes: int


@dataclass(frozen=True, slots=True)
class LineAllocation:
    """Signed process-wide traced byte delta summed across a line's executions."""

    function: str
    line: int
    hits: int
    delta_bytes: int


@dataclass(frozen=True, slots=True)
class CallStatistics:
    """Call counts and exclusive/cumulative wall nanoseconds for one code entry."""

    function: str
    filename: str | None
    line: int | None
    calls: int
    recursive_calls: int
    self_ns: int
    cumulative_ns: int


@dataclass(frozen=True, slots=True)
class CallProfile:
    """Deterministic call statistics collected during one profiled invocation."""

    target: str
    entries: tuple[CallStatistics, ...]
