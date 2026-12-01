"""Exercise active line intervals, cancellation and monitoring ownership."""

import asyncio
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
