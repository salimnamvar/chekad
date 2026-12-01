"""Values exchanged between profiling, recording and analysis."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class FunctionTiming:
    """Elapsed nanoseconds for one call identified by module and qualified name."""

    function: str
    elapsed_ns: int
