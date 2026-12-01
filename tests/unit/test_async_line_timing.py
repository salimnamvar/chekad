"""Exercise active line intervals, cancellation and monitoring ownership."""

import asyncio
from collections.abc import Callable
from sys import monitoring

import pytest

from chekad.domain import LineTiming
from chekad.timing import time_async_lines


def test_await_suspension_excluded() -> None:
    """Attribute both active segments to the await line and count its entry once."""
    samples: list[LineTiming] = []
    clock = iter([10, 15, 100, 107, 110])

    async def target() -> int:
        await asyncio.sleep(0)
        return 5

    assert asyncio.run(time_async_lines(target, samples.append, a_clock=lambda: next(clock))()) == 5
    assert [(sample.hits, sample.elapsed_ns) for sample in samples] == [(1, 12), (1, 3)]
    assert all(monitoring.get_tool(tool) is None for tool in (3, 4))


def test_same_code_coroutines_and_cancellation() -> None:
    """Keep two concurrent frames separate and release both slots."""
    first: list[LineTiming] = []
    second: list[LineTiming] = []
    ticks = iter(range(0, 100, 2))

    async def target(a_entered: asyncio.Event, a_wait: asyncio.Event) -> str:
        a_entered.set()
        await a_wait.wait()
        return "completed"

    async def exercise() -> None:
        first_started = asyncio.Event()
        second_started = asyncio.Event()
        first_wait = asyncio.Event()
        second_wait = asyncio.Event()
        first_target = time_async_lines(target, first.append, a_clock=lambda: next(ticks))
        second_target = time_async_lines(target, second.append, a_clock=lambda: next(ticks))
        first_task = asyncio.create_task(first_target(first_started, first_wait))
        await first_started.wait()
        second_task = asyncio.create_task(second_target(second_started, second_wait))
        await second_started.wait()
        second_wait.set()
        assert await second_task == "completed"
        first_task.cancel("consumer cancellation")
        with pytest.raises(asyncio.CancelledError, match="consumer cancellation"):
            await first_task

    asyncio.run(exercise())
    assert [sample.hits for sample in first] == [1, 1]
    assert [sample.hits for sample in second] == [1, 1, 1]
    assert all(monitoring.get_tool(tool) is None for tool in (3, 4))


async def _exercise_monitor_outcome(a_exit: str, a_diagnostics: list[str]) -> None:
    outcome = object()
    failure = LookupError("application failure")
    entered = asyncio.Event()

    async def target() -> object:
        entered.set()
        if a_exit == "raise":
            raise failure
        if a_exit == "cancel":
            await asyncio.Future[None]()
        return outcome

    measured = time_async_lines(target, lambda _a_sample: None, a_status=a_diagnostics.append)
    if a_exit == "cancel":
        task = asyncio.create_task(measured())
        await entered.wait()
        task.cancel("original cancellation")
        with pytest.raises(asyncio.CancelledError, match="original cancellation"):
            await task
    elif a_exit == "raise":
        with pytest.raises(LookupError) as captured:
            await measured()
        assert captured.value is failure
    else:
        assert await measured() is outcome


def _reject_cleanup(
    a_operation: Callable[..., object],
    a_stage: str,
    a_rejected: str,
    a_calls: list[str],
    a_terminal: object,
) -> Callable[..., object]:
    def run(*a_args: object) -> object:
        result = a_operation(*a_args)
        if a_stage == "release" or a_args[-1] == a_terminal:
            a_calls.append(a_stage)
            if a_stage == a_rejected:
                raise RuntimeError(f"{a_stage} cleanup failure")
        return result

    return run


@pytest.mark.parametrize("a_exit", ["return", "raise", "cancel"])
@pytest.mark.parametrize("a_failure", ["global", "local", "release", "unregister"])
def test_monitor_cleanup_rejection_preserves_outcome(
    a_exit: str, a_failure: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Attempt later cleanup stages and preserve the application's exact outcome."""
    diagnostics: list[str] = []
    cleanup: list[str] = []
    free_tool = monitoring.free_tool_id
    for name, stage, terminal in (
        ("set_events", "global", monitoring.events.NO_EVENTS),
        ("set_local_events", "local", monitoring.events.NO_EVENTS),
        ("register_callback", "unregister", None),
        ("free_tool_id", "release", None),
    ):
        operation = getattr(monitoring, name)
        monkeypatch.setattr(monitoring, name, _reject_cleanup(operation, stage, a_failure, cleanup, terminal))
    try:
        asyncio.run(_exercise_monitor_outcome(a_exit, diagnostics))
        assert cleanup[:2] == ["global", "local"]
        assert cleanup.count("unregister") == 6
        assert ("release" in cleanup) == (a_failure == "release")
        assert any(a_failure in item for item in diagnostics)
    finally:
        for tool in (3, 4):
            if monitoring.get_tool(tool) is not None:
                free_tool(tool)


def test_monitor_setup_rejection_keeps_application_running(monkeypatch: pytest.MonkeyPatch) -> None:
    """A partially registered monitor still cleans up and skips measurement."""
    diagnostics: list[str] = []
    samples: list[LineTiming] = []
    register_callback = monitoring.register_callback

    def register(a_tool: int, a_event: int, a_callback: Callable[..., object] | None) -> None:
        if a_event == monitoring.events.PY_RESUME and a_callback is not None:
            raise RuntimeError("rejected during setup")
        register_callback(a_tool, a_event, a_callback)

    async def target() -> int:
        return 37

    monkeypatch.setattr(monitoring, "register_callback", register)
    assert asyncio.run(time_async_lines(target, samples.append, a_status=diagnostics.append)()) == 37
    assert not samples
    assert any("register" in item for item in diagnostics)
    assert all(monitoring.get_tool(tool) is None for tool in (3, 4))


def test_replacement_monitor_is_left_untouched() -> None:
    """Chekad never clears or frees a monitoring slot reassigned by the host."""
    diagnostics: list[str] = []
    event = monitoring.events.PY_UNWIND

    async def target() -> int:
        monitoring.set_events(3, monitoring.events.NO_EVENTS)
        monitoring.set_local_events(3, target.__code__, monitoring.events.NO_EVENTS)
        for flag in (
            monitoring.events.LINE,
            monitoring.events.PY_RESUME,
            monitoring.events.PY_THROW,
            monitoring.events.PY_YIELD,
            monitoring.events.PY_RETURN,
            monitoring.events.PY_UNWIND,
        ):
            monitoring.register_callback(3, flag, None)
        monitoring.free_tool_id(3)
        monitoring.use_tool_id(3, "application monitor")
        monitoring.set_events(3, event)
        return 37

    try:
        assert asyncio.run(time_async_lines(target, lambda _a_sample: None, a_status=diagnostics.append)()) == 37
        assert monitoring.get_tool(3) == "application monitor"
        assert monitoring.get_events(3) == event
        assert any("ownership" in item for item in diagnostics)
    finally:
        if monitoring.get_tool(3) == "application monitor":
            monitoring.set_events(3, monitoring.events.NO_EVENTS)
            monitoring.free_tool_id(3)
