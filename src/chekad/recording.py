"""Encode and decode versioned JSON Lines profiling records."""

import json

from chekad.domain import FunctionTiming, LineAllocation, LineTiming, MemoryDelta

type ProfileRecord = FunctionTiming | LineTiming | MemoryDelta | LineAllocation


def encode_record(a_record: ProfileRecord) -> str:
    """Return one newline-terminated version-one JSON record."""
    match a_record:
        case FunctionTiming(function, elapsed):
            fields = {"kind": "function_time", "function": function, "elapsed_ns": elapsed}
        case LineTiming(function, line, hits, elapsed):
            fields = {"kind": "line_time", "function": function, "line": line, "hits": hits, "elapsed_ns": elapsed}
        case LineAllocation(function, line, hits, delta):
            fields = {"kind": "line_allocation", "function": function, "line": line, "hits": hits, "delta_bytes": delta}
        case MemoryDelta(function, delta):
            fields = {"kind": "allocation_delta", "function": function, "delta_bytes": delta}
    return json.dumps({"version": 1, **fields}, ensure_ascii=True, separators=(",", ":")) + "\n"


def _decode_fields(a_value: object, a_function: str) -> ProfileRecord | None:
    result: ProfileRecord | None = None
    match a_value:
        case {"kind": "function_time", "elapsed_ns": int(elapsed)} if type(elapsed) is int and elapsed >= 0:
            result = FunctionTiming(a_function, elapsed)
        case {"kind": "line_time", "line": int(line), "hits": int(hits), "elapsed_ns": int(elapsed)} if (
            type(line) is int and line > 0 and type(hits) is int and hits > 0 and type(elapsed) is int and elapsed >= 0
        ):
            result = LineTiming(a_function, line, hits, elapsed)
        case {"kind": "line_allocation", "line": int(line), "hits": int(hits), "delta_bytes": int(delta)} if (
            type(line) is int and line > 0 and type(hits) is int and hits > 0 and type(delta) is int
        ):
            result = LineAllocation(a_function, line, hits, delta)
        case {"kind": "allocation_delta", "delta_bytes": int(delta)} if type(delta) is int:
            result = MemoryDelta(a_function, delta)
        case _:
            pass
    return result


def decode_record(a_line: str) -> tuple[str, ProfileRecord | None]:
    """Decode a whole record, returning a diagnostic for invalid or truncated data."""
    msg = "success"
    result: ProfileRecord | None = None
    b_continue = a_line.endswith("\n")
    if not b_continue:
        msg = "Incomplete profiling record"

    value: object = None
    if b_continue:
        try:
            value = json.loads(a_line)
        except (ValueError, RecursionError):
            msg = "Invalid profiling record JSON"
            b_continue = False

    if b_continue:
        match value:
            case {"version": int(version), "function": str(function)} if type(version) is int and version == 1:
                result = _decode_fields(value, function) if function else None
                if result is None:
                    msg = "Invalid profiling record fields"
            case _:
                msg = "Unsupported profiling record envelope or version"
    return msg, result
