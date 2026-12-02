"""Profile a workload and query its saved timings using Python 3.13."""

import argparse
from pathlib import Path
from resource import RUSAGE_SELF, getrusage
from threading import get_ident
from time import perf_counter, time_ns
from uuid import uuid4

import duckdb

from chekad.domain import FunctionTiming
from chekad.duckdb_recording import DuckDBRecorder, Measurement
from chekad.timing import time_function


def workload() -> int:
    """Run a short application operation."""
    return sum(range(100))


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
    thread = get_ident()

    def record(a_timing: FunctionTiming) -> None:
        observation = Measurement(
            a_timing.function,
            "example-v1",
            uuid4(),
            None,
            thread,
            None,
            time_ns(),
            "elapsed",
            "ns",
            "inclusive monotonic elapsed",
            "function",
            a_timing.elapsed_ns,
        )
        status, _ = recorder.append(observation)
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
                if msg != "success":
                    raise SystemExit(msg)
    finally:
        msg, _ = recorder.close()
    if msg != "success":
        raise SystemExit(msg)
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
