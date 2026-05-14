"""Happy-path tests for the ``internal.database`` Python port.

Tests focus on pure helpers (query builders, error wrappers, struct scanner
helpers) that don't require a live Postgres. A live-DB smoke test is
included but skipped unless ``GO_DISCOVERY_DATABASE_HOST`` resolves.
"""
from __future__ import annotations

import dataclasses
import os
import socket
from typing import List, Optional

import pytest

from internal import database as db_pkg
from internal.database import (
    copy as copy_mod,
    database as db_mod,
    dbutil,
    driver as driver_mod,
    logging as logging_mod,
    reflect as reflect_mod,
)


# ---- buildInsertQuery -------------------------------------------------------


def test_buildInsertQuery_returns_psycopg_placeholders_for_two_rows() -> None:
    q = db_mod.buildInsertQuery("paths", ["a", "b"], None, 4, "")
    assert q == "INSERT INTO paths(a, b) VALUES(%s, %s), (%s, %s)"


def test_buildInsertQuery_appends_returning_clause() -> None:
    q = db_mod.buildInsertQuery("paths", ["a"], ["id"], 2, "")
    assert q.endswith(" RETURNING id")
    assert "VALUES(%s), (%s)" in q


def test_buildInsertQuery_includes_conflict_action() -> None:
    q = db_mod.buildInsertQuery("paths", ["a"], None, 1, db_mod.OnConflictDoNothing)
    assert q.endswith(" ON CONFLICT DO NOTHING")


# ---- buildUpsertConflictAction / buildBulkUpdateQuery -----------------------


def test_buildUpsertConflictAction_uses_excluded_for_each_column() -> None:
    s = db_mod.buildUpsertConflictAction(["a", "b"], ["a"])
    assert s == "ON CONFLICT (a) DO UPDATE SET a=excluded.a, b=excluded.b"


def test_buildBulkUpdateQuery_unnests_each_typed_column() -> None:
    q = db_mod.buildBulkUpdateQuery("paths", ["id", "score"], ["int", "float8"])
    assert "SET score = data.score" in q
    assert "UNNEST(%s::int[]) AS id" in q
    assert "UNNEST(%s::float8[]) AS score" in q
    assert "WHERE paths.id = data.id" in q


# ---- redactPassword / IsRetryable ------------------------------------------


def test_redactPassword_replaces_password_value_with_REDACTED() -> None:
    s = "host=localhost user=u password=secret123 dbname=d"
    assert db_mod.redactPassword(s) == "host=localhost user=u password=REDACTED dbname=d"


def test_isRetryable_true_for_repeatable_read_and_serializable() -> None:
    assert db_mod.isRetryable(db_mod.LevelRepeatableRead) is True
    assert db_mod.isRetryable(db_mod.LevelSerializable) is True
    assert db_mod.isRetryable(db_mod.LevelDefault) is False


# ---- MultiErr ---------------------------------------------------------------


def test_MultiErr_joins_messages_with_pipe_separator() -> None:
    e1 = ValueError("first")
    e2 = RuntimeError("second")
    m = dbutil.MultiErr([e1, None, e2])
    assert str(m) == "first|second"
    assert m.errors == [e1, e2]


# ---- NullIsEmpty ------------------------------------------------------------


def test_NullIsEmpty_writes_empty_string_for_None_value() -> None:
    holder: List[str] = [""]
    setter = db_mod.NullIsEmpty(holder)
    setter(None)
    assert holder[0] == ""


def test_NullIsEmpty_writes_string_value_when_not_None() -> None:
    holder: List[str] = [""]
    setter = db_mod.NullIsEmpty(holder)
    setter("hello")
    assert holder[0] == "hello"


# ---- NullPtr ----------------------------------------------------------------


def test_NullPtr_setter_assigns_None_into_holder_for_null_column() -> None:
    holder: List[Optional[int]] = [42]
    setter = reflect_mod.NullPtr(holder)
    setter(None)
    assert holder[0] is None


def test_NullPtr_setter_assigns_value_for_non_null_column() -> None:
    holder: List[Optional[int]] = [None]
    setter = reflect_mod.NullPtr(holder)
    setter(99)
    assert holder[0] == 99


# ---- StructScanner ---------------------------------------------------------


@dataclasses.dataclass
class _Player:
    Name: str = ""
    Score: int = 0


def test_StructScanner_returns_setters_in_field_order() -> None:
    scanner = reflect_mod.StructScanner(_Player)
    p = _Player()
    setters = scanner(p)
    assert len(setters) == 2
    setters[0]("Alice")
    setters[1](7)
    assert p.Name == "Alice" and p.Score == 7


def test_StructScanner_panics_for_non_dataclass_type() -> None:
    class NotADataclass:
        pass

    with pytest.raises(TypeError):
        reflect_mod.StructScanner(NotADataclass)


# ---- DBConnURI / serverconfig env ------------------------------------------


def test_DBConnURI_includes_url_escaped_credentials_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GO_DISCOVERY_DATABASE_USER", "us er")
    monkeypatch.setenv("GO_DISCOVERY_DATABASE_PASSWORD", "p@ss!")
    monkeypatch.setenv("GO_DISCOVERY_DATABASE_HOST", "127.0.0.1")
    monkeypatch.setenv("GO_DISCOVERY_DATABASE_PORT", "5432")
    uri = dbutil.DBConnURI("discovery_test")
    assert uri.startswith("postgresql://us%20er:p%40ss%21@127.0.0.1:5432/discovery_test")
    # ``TimeZone`` is set via the libpq ``options`` parameter because
    # psycopg3 rejects unknown URI keys (``timezone`` is not a libpq URI key).
    assert "sslmode=disable" in uri and "TimeZone%3DUTC" in uri


# ---- generateLoggingID -----------------------------------------------------


def test_generateLoggingID_uses_local_when_instance_is_empty() -> None:
    uid = logging_mod.generateLoggingID("")
    assert uid.startswith("local-")


def test_generateLoggingID_truncates_long_instance_to_last_four_chars() -> None:
    uid = logging_mod.generateLoggingID("appengine-instance-xyz9")
    prefix, _, _ = uid.partition("-")
    assert prefix == "xyz9"


def test_generateLoggingID_increments_counter_per_call() -> None:
    a = logging_mod.generateLoggingID("ab")
    b = logging_mod.generateLoggingID("ab")
    n_a = int(a.split("-")[1])
    n_b = int(b.split("-")[1])
    assert n_b == n_a + 1


# ---- logQuery callback -----------------------------------------------------


def test_logQuery_done_callback_handles_None_and_error_without_raising() -> None:
    done = logging_mod.logQuery(None, "SELECT 1", [], "test", retryable=False)
    done(None)
    done(RuntimeError("boom"))


def test_logQuery_disabled_returns_noop_callback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(logging_mod, "QueryLoggingDisabled", True)
    done = logging_mod.logQuery(None, "SELECT 1", [], "x", retryable=False)
    done(RuntimeError("ignored"))


# ---- driver shim -----------------------------------------------------------


def test_RegisterOCWrapper_returns_driver_name_unchanged() -> None:
    name, err = driver_mod.RegisterOCWrapper("postgres")
    assert name == "postgres" and err is None


# ---- Optional live-DB connectivity smoke test ------------------------------


def _db_host_reachable() -> bool:
    host = os.environ.get("GO_DISCOVERY_DATABASE_HOST", "localhost")
    port = int(os.environ.get("GO_DISCOVERY_DATABASE_PORT", "5432"))
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


@pytest.mark.skipif(not _db_host_reachable(), reason="No Postgres reachable for live test")
def test_DB_Ping_returns_None_when_postgres_is_reachable() -> None:
    db_name = os.environ.get("GO_DISCOVERY_DATABASE_TEST_NAME", "postgres")
    dbinfo = (
        f"host={os.environ.get('GO_DISCOVERY_DATABASE_HOST', 'localhost')}"
        f" port={os.environ.get('GO_DISCOVERY_DATABASE_PORT', '5432')}"
        f" user={os.environ.get('GO_DISCOVERY_DATABASE_USER', 'postgres')}"
        f" password={os.environ.get('GO_DISCOVERY_DATABASE_PASSWORD', '')}"
        f" dbname={db_name} sslmode=disable"
    )
    handle, err = db_pkg.Open("postgres", dbinfo, "test-instance")
    assert err is None and handle is not None
    try:
        assert handle.Ping() is None
    finally:
        handle.Close()
