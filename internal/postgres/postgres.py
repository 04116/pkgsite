"""Python port of internal/postgres/postgres.go.

``DB`` wraps :class:`internal.database.DB` and adds the small set of
metadata queries (`StalenessTimestamp`, `NumUnprocessedModules`,
`GetUserInfo`) plus the excluded-prefix poller used by ``IsExcluded``.
"""
from __future__ import annotations

import dataclasses
import datetime
from typing import Any, List, Optional, Tuple

from internal import database as _database
from internal import derrors as _derrors
from internal import log as _log
from internal import poller as _poller


@dataclasses.dataclass
class UserInfo:
    User: str = ""
    NumTotal: int = 0
    NumWaiting: int = 0


@dataclasses.dataclass
class DB:
    db: Any = None
    bypassLicenseCheck: bool = False
    expoller: Optional[_poller.Poller] = None
    cancel: Optional[Any] = None

    def Close(self) -> Optional[BaseException]:
        if self.cancel is not None:
            try:
                self.cancel()
            except BaseException:
                pass
        if hasattr(self.db, "Close"):
            return self.db.Close()
        return None

    def Underlying(self) -> Any:
        return self.db

    def StalenessTimestamp(self, ctx: Any) -> Tuple[Optional[datetime.datetime],
                                                     Optional[BaseException]]:
        row = self.db.QueryRow(ctx, """
            SELECT m.index_timestamp
            FROM module_version_states m
            CROSS JOIN (
                SELECT index_timestamp
                FROM module_version_states
                WHERE last_processed_at IS NOT NULL
                ORDER BY 1 DESC
                LIMIT 1
            ) yp
            WHERE m.index_timestamp > yp.index_timestamp
            AND last_processed_at IS NULL
            ORDER BY m.index_timestamp ASC
            LIMIT 1
        """)
        ts, err = _scan_one(row)
        if err is _ErrNoRows:
            return None, _derrors.NotFound
        return ts, err

    def NumUnprocessedModules(self, ctx: Any) -> Tuple[int, int, Optional[BaseException]]:
        total_row = self.db.QueryRow(ctx, """
            SELECT COUNT(*) FROM module_version_states WHERE status = 0 OR status >= 500
        """)
        total, err = _scan_one(total_row)
        if err is not None and err is not _ErrNoRows:
            return 0, 0, err
        new_row = self.db.QueryRow(ctx, """
            SELECT COUNT(*) FROM module_version_states WHERE status = 0 OR status = 500
        """)
        new_value, err = _scan_one(new_row)
        if err is not None and err is not _ErrNoRows:
            return 0, 0, err
        return int(total or 0), int(new_value or 0), None

    def GetUserInfo(self, ctx: Any, user: str) -> Tuple[Optional[UserInfo],
                                                         Optional[BaseException]]:
        ui = UserInfo(User=user)
        row = self.db.QueryRow(ctx, """
            SELECT COUNT(DISTINCT pid) FROM pg_stat_activity WHERE usename = $1
        """, user)
        total, err = _scan_one(row)
        if err is not None and err is not _ErrNoRows:
            return None, err
        ui.NumTotal = int(total or 0)
        row = self.db.QueryRow(ctx, """
            SELECT COUNT(DISTINCT l.pid)
            FROM pg_locks l INNER JOIN pg_stat_activity a USING (pid)
            WHERE a.usename = $1 AND NOT l.granted
        """, user)
        waiting, err = _scan_one(row)
        if err is not None and err is not _ErrNoRows:
            return None, err
        ui.NumWaiting = int(waiting or 0)
        return ui, None


# Sentinel for ``sql.ErrNoRows``-style return value.
class _NoRows(Exception):
    pass


_ErrNoRows = _NoRows("no rows")


def _scan_one(row: Any) -> Tuple[Any, Optional[BaseException]]:
    """Scan a single value from a Go-style ``QueryRow`` result.

    The Python ``DB`` wrapper exposes ``QueryRow().Scan(*targets)``; we
    invoke it and return ``(value, err)``.
    """
    holder: List[Any] = [None]

    class _Target:
        def __init__(self) -> None:
            self.v: Any = None

        def __setattr__(self, _name: str, value: Any) -> None:
            super().__setattr__("v", value)

    if hasattr(row, "Scan"):
        target = _Target()
        err = row.Scan(target)
        return target.v, err

    if hasattr(row, "fetchone"):
        rec = row.fetchone()
        if rec is None:
            return None, _ErrNoRows
        return rec[0] if isinstance(rec, (list, tuple)) else rec, None

    return None, _ErrNoRows


startPoller = True


def New(db: Any) -> DB:
    return _newdb(db, False)


def NewBypassingLicenseCheck(db: Any) -> DB:
    return _newdb(db, True)


def _newdb(db: Any, bypass: bool) -> DB:
    def _fetch(_ctx: Any) -> Tuple[Any, Optional[BaseException]]:
        try:
            from internal.postgres.excluded import getExcludedPatterns
            return getExcludedPatterns(_ctx, db), None
        except BaseException as e:
            return [], e

    def _on_error(err: BaseException) -> None:
        _log.Errorf(None, "getting excluded prefixes: %v", err)

    p = _poller.New([], _fetch, _on_error)
    cancel = (lambda: p.Stop()) if hasattr(p, "Stop") else (lambda: None)
    if startPoller:
        try:
            p.Poll(None)
            p.Start(None, datetime.timedelta(minutes=1))
        except BaseException as e:
            _log.Errorf(None, "starting excluded poller: %v", e)
    return DB(db=db, bypassLicenseCheck=bypass, expoller=p, cancel=cancel)
