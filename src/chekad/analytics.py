"""Summarize function history and rank executed lines by total elapsed time."""

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction

from chekad.domain import FunctionTiming, LineTiming


@dataclass(frozen=True, slots=True)
class FunctionSummary:
    """Timing statistics and end-to-end change for one function's history."""

    function: str
    calls: int
    minimum_ns: int
    maximum_ns: int
    total_ns: int
    first_to_last_ns: int

    @property
    def mean_ns(self) -> Fraction:
        """Return the exact arithmetic mean in nanoseconds."""
        return Fraction(self.total_ns, self.calls)


def summarize_functions(a_records: Iterable[FunctionTiming]) -> tuple[FunctionSummary, ...]:
    """Group timings by function and compare first and last in input order."""
    grouped: dict[str, list[int]] = {}
    for record in a_records:
        grouped.setdefault(record.function, []).append(record.elapsed_ns)
    return tuple(
        FunctionSummary(name, len(values), min(values), max(values), sum(values), values[-1] - values[0])
        for name, values in sorted(grouped.items())
    )


def rank_lines(a_records: Iterable[LineTiming]) -> tuple[LineTiming, ...]:
    """Aggregate matching lines and sort by descending inclusive elapsed time."""
    totals: dict[tuple[str, int], LineTiming] = {}
    for record in a_records:
        key = (record.function, record.line)
        previous = totals.get(key)
        if previous is not None:
            record = LineTiming(
                record.function, record.line, previous.hits + record.hits, previous.elapsed_ns + record.elapsed_ns
            )
        totals[key] = record
    return tuple(sorted(totals.values(), key=lambda a_line: (-a_line.elapsed_ns, a_line.function, a_line.line)))
