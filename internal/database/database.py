"""Python port of internal/database/database.go.

Wraps a Postgres connection pool with helpers that mirror the Go
``database.DB`` API:

    DB, Open, New, Underlying, SetPoolSettings, Ping, InTransaction,
    IsRetryable, Close, Exec, Query, QueryRow, Prepare, RunQuery,
    RunQueryIncrementally, Transact, MaxRetries, BulkInsert,
    BulkInsertReturning, BulkUpsert, BulkUpsertReturning, BulkUpdate,
    Collect1, NullIsEmpty.

Built on top of ``psycopg`` (psycopg3) for a synchronous API that matches
Go's blocking style.
"""
from __future__ import annotations

import datetime
import re
import threading
import time
from contextlib import contextmanager
from typing import Any, Callable, List, Optional, Sequence, Tuple

import psycopg
from psycopg import sql as _psql

from internal import derrors as _derrors
from internal import log as _log


OnConflictDoNothing = "ON CONFLICT DO NOTHING"


# Mirrors sql.IsolationLevel constants used in the codebase.
class IsolationLevel:
    Default = "DEFAULT"
    ReadCommitted = "READ COMMITTED"
    RepeatableRead = "REPEATABLE READ"
    Serializable = "SERIALIZABLE"


# Convenience aliases matching ``sql.LevelDefault``, ``sql.LevelRepeatableRead``,
# and ``sql.LevelSerializable`` strings used in the codebase.
LevelDefault = IsolationLevel.Default
LevelReadCommitted = IsolationLevel.ReadCommitted
LevelRepeatableRead = IsolationLevel.RepeatableRead
LevelSerializable = IsolationLevel.Serializable


def isRetryable(iso: str) -> bool:
    return iso in (LevelRepeatableRead, LevelSerializable)


_password_re = re.compile(r"password=\S+")


def redactPassword(dbinfo: str) -> str:
    return _password_re.sub("password=REDACTED", dbinfo)


_serializationFailureCode = "40001"


def isSerializationFailure(err: Optional[BaseException]) -> bool:
    if err is None:
        return False
    code = getattr(err, "sqlstate", None) or getattr(err, "pgcode", None)
    if code == _serializationFailureCode:
        return True
    msg = str(err)
    return _serializationFailureCode in msg


def _go_to_psycopg_conninfo(dbinfo: str) -> str:
    """Translate Go ``user='x' password='y' host='z' ...`` style to libpq form.

    The Go config produces a conninfo string with single-quoted values; psycopg
    accepts the same libpq-style key=value string but does not require quotes.
    Pass through as-is — libpq parses it.
    """
    return dbinfo


class DB:
    """Wraps a Postgres connection pool with logged Exec/Query/Transact methods."""

    def __init__(
        self,
        conn_factory: Callable[[], psycopg.Connection],
        instance_id: str,
        *,
        tx_conn: Optional[psycopg.Connection] = None,
        tx_iso: Optional[str] = None,
    ) -> None:
        self._conn_factory = conn_factory
        self.instanceID = instance_id
        self._tx_conn = tx_conn
        self._tx_iso = tx_iso
        self._mu = threading.Lock()
        self._max_retries = 0

    @classmethod
    def _from_conn_factory(cls, conn_factory: Callable[[], psycopg.Connection], instance_id: str) -> "DB":
        return cls(conn_factory, instance_id)

    def Underlying(self) -> Any:
        """Return the underlying connection factory.

        The Go code returns ``*sql.DB``; we return the factory because Python's
        psycopg connection model is per-connection rather than a true ``DB``.
        """
        return self._conn_factory

    def SetPoolSettings(self, max_open: int, max_idle: int,
                         max_lifetime: datetime.timedelta,
                         max_idle_time: datetime.timedelta) -> None:
        """No-op for the simple per-call connection model.

        psycopg supports pooling via ``psycopg_pool``; if a real pool is
        attached to ``self._conn_factory``, it is responsible for these limits.
        """
        # Honour the Go warning when maxIdle > maxOpen.
        if max_open > 0 and max_idle > max_open:
            _log.Warningf(None, "SetPoolSettings: maxIdle (%d) > maxOpen (%d); capping maxIdle to maxOpen",
                          max_idle, max_open)

    def Ping(self) -> Optional[BaseException]:
        try:
            with self._acquire_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
                    cur.fetchone()
            return None
        except BaseException as e:
            return e

    def InTransaction(self) -> bool:
        return self._tx_conn is not None

    def IsRetryable(self) -> bool:
        return self._tx_conn is not None and isRetryable(self._tx_iso or "")

    def Close(self) -> Optional[BaseException]:
        # Closing is delegated to the pool/factory owner.
        if self._tx_conn is not None:
            try:
                self._tx_conn.close()
                return None
            except BaseException as e:
                return e
        return None

    @contextmanager
    def _acquire_conn(self):
        """Yield a connection: in a transaction, the bound conn; otherwise a fresh one."""
        if self._tx_conn is not None:
            yield self._tx_conn
            return
        conn = self._conn_factory()
        try:
            yield conn
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def MaxRetries(self) -> int:
        with self._mu:
            return self._max_retries

    # --- Exec / Query --------------------------------------------------------

    def Exec(self, ctx: Any, query: str, *args: Any) -> Tuple[int, Optional[BaseException]]:
        from internal.database import logging as _logging
        log_done = _logging.logQuery(ctx, query, args, self.instanceID, self.IsRetryable())
        try:
            with self._acquire_conn() as conn:
                with conn.cursor() as cur:
                    cur.execute(query, args)
                    rowcount = cur.rowcount
                    if self._tx_conn is None:
                        conn.commit()
            log_done(None)
            return rowcount, None
        except BaseException as e:
            log_done(e)
            return 0, e

    def Query(self, ctx: Any, query: str, *args: Any) -> Tuple[Optional["Rows"], Optional[BaseException]]:
        from internal.database import logging as _logging
        log_done = _logging.logQuery(ctx, query, args, self.instanceID, self.IsRetryable())
        try:
            if self._tx_conn is not None:
                cur = self._tx_conn.cursor()
                cur.execute(query, args)
                rows = Rows(cur, owns_conn=False, conn=None, log_done=log_done)
            else:
                conn = self._conn_factory()
                cur = conn.cursor()
                cur.execute(query, args)
                rows = Rows(cur, owns_conn=True, conn=conn, log_done=log_done)
            return rows, None
        except BaseException as e:
            log_done(e)
            return None, e

    def QueryRow(self, ctx: Any, query: str, *args: Any) -> "Row":
        rows, err = self.Query(ctx, query, *args)
        return Row(rows, err)

    def RunQuery(self, ctx: Any, query: str, f: Callable[["Rows"], Optional[BaseException]], *params: Any) -> Optional[BaseException]:
        rows, err = self.Query(ctx, query, *params)
        if err is not None:
            return err
        try:
            while rows.Next():
                err = f(rows)
                if err is not None:
                    return err
            return rows.Err()
        finally:
            rows.Close()

    def RunQueryIncrementally(self, ctx: Any, query: str, batch_size: int,
                              f: Callable[["Rows"], Optional[BaseException]],
                              *params: Any) -> Optional[BaseException]:
        def in_tx(tx: "DB") -> Optional[BaseException]:
            _, err = tx.Exec(ctx, f"DECLARE c CURSOR FOR {query}", *params)
            if err is not None:
                return err
            while True:
                rows, err = tx.Query(ctx, f"FETCH {batch_size} FROM c")
                if err is not None:
                    return err
                n = 0
                try:
                    while rows.Next():
                        n += 1
                        e = f(rows)
                        if e is not None:
                            return e
                finally:
                    rows.Close()
                if n == 0:
                    return None

        return self.Transact(ctx, LevelDefault, in_tx)

    def Transact(self, ctx: Any, iso: str,
                 tx_func: Callable[["DB"], Optional[BaseException]]) -> Optional[BaseException]:
        if isRetryable(iso):
            return self._transact_with_retry(ctx, iso, tx_func)
        return self._transact(ctx, iso, tx_func)

    def _transact_with_retry(self, ctx: Any, iso: str,
                              tx_func: Callable[["DB"], Optional[BaseException]]) -> Optional[BaseException]:
        max_retries = 20
        sleep_dur = 0.125
        err: Optional[BaseException] = None
        for i in range(max_retries + 1):
            err = self._transact(ctx, iso, tx_func)
            if isSerializationFailure(err):
                with self._mu:
                    if i > self._max_retries:
                        self._max_retries = i
                _log.Debugf(ctx, "serialization failure; retrying after %s", sleep_dur)
                time.sleep(sleep_dur)
                sleep_dur *= 2
                continue
            return err
        return RuntimeError(f"reached max number of tries due to serialization failure ({max_retries})")

    def _transact(self, ctx: Any, iso: str,
                   tx_func: Callable[["DB"], Optional[BaseException]]) -> Optional[BaseException]:
        if self.InTransaction():
            return RuntimeError("a DB Transact function was called on a DB already in a transaction")
        conn = self._conn_factory()
        try:
            if iso != LevelDefault:
                conn.execute(f"SET TRANSACTION ISOLATION LEVEL {iso}")
            tx_db = DB(self._conn_factory, self.instanceID, tx_conn=conn, tx_iso=iso)
            try:
                err = tx_func(tx_db)
            except BaseException as e:
                conn.rollback()
                conn.close()
                raise
            if err is not None:
                conn.rollback()
                return err
            conn.commit()
            return None
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def Prepare(self, ctx: Any, query: str) -> Tuple[Any, Optional[BaseException]]:
        # psycopg3 prepares statements automatically when ``prepare=True``;
        # we return the query string itself as a "prepared" handle to mirror Go.
        return query, None

    # --- Bulk helpers --------------------------------------------------------

    def BulkInsert(self, ctx: Any, table: str, columns: List[str], values: List[Any],
                    conflict_action: str) -> Optional[BaseException]:
        return self._bulk_insert(ctx, table, columns, None, values, conflict_action, None)

    def BulkInsertReturning(self, ctx: Any, table: str, columns: List[str], values: List[Any],
                             conflict_action: str, returning_columns: List[str],
                             scan_func: Callable[["Rows"], Optional[BaseException]]) -> Optional[BaseException]:
        if not returning_columns or scan_func is None:
            return ValueError("need returningColumns and scan function")
        return self._bulk_insert(ctx, table, columns, returning_columns, values, conflict_action, scan_func)

    def BulkUpsert(self, ctx: Any, table: str, columns: List[str], values: List[Any],
                    conflict_columns: List[str]) -> Optional[BaseException]:
        return self.BulkInsert(ctx, table, columns, values,
                                buildUpsertConflictAction(columns, conflict_columns))

    def BulkUpsertReturning(self, ctx: Any, table: str, columns: List[str], values: List[Any],
                             conflict_columns: List[str], returning_columns: List[str],
                             scan_func: Callable[["Rows"], Optional[BaseException]]) -> Optional[BaseException]:
        return self.BulkInsertReturning(ctx, table, columns, values,
                                         buildUpsertConflictAction(columns, conflict_columns),
                                         returning_columns, scan_func)

    def _bulk_insert(self, ctx: Any, table: str, columns: List[str],
                      returning_columns: Optional[List[str]],
                      values: List[Any], conflict_action: str,
                      scan_func: Optional[Callable[["Rows"], Optional[BaseException]]]) -> Optional[BaseException]:
        if len(values) % len(columns) != 0:
            return ValueError(f"modulus of len(values) and len(columns) must be 0: got {len(values) % len(columns)}")

        max_parameters = 1000
        stride = (max_parameters // len(columns)) * len(columns)
        if stride == 0:
            return ValueError(f"too many columns to insert: {len(columns)}")

        left = 0
        while left < len(values):
            right = min(left + stride, len(values))
            n_values = right - left
            query = buildInsertQuery(table, columns, returning_columns, n_values, conflict_action)
            value_slice = list(values[left:right])
            if returning_columns is None:
                _, err = self.Exec(ctx, query, *value_slice)
                if err is not None:
                    return RuntimeError(f"bulk insert values[{left}:{right}]: {err}")
            else:
                rows, err = self.Query(ctx, query, *value_slice)
                if err is not None:
                    return err
                try:
                    while rows.Next():
                        e = scan_func(rows) if scan_func else None
                        if e is not None:
                            return e
                finally:
                    rows.Close()
            left = right
        return None

    def BulkUpdate(self, ctx: Any, table: str, columns: List[str], types: List[str],
                    values: List[List[Any]]) -> Optional[BaseException]:
        if len(columns) < 2:
            return ValueError("need at least two columns")
        if len(columns) != len(values):
            return ValueError("len(values) != len(columns)")
        n_rows = len(values[0])
        for v in values[1:]:
            if len(v) != n_rows:
                return ValueError("all values slices must be the same length")
        query = buildBulkUpdateQuery(table, columns, types)
        max_arr = maxBulkUpdateArrayLen
        left = 0
        while left < n_rows:
            right = min(left + max_arr, n_rows)
            args = [list(vs[left:right]) for vs in values]
            _, err = self.Exec(ctx, query, *args)
            if err is not None:
                return RuntimeError(f"db.Exec({query!r}, values[{left}:{right}]): {err}")
            left = right
        return None


maxBulkUpdateArrayLen = 10000


# --- Rows / Row helpers ------------------------------------------------------


class Rows:
    """Mirror of ``*sql.Rows``: forward iterator over result rows."""

    def __init__(self, cursor, owns_conn: bool, conn: Any,
                 log_done: Optional[Callable[[Any], None]] = None) -> None:
        self._cursor = cursor
        self._owns_conn = owns_conn
        self._conn = conn
        self._current: Optional[Tuple] = None
        self._err: Optional[BaseException] = None
        self._log_done = log_done

    def Next(self) -> bool:
        try:
            row = self._cursor.fetchone()
        except BaseException as e:
            self._err = e
            return False
        if row is None:
            return False
        self._current = row
        return True

    def Scan(self, *targets) -> Optional[BaseException]:
        if self._current is None:
            return ValueError("Scan called before Next")
        if len(targets) != len(self._current):
            return ValueError(f"Scan: expected {len(targets)} targets, got {len(self._current)}")
        for tgt, val in zip(targets, self._current):
            tgt(val)
        return None

    def Values(self) -> Tuple:
        return self._current or ()

    def Err(self) -> Optional[BaseException]:
        return self._err

    def Close(self) -> None:
        try:
            self._cursor.close()
        finally:
            if self._owns_conn and self._conn is not None:
                try:
                    self._conn.close()
                except Exception:
                    pass
            if self._log_done is not None:
                self._log_done(self._err)


class Row:
    """Mirror of ``*sql.Row``: holds at most one row."""

    def __init__(self, rows: Optional[Rows], err: Optional[BaseException]) -> None:
        self._rows = rows
        self._err = err

    def Scan(self, *targets) -> Optional[BaseException]:
        if self._err is not None:
            return self._err
        if self._rows is None:
            return RuntimeError("no rows")
        try:
            if not self._rows.Next():
                return _derrors.NotFound
            return self._rows.Scan(*targets)
        finally:
            self._rows.Close()

    def Values(self) -> Tuple:
        if self._rows is None:
            return ()
        if not self._rows.Next():
            return ()
        try:
            return self._rows.Values()
        finally:
            self._rows.Close()


# --- Query builders ---------------------------------------------------------


def buildInsertQuery(table: str, columns: List[str], returning_columns: Optional[List[str]],
                     nvalues: int, conflict_action: str) -> str:
    parts: List[str] = [f"INSERT INTO {table}"]
    parts.append(f"({', '.join(columns)}) VALUES")

    sets: List[str] = []
    placeholders: List[str] = []
    n_cols = len(columns)
    for i in range(1, nvalues + 1):
        placeholders.append(f"${i}")
        if i % n_cols != 0:
            continue
        sets.append(f"({', '.join(placeholders)})")
        placeholders = []
    parts.append(", ".join(sets))
    if conflict_action:
        parts.append(" " + conflict_action)
    if returning_columns:
        parts.append(f" RETURNING {', '.join(returning_columns)}")
    out = "".join(parts)
    # Translate Go's $1, $2 placeholders to psycopg's %s. (We append in
    # positional order, so a simple regex sub is sufficient.)
    return re.sub(r"\$\d+", "%s", out)


def buildUpsertConflictAction(columns: List[str], conflict_columns: List[str]) -> str:
    sets = [f"{c}=excluded.{c}" for c in columns]
    return f"ON CONFLICT ({', '.join(conflict_columns)}) DO UPDATE SET {', '.join(sets)}"


def buildBulkUpdateQuery(table: str, columns: List[str], types: List[str]) -> str:
    sets = [f"{c} = data.{c}" for c in columns[1:]]
    unnests = [f"UNNEST(${i+1}::{types[i]}[]) AS {c}" for i, c in enumerate(columns)]
    out = (
        f"\n\t\tUPDATE {table}"
        f"\n\t\tSET {', '.join(sets)}"
        f"\n\t\tFROM (SELECT {', '.join(unnests)}) AS data"
        f"\n\t\tWHERE {table}.{columns[0]} = data.{columns[0]}"
    )
    return re.sub(r"\$\d+", "%s", out)


# --- Open / New / Collect1 / NullIsEmpty ------------------------------------


def Open(driver_name: str, dbinfo: str, instance_id: str) -> Tuple[Optional[DB], Optional[BaseException]]:
    """Open the database via psycopg using the given libpq-style conninfo."""
    try:
        # Validate the connection by opening once.
        test_conn = psycopg.connect(_go_to_psycopg_conninfo(dbinfo), connect_timeout=30)
        test_conn.close()
    except BaseException as e:
        return None, _derrors.DError(
            f"database.Open({driver_name!r}, {redactPassword(dbinfo)!r}): {e}", wraps=e
        )

    def factory() -> psycopg.Connection:
        return psycopg.connect(_go_to_psycopg_conninfo(dbinfo))

    return DB._from_conn_factory(factory, instance_id), None


def New(conn_factory_or_pool: Any, instance_id: str) -> DB:
    """Create a DB from a connection factory.

    ``conn_factory_or_pool`` may be a callable returning a fresh connection
    or an object exposing ``connection()`` / ``getconn()`` (e.g. a
    psycopg-pool).
    """
    if callable(conn_factory_or_pool):
        return DB(conn_factory_or_pool, instance_id)
    if hasattr(conn_factory_or_pool, "connection"):
        return DB(lambda: conn_factory_or_pool.connection(), instance_id)
    raise TypeError("New: expected a connection factory or pool")


def Collect1(ctx: Any, db: DB, query: str, *args: Any) -> Tuple[List[Any], Optional[BaseException]]:
    """Run a single-column query and return all values."""
    out: List[Any] = []

    def f(rows: Rows) -> Optional[BaseException]:
        out.append(rows.Values()[0])
        return None

    err = db.RunQuery(ctx, query, f, *args)
    if err is not None:
        return [], err
    return out, None


def NullIsEmpty(ptr: List[str]) -> Callable[[Any], Optional[BaseException]]:
    """Return a scanner that writes the empty string if the value is None.

    The Python equivalent of ``*string`` is a single-element ``list`` so that
    Scan() callbacks can mutate the holder.
    """
    def scan(value: Any) -> Optional[BaseException]:
        ptr[0] = "" if value is None else str(value)
        return None

    return scan
