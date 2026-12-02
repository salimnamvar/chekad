"""Run with PYTHONPATH=src scripts/environment.sh python examples/function_timing.py."""

from chekad.domain import FunctionTiming
from chekad.timing import time_function


def total(a_count: int) -> int:
    """Sum the first count integers."""
    return sum(range(a_count))


if __name__ == "__main__":
    timings: list[FunctionTiming] = []
    measured_total = time_function(total, timings.append)
    print(f"Result: {measured_total(10_000)}")
    print(f"Elapsed: {timings[0].elapsed_ns} ns")
