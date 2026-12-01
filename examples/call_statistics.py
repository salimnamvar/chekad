"""Show cProfile call counts and cumulative times from a recursive function."""

from chekad.domain import CallProfile
from chekad.timing import profile_calls


def sum_to(a_value: int) -> int:
    """Add the positive integers up to a_value."""
    return 0 if a_value <= 0 else a_value + sum_to(a_value - 1)


if __name__ == "__main__":
    profiles: list[CallProfile] = []
    print(f"Result: {profile_calls(sum_to, profiles.append)(20)}")
    for entry in profiles[0].entries:
        print(f"{entry.calls:3} calls  {entry.cumulative_ns:8} ns  {entry.function}")
