"""Verify cProfile call counts, nesting and consumer transparency."""

from sys import getprofile, monitoring, setprofile
from types import FrameType

import pytest

from chekad.domain import CallProfile
from chekad.timing import profile_calls


def test_profile_calls_counts_recursive_and_builtin_calls() -> None:
    """Capture actual recursion, builtins and both time quantities."""
    profiles: list[CallProfile] = []

    def target(a_depth: int) -> int:
        return len(()) if not a_depth else 1 + target(a_depth - 1)

    assert profile_calls(target, profiles.append)(3) == 3
    profile = profiles[0]
    assert profile.target.endswith(target.__qualname__)
    entries = {entry.function: entry for entry in profile.entries}
    stats = entries[target.__qualname__]
    assert (stats.calls, stats.recursive_calls) == (4, 3)
    assert stats.line == target.__code__.co_firstlineno
    assert 0 <= stats.self_ns <= stats.cumulative_ns
    assert any("builtins.len" in name for name in entries)
    assert monitoring.get_tool(monitoring.PROFILER_ID) is None


def test_profile_calls_preserves_exception_and_contains_sink_failure() -> None:
    """A failed reporting callback does not mask the original exception."""
    diagnostics: list[str] = []
    failure = RuntimeError("application error")

    def target() -> None:
        raise failure

    def rejected(_a_profile: CallProfile) -> None:
        raise LookupError("sink error")

    with pytest.raises(RuntimeError) as captured:
        profile_calls(target, rejected, a_status=diagnostics.append)()
    assert captured.value is failure
    assert diagnostics == ["Call profiling could not deliver statistics"]
    assert monitoring.get_tool(monitoring.PROFILER_ID) is None


def test_profile_calls_keeps_host_profiler() -> None:
    """Respect the host's existing profile callback."""
    profiles: list[CallProfile] = []
    diagnostics: list[str] = []

    def host(_a_frame: FrameType, _a_event: str, _a_value: object) -> None:
        pass

    def target() -> int:
        return 27

    previous = getprofile()
    setprofile(host)
    try:
        assert profile_calls(target, profiles.append, a_status=diagnostics.append)() == 27
        assert getprofile() is host
    finally:
        setprofile(previous)
    assert not profiles
    assert diagnostics == ["Call profiling skipped because a profiler is active"]
