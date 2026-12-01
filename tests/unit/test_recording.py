"""Check JSON Lines round trips, units and corrupt-record rejection."""

import pytest

from chekad.domain import FunctionTiming, LineAllocation, LineTiming, MemoryDelta
from chekad.recording import ProfileRecord, decode_record, encode_record


@pytest.mark.parametrize(
    "a_record",
    [
        FunctionTiming("mod.sum", 0),
        LineTiming("mod.f", 2, 4, 17),
        MemoryDelta("mod.memory", -4),
        LineAllocation("mod.f", 3, 2, -5),
    ],
)
def test_record_round_trip(a_record: ProfileRecord) -> None:
    """Preserve record type and values through a single JSON line."""
    line = encode_record(a_record)
    assert line.count("\n") == 1
    assert decode_record(line) == ("success", a_record)


@pytest.mark.parametrize(
    "a_line",
    [
        '{"version":1',
        "{broken}\n",
        '{"version":2,"function":"mod.f","kind":"function_time","elapsed_ns":1}\n',
        '{"version":true,"function":"mod.f","kind":"function_time","elapsed_ns":1}\n',
        '{"version":1,"function":"mod.f","kind":"function_time","elapsed_ns":true}\n',
        '{"version":1,"function":"mod.f","kind":"function_time","elapsed_ns":-1}\n',
    ],
)
def test_bad_record(a_line: str) -> None:
    """Reject interrupted writes, unsupported versions and invalid fields."""
    status, record = decode_record(a_line)
    assert status != "success"
    assert record is None
