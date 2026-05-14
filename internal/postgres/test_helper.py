"""Python port of internal/postgres/test_helper.go.

Helpers used by the Go test suite. The Python port keeps the public
surface but routes most calls through the ``internal.database`` shim;
when a Postgres test database is not available these helpers return
``RuntimeError`` so callers can skip tests gracefully.
"""
from __future__ import annotations

import logging
import os
from typing import Any, List, Optional, Tuple


_log = logging.getLogger("pkgsite.postgres.test_helper")


def _recreate_db(db_name: str) -> Optional[BaseException]:
    try:
        from internal.database import database as _dbmod
    except ImportError as e:
        return e
    drop = getattr(_dbmod, "DropDB", None)
    create = getattr(_dbmod, "CreateDB", None)
    if drop is None or create is None:
        return RuntimeError("database.DropDB / CreateDB not available")
    err = drop(db_name)
    if err is not None:
        return err
    return create(db_name)


def SetupTestDB(db_name: str) -> Tuple[Any, Optional[BaseException]]:
    """Create or migrate a test database and return a ``DB`` wrapper."""
    try:
        from internal.database import database as _dbmod
        from internal.postgres import postgres as _pg
    except ImportError as e:
        return None, e
    create_if = getattr(_dbmod, "CreateDBIfNotExists", None)
    migrate = getattr(_dbmod, "TryToMigrate", None)
    open_fn = getattr(_dbmod, "Open", None)
    if not (create_if and migrate and open_fn):
        return None, RuntimeError("database setup helpers not available")
    err = create_if(db_name)
    if err is not None:
        return None, err
    is_migration, err = migrate(db_name)
    if err is not None:
        if is_migration:
            _log.warning("Migration failed for %s: %s, recreating database.", db_name, err)
            err2 = _recreate_db(db_name)
            if err2 is not None:
                return None, err2
            _, err = migrate(db_name)
        if err is not None:
            return None, err
    db_obj, err = open_fn("pgx", _dbmod.DBConnURI(db_name), "test")
    if err is not None:
        return None, err
    return _pg.New(db_obj), None


def ResetTestDB(db: Any, t: Any) -> None:
    try:
        from internal.database import database as _dbmod
    except ImportError as e:
        if t is not None and hasattr(t, "fatal"):
            t.fatal(f"reset: {e}")
        return
    reset = getattr(_dbmod, "ResetDB", None)
    if reset is None:
        return
    err = reset(None, getattr(db, "db", db))
    if err is not None and t is not None and hasattr(t, "fatal"):
        t.fatal(f"error resetting test DB: {err}")
    poller = getattr(db, "expoller", None)
    if poller is not None and hasattr(poller, "Poll"):
        poller.Poll(None)


def RunDBTests(db_name: str, m: Any, test_db_ref: List[Any]) -> None:
    """Run tests under ``m`` against a freshly-set-up DB.

    Python's pytest doesn't ship with ``testing.M``; this helper mirrors
    the Go signature for parity. Callers using pytest should construct
    the DB directly with :func:`SetupTestDB` in a fixture.
    """
    try:
        from internal.database import logging as _dblog
        _dblog.QueryLoggingDisabled = True
    except ImportError:
        pass
    db, err = SetupTestDB(db_name)
    if err is not None:
        if os.environ.get("GO_DISCOVERY_TESTDB") != "true":
            _log.info("SKIPPING: could not connect to DB: %s", err)
            return
        raise SystemExit(str(err))
    test_db_ref.clear()
    test_db_ref.append(db)
    try:
        if hasattr(m, "Run"):
            code = m.Run()
        elif callable(m):
            code = m()
        else:
            code = 0
    finally:
        close = getattr(db, "Close", None)
        if callable(close):
            close()
    if code:
        raise SystemExit(int(code) if isinstance(code, int) else 1)


def RunDBTestsInParallel(db_name: str, num_dbs: int, m: Any, acquirep: List[Any]) -> None:
    raise NotImplementedError(
        "postgres.RunDBTestsInParallel requires a Postgres pool and Go's testing.M; "
        "use SetupTestDB directly from pytest fixtures",
    )


def MustInsertModule(ctx: Any, t: Any, db: Any, m: Any) -> None:
    if not hasattr(db, "InsertModule"):
        if t is not None and hasattr(t, "fatal"):
            t.fatal("InsertModule not available; postgres insert path not ported")
        return
    err = db.InsertModule(ctx, m, None)
    if err and t is not None and hasattr(t, "fatal"):
        t.fatal(f"InsertModule({m!r}): {err}")


def MustInsertModuleGoMod(ctx: Any, t: Any, db: Any, m: Any, _go_mod: str) -> None:
    MustInsertModule(ctx, t, db, m)


def InsertSampleDirectoryTree(ctx: Any, t: Any, db: Any) -> None:
    try:
        from internal.testing.sample import Module
    except ImportError as e:
        if t is not None and hasattr(t, "fatal"):
            t.fatal(f"sample.Module not available: {e}")
        return
    modules = [
        ("std", "v1.13.0"),
        ("std", "v1.12.5"),
        ("github.com/hashicorp/vault/api", "v1.1.2"),
        ("github.com/hashicorp/vault", "v1.1.2"),
    ]
    for path, version in modules:
        MustInsertModule(ctx, t, db, Module(path, version))


def GetFromSearchDocuments(ctx: Any, t: Any, db: Any, package_path: str) -> Tuple[str, str, int, Any]:
    inner = getattr(db, "db", db)
    sql = (
        "SELECT module_path, version, imported_by_count, commit_time "
        "FROM search_documents WHERE package_path = $1"
    )
    row = None

    def _row(r: Any) -> None:
        nonlocal row
        row = r

    try:
        inner.RunQuery(ctx, sql, _row, package_path)
    except BaseException as e:  # noqa: BLE001
        if t is not None and hasattr(t, "fatal"):
            t.fatal(f"GetFromSearchDocuments: {e}")
        return "", "", 0, None
    if row is None:
        return "", "", 0, None
    if hasattr(row, "scan"):
        return row.scan(str, str, int, str)
    return row


__all__ = [
    "SetupTestDB",
    "ResetTestDB",
    "RunDBTests",
    "RunDBTestsInParallel",
    "MustInsertModule",
    "MustInsertModuleGoMod",
    "InsertSampleDirectoryTree",
    "GetFromSearchDocuments",
]
