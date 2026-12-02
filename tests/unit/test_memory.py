"""Verify deterministic allocation deltas and shallow object identity handling."""

from sys import getsizeof

import pytest

from chekad import memory
from chekad.domain import LineAllocation, MemoryDelta


def test_allocation_delta_and_value(monkeypatch: pytest.MonkeyPatch) -> None:
    """Report a negative delta when traced current bytes decrease."""
    values = iter([(100, 100), (85, 130)])
    monkeypatch.setattr(memory, "get_traced_memory", lambda: next(values))
    monkeypatch.setattr(memory, "is_tracing", lambda: True)
    samples: list[MemoryDelta] = []
    value = object()

    def target() -> object:
        return value

    measured = memory.measure_allocations(target, samples.append)
    assert measured() is value
    assert [sample.delta_bytes for sample in samples] == [-15]


def test_shallow_size_counts_each_identity_once() -> None:
    """Explicitly supplied objects count once regardless of repeated references."""
    child = bytearray(1024)
    parent = [child]
    assert memory.shallow_size([parent, parent]) == ("success", getsizeof(parent))
    assert memory.shallow_size([parent, child, child]) == ("success", getsizeof(parent) + getsizeof(child))


def test_live_lines_include_signed_terminal_delta(monkeypatch: pytest.MonkeyPatch) -> None:
    """Associate signed differences with line entries and flush the outgoing line."""
    values = iter([(100, 100), (130, 130), (85, 130)])
    monkeypatch.setattr(memory, "get_traced_memory", lambda: next(values))
    monkeypatch.setattr(memory, "is_tracing", lambda: True)
    samples: list[LineAllocation] = []

    def target() -> int:
        value = 1
        return value

    assert memory.measure_line_allocations(target, samples.append)() == 1
    assert [(sample.hits, sample.delta_bytes) for sample in samples] == [(1, 30), (1, -45)]
