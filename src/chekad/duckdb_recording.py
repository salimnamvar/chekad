"""Persist typed measurements using a bounded, explicitly flushed DuckDB writer."""

from __future__ import annotations

from dataclasses import dataclass
from os import getpid
from pathlib import Path
from threading import get_ident
from time import time_ns
from typing import Literal
from uuid import UUID, uuid4

import duckdb

from chekad.domain import RegularTimingObservation

type MeasurementKind = Literal[
    "elapsed",
    "hits",
    "allocation_delta",
    "calls",
    "recursive_calls",
    "self_time",
    "cumulative_time",
    "before_size",
    "after_size",
]


@dataclass(frozen=True, slots=True)
class Measurement:
    """One scalar observation with caller-supplied attribution and capture time."""

    target: str
    source_version: str
    invocation: UUID | None
    parent: UUID | None
    thread: int
    task: str | None
    timestamp_ns: int
    kind: MeasurementKind
    unit: Literal["ns", "bytes", "count"]
    semantics: str
    scope: Literal["function", "line", "process", "call", "object", "attribute"]
    value: int
    source_file: str | None = None
    line: int | None = None
    subject: str | None = None

    def parameters(self) -> tuple[object, ...]:
        """Return values in database column order."""
        return (
            self.target,
            self.source_version,
            self.invocation,
            self.parent,
            self.thread,
            self.task,
            self.timestamp_ns,
            self.kind,
            self.unit,
            self.semantics,
            self.scope,
            self.value,
            self.source_file,
            self.line,
            self.subject,
        )


_SCHEMA = """
CREATE TABLE IF NOT EXISTS chekad_sessions (
    session UUID PRIMARY KEY, process BIGINT NOT NULL, started_ns BIGINT NOT NULL,
    committed BIGINT NOT NULL DEFAULT 0, rejected BIGINT NOT NULL DEFAULT 0,
    state ENUM ('open', 'complete', 'incomplete') NOT NULL DEFAULT 'open'
);
CREATE TABLE IF NOT EXISTS chekad_measurements (
    session UUID NOT NULL, sequence BIGINT NOT NULL, target VARCHAR NOT NULL,
    source_version VARCHAR NOT NULL, invocation UUID, parent UUID,
    thread UBIGINT NOT NULL, task VARCHAR, timestamp_ns BIGINT NOT NULL,
    kind ENUM ('elapsed', 'hits', 'allocation_delta', 'calls', 'recursive_calls',
               'self_time', 'cumulative_time', 'before_size', 'after_size') NOT NULL,
    unit ENUM ('ns', 'bytes', 'count') NOT NULL, semantics VARCHAR NOT NULL,
    scope ENUM ('function', 'line', 'process', 'call', 'object', 'attribute') NOT NULL,
    value BIGINT NOT NULL, source_file VARCHAR, line INTEGER, subject VARCHAR
)
"""

_INSERT = """
INSERT INTO chekad_measurements
SELECT ?, unnest(?::BIGINT[]), unnest(?::VARCHAR[]), unnest(?::VARCHAR[]),
       unnest(?::UUID[]), unnest(?::UUID[]), unnest(?::UBIGINT[]), unnest(?::VARCHAR[]),
       unnest(?::BIGINT[]), unnest(?::VARCHAR[]), unnest(?::VARCHAR[]),
       unnest(?::VARCHAR[]), unnest(?::VARCHAR[]), unnest(?::BIGINT[]),
       unnest(?::VARCHAR[]), unnest(?::INTEGER[]), unnest(?::VARCHAR[])
"""


class DuckDBRecorder:
    """Own one session on its creating process and thread.

    Construct with open. Append only queues observations. Flush from application
    boundaries outside instrumentation callbacks. A failed write seals the writer.
    """

    def __init__(self, a_connection: duckdb.DuckDBPyConnection, a_session: UUID, a_capacity: int) -> None:
        """Initialize a writer for an existing session."""
        self._connection = a_connection
        self._session = a_session
        self._capacity = a_capacity
        self._owner = (getpid(), get_ident())
        self._pending: list[Measurement] = []
        self._committed = 0
        self._rejected = 0
        self._closed = False
        self._failure = ""

    @property
    def session(self) -> UUID:
        """Return the database session identity."""
        return self._session

    @classmethod
    def open(cls, a_path: Path, a_capacity: int = 4096) -> tuple[str, DuckDBRecorder | None]:
        """Open a database and create a version-one recording session."""
        msg = "success"
        result = None
        connection = None
        if a_capacity <= 0:
            msg = "Recording capacity must be positive"
        else:
            try:
                connection = duckdb.connect(str(a_path), config={"threads": 1})
                connection.execute("CREATE TABLE IF NOT EXISTS chekad_schema (version INTEGER PRIMARY KEY)")
                if not connection.execute("SELECT version FROM chekad_schema").fetchall():
                    connection.execute("INSERT INTO chekad_schema VALUES (1) ON CONFLICT DO NOTHING")
                if connection.execute("SELECT version FROM chekad_schema").fetchall() == [(1,)]:
                    connection.execute(_SCHEMA)
                    session = uuid4()
                    connection.execute(
                        "INSERT INTO chekad_sessions (session, process, started_ns) VALUES (?, ?, ?)",
                        [session, getpid(), time_ns()],
                    )
                    result = cls(connection, session, a_capacity)
                else:
                    msg = "Unsupported DuckDB recording schema"
            except duckdb.Error as error:
                msg = f"Cannot open DuckDB recording: {error}"
        if result is None and connection is not None:
            connection.close()
        return msg, result

    def _status(self) -> str:
        msg = "success"
        if self._owner != (getpid(), get_ident()):
            msg = "DuckDB recorder belongs to another process or thread"
        elif self._closed:
            msg = "DuckDB recorder is closed"
        return msg

    def append(self, a_measurement: Measurement) -> tuple[str, None]:
        """Queue an observation or report explicit loss when the buffer is full."""
        msg = self._status()
        if msg == "success":
            if self._failure:
                msg = self._failure
                self._rejected += 1
            elif len(self._pending) >= self._capacity:
                msg = "DuckDB recording buffer is full"
                self._rejected += 1
            else:
                self._pending.append(a_measurement)
        return msg, None

    def append_timing(self, a_observation: RegularTimingObservation) -> tuple[str, None]:
        """Map a regular function timing to the version-one recording columns."""
        msg = self._status()
        if msg == "success":
            if a_observation.session != self._session or a_observation.context.process != self._owner[0]:
                msg = "Timing observation belongs to another session or process"
            elif (
                max(a_observation.captured_ns, a_observation.elapsed_ns) >= 2**63
                or a_observation.context.thread >= 2**64
                or (a_observation.target.line or 0) >= 2**31
            ):
                msg = "Timing observation exceeds DuckDB version-one integer bounds"
                self._rejected += 1
            else:
                target = a_observation.target
                msg, _ = self.append(
                    Measurement(
                        target.name,
                        target.revision,
                        a_observation.invocation,
                        a_observation.parent,
                        a_observation.context.thread,
                        a_observation.context.task,
                        a_observation.captured_ns,
                        "elapsed",
                        "ns",
                        a_observation.metric.value,
                        "function",
                        a_observation.elapsed_ns,
                        target.file,
                        target.line,
                        target.kind if target.kind == "method" else None,
                    )
                )
        return msg, None

    def _write_batch(self) -> None:
        self._connection.execute("BEGIN TRANSACTION")
        if self._pending:
            rows = (
                (sequence, *measurement.parameters())
                for sequence, measurement in enumerate(self._pending, self._committed)
            )
            self._connection.execute(_INSERT, [self._session, *map(list, zip(*rows, strict=True))])
        self._connection.execute(
            "UPDATE chekad_sessions SET committed = ?, rejected = ? WHERE session = ?",
            [self._committed + len(self._pending), self._rejected, self._session],
        )
        self._connection.execute("COMMIT")
        self._committed += len(self._pending)
        self._pending.clear()

    def flush(self) -> tuple[str, None]:
        """Write pending observations and progress counters atomically."""
        msg = self._status()
        if msg == "success":
            if self._failure:
                msg = self._failure
            else:
                try:
                    self._write_batch()
                except duckdb.Error as error:
                    msg = f"Cannot flush DuckDB recording: {error}"
                    self._failure = msg
                    try:
                        self._connection.execute("ROLLBACK")
                    except duckdb.Error as rollback_error:
                        msg = f"{msg}. Rollback failed: {rollback_error}"
                        self._failure = msg
        return msg, None

    def close(self) -> tuple[str, None]:
        """Flush and close the session, preserving explicit completeness status."""
        msg = self._status()
        if msg == "success":
            msg, _ = self.flush()
            state = "complete" if msg == "success" and not self._rejected else "incomplete"
            try:
                self._connection.execute(
                    "UPDATE chekad_sessions SET state = ?, rejected = ? WHERE session = ?",
                    [state, self._rejected + len(self._pending), self._session],
                )
            except duckdb.Error as error:
                msg = f"Cannot finalize DuckDB session: {error}. Flush status: {msg}"
            try:
                self._connection.close()
            except duckdb.Error as error:
                msg = f"Cannot close DuckDB recorder: {error}. Finalization status: {msg}"
            self._closed = True
            self._pending.clear()
            if msg == "success" and self._rejected:
                msg = f"DuckDB recording incomplete: {self._rejected} observations rejected"
        return msg, None
