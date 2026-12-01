"""Summarize function history and rank executed lines by total elapsed time."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations, pairwise
from statistics import median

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


def estimate_trend(
    a_samples: Sequence[int], *, a_positions: Sequence[int] | None = None
) -> tuple[str, Fraction | None]:
    """Estimate a robust Theil–Sen slope using the median of all pairwise slopes.

    Args:
        a_samples: Two to 512 integer observations in chronological order.
        a_positions: Optional strictly increasing timestamps or sample indices.
            The default positions are the zero-based observation indices.

    Returns:
        Status and exact slope in observation units per position unit.
    """
    msg = "success"
    slope = None
    b_continue = True
    count = len(a_samples)
    # Exact pairwise estimation is quadratic; bound it to 130,816 slopes.
    if not 2 <= count <= 512:
        msg = "Trend estimation requires 2 to 512 observations"
        b_continue = False

    positions: Sequence[int] = range(count) if a_positions is None else a_positions
    if b_continue and len(positions) != count:
        msg = "Trend positions must match the number of observations"
        b_continue = False
    if b_continue and any(right <= left for left, right in pairwise(positions)):
        msg = "Trend positions must be strictly increasing"
        b_continue = False
    if b_continue:
        points = zip(positions, a_samples, strict=True)
        slopes = (
            Fraction(right_y - left_y, right_x - left_x)
            for (left_x, left_y), (right_x, right_y) in combinations(points, 2)
        )
        slope = median(slopes)
    return msg, slope
