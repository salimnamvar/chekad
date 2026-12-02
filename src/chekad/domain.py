"""Values exchanged between profiling, recording and analysis."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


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


@dataclass(frozen=True, slots=True)
class AttributeChange:
    """Reachable bytes before and after an attribute change. None means absent."""

    attribute: str
    before_bytes: int | None
    after_bytes: int | None

    @property
    def delta_bytes(self) -> int:
        """Return the signed change from before to after."""
        return (self.after_bytes or 0) - (self.before_bytes or 0)


@dataclass(frozen=True, slots=True)
class AttributeProfile:
    """Attribute size changes and deduplicated totals across all attribute roots."""

    function: str
    before_bytes: int
    after_bytes: int
    changes: tuple[AttributeChange, ...]


class TargetKind(StrEnum):
    """Source-backed callable targets in the timing slice."""

    FUNCTION = "function"
    METHOD = "method"


class ExecutionModel(StrEnum):
    """Ways in which a callable executes."""

    REGULAR = "regular"
    COROUTINE = "coroutine"
    GENERATOR = "generator"
    ASYNC_GENERATOR = "async_generator"


class TimingMetric(StrEnum):
    """Supported timing metric definitions."""

    INCLUSIVE_WALL_NS = "inclusive monotonic elapsed"


@dataclass(frozen=True, slots=True)
class SourceTarget:
    """Qualified callable identity within a caller-supplied source revision."""

    kind: TargetKind
    name: str
    revision: str
    file: str | None = None
    line: int | None = None


@dataclass(frozen=True, slots=True)
class ExecutionContext:
    """Process and thread identity, with an optional caller-scoped task."""

    process: int
    thread: int
    task: str | None = None


@dataclass(frozen=True, slots=True)
class RegularTimingObservation:
    """One nonnegative inclusive wall duration, captured on regular call exit.

    The legacy timing sample contains duration only. The adapter has no terminal
    outcome or absolute monotonic timestamps to attach to its invocation.
    """

    session: UUID
    invocation: UUID
    target: SourceTarget
    context: ExecutionContext
    captured_ns: int
    elapsed_ns: int
    parent: UUID | None = None

    @property
    def execution_model(self) -> ExecutionModel:
        """Return the execution model of the measured invocation."""
        return ExecutionModel.REGULAR

    @property
    def metric(self) -> TimingMetric:
        """Return the duration definition, including its unit."""
        return TimingMetric.INCLUSIVE_WALL_NS

    def __post_init__(self) -> None:
        """Enforce source, context and observation invariants."""
        if not self.target.name.strip() or not self.target.revision.strip():
            raise ValueError("Callable name and source revision must be nonempty")
        if self.target.file is not None and not self.target.file.strip():
            raise ValueError("Source file must be nonempty when supplied")
        if self.target.line is not None and (self.target.file is None or self.target.line <= 0):
            raise ValueError("Source line requires a file and a positive line number")
        if self.context.process <= 0 or self.context.thread <= 0:
            raise ValueError("Process and thread identities must be positive")
        if self.context.task is not None and not self.context.task.strip():
            raise ValueError("Task identity must be nonempty when supplied")
        if self.captured_ns < 0 or self.elapsed_ns < 0:
            raise ValueError("Capture time and elapsed nanoseconds must be nonnegative")
        if self.parent == self.invocation:
            raise ValueError("An invocation cannot parent itself")

    @classmethod
    def from_timing(
        cls,
        a_timing: FunctionTiming,
        *,
        a_session: UUID,
        a_invocation: UUID,
        a_target: SourceTarget,
        a_context: ExecutionContext,
        a_captured_ns: int,
        a_parent: UUID | None = None,
    ) -> tuple[str, RegularTimingObservation | None]:
        """Adapt a regular function timing sample with explicit capture metadata."""
        msg = "success"
        result = None
        if a_timing.function != a_target.name:
            msg = "Timing sample does not match its target"
        else:
            msg, result = cls.create(
                a_session, a_invocation, a_target, a_context, a_captured_ns, a_timing.elapsed_ns, a_parent
            )
        return msg, result

    @classmethod
    def create(
        cls,
        a_session: UUID,
        a_invocation: UUID,
        a_target: SourceTarget,
        a_context: ExecutionContext,
        a_captured_ns: int,
        a_elapsed_ns: int,
        a_parent: UUID | None = None,
    ) -> tuple[str, RegularTimingObservation | None]:
        """Build a validated observation and return a diagnostic for invalid values."""
        msg = "success"
        result = None
        try:
            result = cls(a_session, a_invocation, a_target, a_context, a_captured_ns, a_elapsed_ns, a_parent)
        except ValueError as error:
            msg = str(error)
        return msg, result
