"""Compare baseline, function timing and line timing on the same workload."""

from platform import platform, python_version
from timeit import repeat

from chekad.domain import FunctionTiming, LineTiming
from chekad.timing import time_function, time_lines


def total() -> int:
    """Sum squares for 100 integers."""
    result = 0
    for value in range(100):
        result += value * value
    return result


def discard(_a_sample: FunctionTiming | LineTiming) -> None:
    """Discard samples to avoid measuring storage growth."""


if __name__ == "__main__":
    calls = 1000
    repetitions = 5
    print(f"Python {python_version()} on {platform()}")
    print(f"{repetitions} repeats of {calls} calls, each summing 100 squares")
    for label, target in (
        ("baseline", total),
        ("function", time_function(total, discard)),
        ("lines", time_lines(total, discard)),
    ):
        ns_per_call = [
            round(value * 1_000_000_000 / calls) for value in repeat(target, repeat=repetitions, number=calls)
        ]
        print(f"{label} ns/call: {ns_per_call}")
