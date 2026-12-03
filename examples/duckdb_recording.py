"""Profile a workload and query its saved timings using Python 3.13."""

import argparse
from os import getpid
from pathlib import Path
from resource import RUSAGE_SELF, getrusage
from threading import get_ident
from time import perf_counter, time_ns
from uuid import uuid4

import duckdb

from chekad.domain import ExecutionContext, FunctionTiming, RegularTimingObservation, SourceTarget, TargetKind
from chekad.duckdb_recording import DuckDBRecorder
from chekad.timing import time_function


def workload() -> int:
    """Run a short application operation."""
    return sum(range(100))


def require_success(a_status: str) -> None:
    """Stop the command-line example when recording fails."""
    if a_status != "success":
        raise SystemExit(a_status)


def run(a_path: Path, a_count: int) -> None:
    """Record each invocation and report baseline, throughput and query metrics."""
    started = perf_counter()
    for _ in range(a_count):
        workload()
    baseline = perf_counter() - started

    capacity = 8192
    msg, recorder = DuckDBRecorder.open(a_path, capacity)
    if recorder is None:
        raise SystemExit(msg)
    diagnostics: list[str] = []
    context = ExecutionContext(getpid(), get_ident())
    target = SourceTarget(TargetKind.FUNCTION, f"{workload.__module__}.{workload.__qualname__}", "example-v1")

    def record(a_timing: FunctionTiming) -> None:
        status, observation = RegularTimingObservation.from_timing(
            a_timing,
            a_session=recorder.session,
            a_invocation=uuid4(),
            a_target=target,
            a_context=context,
            a_captured_ns=time_ns(),
        )
        if observation is not None:
            status, _ = recorder.append_timing(observation)
        if status != "success":
            diagnostics.append(status)

    measured = time_function(workload, record, a_status=diagnostics.append)
    started = perf_counter()
    try:
        for index in range(a_count):
            measured()
            if diagnostics:
                raise SystemExit(diagnostics[0])
            if (index + 1) % capacity == 0:
                msg, _ = recorder.flush()
                require_success(msg)
    finally:
        msg, _ = recorder.close()
    require_success(msg)
    elapsed = perf_counter() - started

    with duckdb.connect(str(a_path), read_only=True, config={"threads": 1}) as connection:
        started = perf_counter()
        results = connection.execute(
            """
            SELECT count(*), avg(value), max(value)
            FROM chekad_measurements WHERE session = ? AND kind = 'elapsed'
            """,
            [recorder.session],
        ).fetchall()
        query = perf_counter() - started
    print(f"Count, average ns, max ns: {results}")
    print(f"Baseline {baseline:.6f} s, recording {elapsed:.6f} s, rate {a_count / elapsed:.0f} rows/s")
    print(f"Query {query:.6f} s, file {a_path.stat().st_size} bytes, peak RSS {getrusage(RUSAGE_SELF).ru_maxrss}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--count", type=int, default=10_000)
    args = parser.parse_args()
    run(args.database, args.count)
