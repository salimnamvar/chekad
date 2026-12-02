"""Verify deterministic allocation deltas and shallow object identity handling."""

from sys import getsizeof

import pytest

from chekad import memory
from chekad.domain import AttributeProfile, LineAllocation, MemoryDelta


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


def test_deep_size_counts_shared_objects_and_cycles_once() -> None:
    """Walk dictionaries and sequences through cycles without counting nodes twice."""
    key = "child"
    children: list[object] = []
    parent = {key: children}
    payload = bytearray(1024)
    children.extend([parent, payload, payload])
    expected = sum(getsizeof(item) for item in (parent, key, children, payload))
    assert memory.deep_size([parent, children, payload]) == ("success", expected)


def test_deep_size_contains_size_callback_errors() -> None:
    """Return a neutral output when an application's __sizeof__ rejects sizing."""

    class RejectedSize:
        def __sizeof__(self) -> int:
            raise RuntimeError("measurement blocked")

    status, size = memory.deep_size([RejectedSize()])
    assert "failed" in status
    assert size is None


def test_attribute_measurement_tracks_addition_deletion_and_sharing() -> None:
    """Retain signed changes and count shared attribute roots once in the totals."""
    profiles: list[AttributeProfile] = []
    old = bytearray(200)
    new = bytearray(400)

    class Target:
        def __init__(self) -> None:
            self.removed = old
            self.shared = old

        def replace(self) -> object:
            del self.removed
            self.added = new
            self.shared = new
            return new

    target = Target()
    measured = memory.measure_attribute_changes(target.replace, target, profiles.append)
    assert measured() is new
    profile = profiles[0]
    assert (profile.before_bytes, profile.after_bytes) == (getsizeof(old), getsizeof(new))
    assert {change.attribute: change.delta_bytes for change in profile.changes} == {
        "added": getsizeof(new),
        "removed": -getsizeof(old),
        "shared": getsizeof(new) - getsizeof(old),
    }


def test_attribute_snapshot_failure_preserves_application_exception() -> None:
    """Run the original callable and keep its exception if the snapshot cannot run."""
    diagnostics: list[str] = []
    profiles: list[AttributeProfile] = []
    failure = RuntimeError("consumer failure")

    def target() -> None:
        raise failure

    measured = memory.measure_attribute_changes(target, object(), profiles.append, a_status=diagnostics.append)
    with pytest.raises(RuntimeError) as captured:
        measured()
    assert captured.value is failure
    assert not profiles
    assert diagnostics == ["Before call: Attribute measurement requires an instance dictionary"]
