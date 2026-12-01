"""Measure traced Python allocation deltas and shallow object sizes."""

from collections.abc import Callable, Iterable
from contextlib import suppress
from functools import wraps
from sys import getsizeof
from tracemalloc import get_traced_memory, is_tracing
from typing import Protocol

from chekad.domain import MemoryDelta


class _NamedFunction[**P, R](Protocol):
    __module__: str
    __qualname__: str

    def __call__(self, *a_args: P.args, **a_kwargs: P.kwargs) -> R: ...


def _report(a_status: Callable[[str], None] | None, a_message: str) -> None:
    if a_status is not None:
        # User callbacks may throw any ordinary exception.
        with suppress(Exception):
            a_status(a_message)


def measure_allocations[**P, R](
    a_function: _NamedFunction[P, R],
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
                _report(a_status, "Allocation measurement requires active tracemalloc")
            else:
                delta = get_traced_memory()[0] - start
                delivered = False
                with suppress(Exception):
                    a_sink(MemoryDelta(name, delta))
                    delivered = True
                if not delivered:
                    _report(a_status, "Allocation sink failed")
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
