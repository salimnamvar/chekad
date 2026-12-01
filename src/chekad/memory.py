"""Measure traced Python allocation deltas and shallow object sizes."""

from collections import deque
from collections.abc import Callable, Iterable
from contextlib import suppress
from functools import wraps
from sys import getsizeof
from tracemalloc import get_traced_memory, is_tracing
from typing import TypeGuard

from chekad.domain import AttributeChange, AttributeProfile, LineAllocation, MemoryDelta
from chekad.instrumentation import NamedFunction, PythonFunction, profile_lines, report_failure


def measure_allocations[**P, R](
    a_function: NamedFunction[P, R],
    a_sink: Callable[[MemoryDelta], None],
    *,
    a_status: Callable[[str], None] | None = None,
) -> Callable[P, R]:
    """Wrap a synchronous call and emit its net traced allocation delta.

    Args:
        a_function: Synchronous function running inside caller-owned tracemalloc.
        a_sink: Callback receiving a process-wide, signed byte delta.
        a_status: Optional callback for unavailable tracing or sink failures.

    Returns:
        A callable preserving the application's result and exceptions.
    """
    name = f"{a_function.__module__}.{a_function.__qualname__}"

    @wraps(a_function)
    def measured(*a_args: P.args, **a_kwargs: P.kwargs) -> R:
        start = get_traced_memory()[0] if is_tracing() else None
        try:
            result = a_function(*a_args, **a_kwargs)
        finally:
            if start is None or not is_tracing():
                report_failure(a_status, "Allocation measurement requires active tracemalloc")
            else:
                delta = get_traced_memory()[0] - start
                delivered = False
                with suppress(Exception):
                    a_sink(MemoryDelta(name, delta))
                    delivered = True
                if not delivered:
                    report_failure(a_status, "Allocation sink failed")
        return result

    return measured


def shallow_size(a_objects: Iterable[object]) -> tuple[str, int | None]:
    """Sum shallow object sizes in bytes, counting each identity once.

    Args:
        a_objects: Explicit objects to size. Referenced children are excluded.

    Returns:
        Status and total bytes, or a diagnostic and no size.
    """
    msg = "Object sizing failed"
    total = None
    # Iteration and __sizeof__ may invoke application code.
    with suppress(Exception):
        unique = {id(value): value for value in a_objects}
        total = sum(getsizeof(value) for value in unique.values())
        msg = "success"
    return msg, total


def measure_line_allocations[**P, R](
    a_function: PythonFunction[P, R],
    a_sink: Callable[[LineAllocation], None],
    *,
    a_status: Callable[[str], None] | None = None,
) -> Callable[P, R]:
    """Sample signed process-wide traced byte changes at synchronous line boundaries."""
    name = f"{a_function.__module__}.{a_function.__qualname__}"

    def sample() -> int | None:
        return get_traced_memory()[0] if is_tracing() else None

    def emit(a_line: int, a_hits: int, a_delta: int) -> None:
        a_sink(LineAllocation(name, a_line, a_hits, a_delta))

    return profile_lines(a_function, sample, emit, a_status, a_monotonic=False)


def _plain_dict(a_value: object) -> TypeGuard[dict[object, object]]:
    return type(a_value) is dict


def _plain_container(a_value: object) -> TypeGuard[Iterable[object]]:
    return type(a_value) in (list, tuple, set, frozenset, deque)


def deep_size(a_objects: Iterable[object]) -> tuple[str, int | None]:
    """Measure explicit roots and reachable contents of supported containers.

    Traverses exact dict, list, tuple, set, frozenset and deque instances.
    Other values are leaves. A reachable object contributes once across all roots.

    Args:
        a_objects: Explicit roots to traverse.

    Returns:
        Status and estimated reachable bytes, or a diagnostic and no size.
    """
    msg = "Deep object sizing failed"
    total = None
    # The root iterable and leaf __sizeof__ implementations can run arbitrary application code.
    with suppress(Exception):
        pending = list(a_objects)
        visited: dict[int, object] = {}
        size = 0
        while pending:
            value = pending.pop()
            identity = id(value)
            if identity not in visited:
                visited[identity] = value
                size += getsizeof(value)
                if _plain_dict(value):
                    pending.extend(value.keys())
                    pending.extend(value.values())
                elif _plain_container(value):
                    pending.extend(value)
        total = size
        msg = "success"
    return msg, total


type _AttributeSnapshot = tuple[int, dict[str, int]]


def _attribute_snapshot(a_instance: object) -> tuple[str, _AttributeSnapshot | None]:
    msg = "success"
    result = None
    namespace: object = None
    # Reading __dict__ may call application code.
    with suppress(Exception):
        namespace = vars(a_instance)
    b_continue = True
    if not _plain_dict(namespace):
        msg = "Attribute measurement requires an instance dictionary"
    else:
        attributes = tuple(namespace.items())
        sizes: dict[str, int] = {}
        for name, value in attributes:
            if type(name) is not str:
                msg = "Attribute measurement found a non-string attribute name"
                b_continue = False
                break
            msg, size = deep_size((value,))
            if size is None:
                msg = f"Could not size attribute {name!r}: {msg}"
                b_continue = False
                break
            sizes[name] = size
        if b_continue:
            msg, total = deep_size(value for _, value in attributes)
            if total is not None:
                result = (total, sizes)
    return msg, result


def _finish_attribute_profile(
    a_instance: object,
    a_target: str,
    a_before: _AttributeSnapshot,
    a_sink: Callable[[AttributeProfile], None],
    a_status: Callable[[str], None] | None,
) -> None:
    msg, after = _attribute_snapshot(a_instance)
    if after is None:
        report_failure(a_status, f"After call: {msg}")
    else:
        before_total, before_sizes = a_before
        after_total, after_sizes = after
        changes = tuple(
            AttributeChange(name, before_sizes.get(name), after_sizes.get(name))
            for name in sorted(before_sizes.keys() | after_sizes.keys())
            if before_sizes.get(name) != after_sizes.get(name)
        )
        delivered = False
        with suppress(Exception):
            a_sink(AttributeProfile(a_target, before_total, after_total, changes))
            delivered = True
        if not delivered:
            report_failure(a_status, "Attribute measurement sink failed")


def measure_attribute_changes[**P, R](
    a_function: NamedFunction[P, R],
    a_instance: object,
    a_sink: Callable[[AttributeProfile], None],
    *,
    a_status: Callable[[str], None] | None = None,
) -> Callable[P, R]:
    """Compare one object's attribute sizes before and after a synchronous call.

    Args:
        a_function: Regular synchronous function, including bound methods.
        a_instance: Explicit object whose instance dictionary is measured.
        a_sink: Callback receiving changed attributes and aggregate sizes.
        a_status: Optional callback for snapshot and delivery diagnostics.

    Returns:
        A callable preserving the application's result and exceptions.
    """
    target = f"{a_function.__module__}.{a_function.__qualname__}"

    @wraps(a_function)
    def measured(*a_args: P.args, **a_kwargs: P.kwargs) -> R:
        msg, before = _attribute_snapshot(a_instance)
        if before is None:
            report_failure(a_status, f"Before call: {msg}")
        try:
            result = a_function(*a_args, **a_kwargs)
        finally:
            if before is not None:
                _finish_attribute_profile(a_instance, target, before, a_sink, a_status)
        return result

    return measured
