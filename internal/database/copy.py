"""Python port of internal/database/copy.go.

Provides ``CopyInsert`` and ``CopyUpsert`` (instance methods on ``DB``),
plus ``RowItem`` and ``CopyFromChan`` for streaming row sources.

The implementation uses ``psycopg``'s ``copy()`` interface rather than
pgx's ``CopyFrom``, but the public surface mirrors the Go API.
"""
from __future__ import annotations

import queue as _queue
import time
from dataclasses import dataclass, field
from typing import Any, Iterable, Iterator, List, Optional, Sequence

import psycopg

from internal import derrors as _derrors
from internal import log as _log
from internal.database import database as _db
from internal.database import logging as _logging


@dataclass
class RowItem:
    """A row of values or an error (mirrors Go ``RowItem``)."""

    Values: List[Any] = field(default_factory=list)
    Err: Optional[BaseException] = None


class CopyFromSource:
    """Protocol mirroring pgx.CopyFromSource."""

    def Next(self) -> bool:  # pragma: no cover - abstract
        raise NotImplementedError

    def Values(self) -> "tuple[List[Any], Optional[BaseException]]":  # pragma: no cover
        raise NotImplementedError

    def Err(self) -> Optional[BaseException]:  # pragma: no cover
        raise NotImplementedError


class _ChanCopySource(CopyFromSource):
    def __init__(self, c: "_queue.Queue[RowItem]") -> None:
        self._c = c
        self._next = RowItem()

    def Next(self) -> bool:
        if self._next.Err is not None:
            return False
        item = self._c.get()
        if item is None:
            return False
        self._next = item
        return True

    def Values(self) -> "tuple[List[Any], Optional[BaseException]]":
        return self._next.Values, self._next.Err

    def Err(self) -> Optional[BaseException]:
        return self._next.Err


def CopyFromChan(c: "_queue.Queue[RowItem]") -> CopyFromSource:
    """Build a ``CopyFromSource`` whose rows come from a queue.

    The producer should ``put(None)`` to signal end of stream.
    """
    return _ChanCopySource(c)


def _iter_source(src: CopyFromSource) -> Iterator[List[Any]]:
    while src.Next():
        values, err = src.Values()
        if err is not None:
            raise err
        yield values
    if src.Err() is not None:
        raise src.Err()


def _copy(self: "_db.DB", ctx: Any, table: str, columns: List[str],
          src: CopyFromSource, drop_column: str, conflict_action: str) -> Optional[BaseException]:
    if not self.InTransaction():
        return RuntimeError("not in a transaction")

    conn = self._tx_conn  # we know we're in a tx
    if conn is None:
        return RuntimeError("not in a transaction")

    try:
        temp_table = f"__{table}_copy"
        stmt = (
            f"DROP TABLE IF EXISTS {temp_table};"
            f"CREATE TEMP TABLE {temp_table} (LIKE {table}) ON COMMIT DROP;"
        )
        if drop_column:
            stmt += f"ALTER TABLE {temp_table} DROP COLUMN {drop_column};"
        with conn.cursor() as cur:
            cur.execute(stmt)

        start = time.monotonic()
        col_list = ", ".join(columns)
        copy_sql = f"COPY {temp_table} ({col_list}) FROM STDIN"
        n = 0
        with conn.cursor() as cur:
            with cur.copy(copy_sql) as copier:
                for row in _iter_source(src):
                    copier.write_row(row)
                    n += 1
        if not _logging.QueryLoggingDisabled:
            _log.Debugf(ctx, "DB.copy(%r): copied %d rows in %s", table, n,
                         time.monotonic() - start)

        query = f"INSERT INTO {table} ({col_list}) SELECT {col_list} FROM {temp_table} {conflict_action}"
        log_done = _logging.logQuery(ctx, query, [], self.instanceID, self.IsRetryable())
        start = time.monotonic()
        try:
            with conn.cursor() as cur:
                cur.execute(query)
                rows_affected = cur.rowcount
            log_done(None)
        except BaseException as e:
            log_done(e)
            return e
        if not _logging.QueryLoggingDisabled:
            _log.Debugf(ctx, "DB.copy(%r): affected %d rows in %s", table,
                         rows_affected, time.monotonic() - start)
        return None
    except BaseException as e:
        return e


def CopyInsert(self: "_db.DB", ctx: Any, table: str, columns: List[str],
                src: CopyFromSource, drop_column: str) -> Optional[BaseException]:
    err = _copy(self, ctx, table, columns, src, drop_column, "")
    if err is not None:
        return RuntimeError(f"CopyInsert({table!r}): {err}")
    return None


def CopyUpsert(self: "_db.DB", ctx: Any, table: str, columns: List[str],
                src: CopyFromSource, conflict_columns: List[str],
                drop_column: str) -> Optional[BaseException]:
    err = _copy(self, ctx, table, columns, src, drop_column,
                _db.buildUpsertConflictAction(columns, conflict_columns))
    if err is not None:
        return RuntimeError(f"CopyUpsert({table!r}): {err}")
    return None


def WithPGXConn(self: "_db.DB", f) -> Optional[BaseException]:
    """Compatibility shim: psycopg uses libpq-based ``Connection`` directly.

    Calls *f* with the underlying ``psycopg.Connection`` if currently in a
    transaction; otherwise returns an error.
    """
    if not self.InTransaction():
        return RuntimeError("not in a transaction")
    try:
        return f(self._tx_conn)
    except BaseException as e:
        return e


# Attach as DB methods to mirror Go's receiver-style API.
_db.DB.CopyInsert = CopyInsert  # type: ignore[attr-defined]
_db.DB.CopyUpsert = CopyUpsert  # type: ignore[attr-defined]
_db.DB.WithPGXConn = WithPGXConn  # type: ignore[attr-defined]
