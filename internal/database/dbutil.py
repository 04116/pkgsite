"""Python port of internal/database/dbutil.go.

Provides ``DBConnURI``, ``MultiErr``, ``ConnectAndExecute``, ``CreateDB``,
``DropDB``, ``CreateDBIfNotExists``, ``TryToMigrate`` and ``ResetDB``.

The Go variant uses ``golang-migrate`` and the standard ``database/sql``
package; this Python port uses ``psycopg`` directly. ``TryToMigrate`` runs
``.sql`` files from ``migrations/`` in lexicographic order (matching the
file-source migrations layout) — sufficient for local tests.
"""
from __future__ import annotations

import logging
import os
import urllib.parse
from pathlib import Path
from typing import Any, Callable, List, Optional, Tuple

import psycopg

from internal import derrors as _derrors
from internal.config.serverconfig import config as _serverconfig
from internal.database import database as _db


def DBConnURI(db_name: str) -> str:
    user = _serverconfig.GetEnv("GO_DISCOVERY_DATABASE_USER", "postgres")
    password = _serverconfig.GetEnv("GO_DISCOVERY_DATABASE_PASSWORD", "")
    host = _serverconfig.GetEnv("GO_DISCOVERY_DATABASE_HOST", "localhost")
    port = _serverconfig.GetEnv("GO_DISCOVERY_DATABASE_PORT", "5432")
    # ``TimeZone`` is set via the libpq ``options`` parameter (psycopg3
    # rejects unknown URI keys such as ``timezone``). ``client_encoding=UTF8``
    # is required so psycopg returns ``str`` for ``text`` columns instead of
    # ``bytes`` (on locales like ``C``/``POSIX`` psycopg switches to binary
    # mode without it).
    return (
        f"postgresql://{urllib.parse.quote(user)}:{urllib.parse.quote(password)}"
        f"@{urllib.parse.quote(host)}:{urllib.parse.quote(port)}/{db_name}"
        f"?sslmode=disable&client_encoding=UTF8"
        f"&options=-c%20TimeZone%3DUTC"
    )


class MultiErr(Exception):
    """Combine one or more errors into a single error."""

    def __init__(self, errors: List[Optional[BaseException]]) -> None:
        self.errors: List[BaseException] = [e for e in errors if e is not None]
        super().__init__(self.__str__())

    def __str__(self) -> str:
        return "|".join(str(e) for e in self.errors)


def _connect_uri(uri: str) -> psycopg.Connection:
    return psycopg.connect(uri, autocommit=True)


def ConnectAndExecute(uri: str, db_func: Callable[[psycopg.Connection], Optional[BaseException]]) -> Optional[BaseException]:
    """Connect to *uri*, call *db_func*, then close the connection."""
    try:
        conn = _connect_uri(uri)
    except BaseException as e:
        return _derrors.DError(f"{_derrors.NotFound}: {e}", wraps=_derrors.NotFound)
    try:
        return db_func(conn)
    finally:
        try:
            conn.close()
        except Exception as e:  # pragma: no cover - best-effort close
            logging.getLogger(__name__).warning("error closing pg connection: %s", e)


def CreateDB(db_name: str) -> Optional[BaseException]:
    uri = DBConnURI("postgres")

    def f(pg: psycopg.Connection) -> Optional[BaseException]:
        try:
            with pg.cursor() as cur:
                cur.execute(
                    f'CREATE DATABASE "{db_name}" '
                    "TEMPLATE=template0 LC_COLLATE='C' LC_CTYPE='C';"
                )
            return None
        except BaseException as e:
            return RuntimeError(f"error creating {db_name!r}: {e}")

    err = ConnectAndExecute(uri, f)
    if err is not None:
        return RuntimeError(f"error connecting to {uri!r}: {err}")
    return None


def DropDB(db_name: str) -> Optional[BaseException]:
    def f(pg: psycopg.Connection) -> Optional[BaseException]:
        try:
            with pg.cursor() as cur:
                cur.execute(f'DROP DATABASE "{db_name}";')
            return None
        except BaseException as e:
            return RuntimeError(f"error dropping {db_name!r}: {e}")

    return ConnectAndExecute(DBConnURI(""), f)


def CreateDBIfNotExists(db_name: str) -> Optional[BaseException]:
    exists, err = _checkIfDBExists(db_name)
    if err is not None or exists:
        return err
    logging.getLogger(__name__).info("Database %r does not exist, creating.", db_name)
    return CreateDB(db_name)


def _checkIfDBExists(db_name: str) -> Tuple[bool, Optional[BaseException]]:
    exists = False
    uri = DBConnURI("postgres")

    def f(pg: psycopg.Connection) -> Optional[BaseException]:
        nonlocal exists
        try:
            with pg.cursor() as cur:
                cur.execute("SELECT 1 from pg_database WHERE datname = %s LIMIT 1", (db_name,))
                row = cur.fetchone()
                if row is not None:
                    exists = True
            return None
        except BaseException as e:
            return e

    err = ConnectAndExecute(uri, f)
    if err is not None:
        return False, RuntimeError(f"error connecting to {uri!r}: {err}")
    return exists, None


def TryToMigrate(db_name: str) -> Tuple[bool, Optional[BaseException]]:
    """Apply ``.sql`` files in ``migrations/`` to *db_name*.

    Returns ``(isMigrationError, err)``. *isMigrationError* is True if
    applying the migration failed (signalling the caller may want to recreate
    the database), False if the connection itself failed.
    """
    db_uri = DBConnURI(db_name)
    source = _migrationsSource()

    try:
        conn = _connect_uri(db_uri)
    except BaseException as e:
        return False, RuntimeError(f"connect for migrate: {e}")

    try:
        files = sorted(p for p in Path(source).glob("*.up.sql"))
        with conn.cursor() as cur:
            for path in files:
                try:
                    cur.execute(path.read_text())
                except BaseException as e:
                    return True, RuntimeError(f"applying {path.name}: {e}")
        return False, None
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _migrationsSource() -> str:
    here = Path(__file__).resolve()
    return str(here.parents[2] / "migrations")


def ResetDB(ctx: Any, db: "_db.DB") -> Optional[BaseException]:
    def in_tx(tx: "_db.DB") -> Optional[BaseException]:
        for stmt in (
            (
                "TRUNCATE modules CASCADE;"
                "TRUNCATE search_documents CASCADE;"
                "TRUNCATE version_map;"
                "TRUNCATE paths CASCADE;"
                "TRUNCATE symbol_names CASCADE;"
                "TRUNCATE imports_unique;"
                "TRUNCATE latest_module_versions;"
            ),
            "TRUNCATE module_version_states CASCADE;",
            "TRUNCATE excluded_prefixes;",
        ):
            _, err = tx.Exec(ctx, stmt)
            if err is not None:
                return err
        return None

    err = db.Transact(ctx, _db.LevelDefault, in_tx)
    if err is not None:
        return RuntimeError(f"error resetting test DB: {err}")
    return None
