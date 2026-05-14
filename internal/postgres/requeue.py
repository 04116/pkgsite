"""Python port of internal/postgres/requeue.go.

Functions that requeue module versions for reprocessing by the worker.
"""
from __future__ import annotations

import dataclasses
import logging
import os
from typing import Any, List, Optional


_log = logging.getLogger("pkgsite.postgres.requeue")


_REPROCESS_STATUS_MAP = {
    200: 520,
    290: 521,
}


def _to_reprocess_status(status: int) -> int:
    try:
        from internal.derrors import ToReprocessStatus
        return int(ToReprocessStatus(status))
    except (ImportError, AttributeError, TypeError):
        return _REPROCESS_STATUS_MAP.get(status, status)


def UpdateModuleVersionStatesForReprocessing(db: Any, ctx: Any,
                                               app_version: str) -> Optional[BaseException]:
    """Mark modules to be reprocessed for the listed final statuses."""
    statuses = [200, 290, 481]  # OK, HasIncompletePackages, DBModuleInsertInvalid
    for status in statuses:
        err = UpdateModuleVersionStatesWithStatus(db, ctx, status, app_version)
        if err is not None:
            return err
    return None


def UpdateModuleVersionStatesForReprocessingReleaseVersionsOnly(
        db: Any, ctx: Any, app_version: str) -> Optional[BaseException]:
    inner = getattr(db, "db", db)
    sql = (
        "UPDATE module_version_states mvs SET "
        "status = (CASE WHEN status=200 THEN 520 WHEN status=290 THEN 521 END), "
        "next_processed_after = CURRENT_TIMESTAMP, last_processed_at = NULL "
        "WHERE app_version < $1 AND (status=200 OR status=290) "
        "AND right(sort_version, 1) = '~' AND NOT incompatible"
    )
    try:
        inner.Exec(ctx, sql, app_version)
    except BaseException as e:
        return e
    return None


def UpdateModuleVersionStatesForReprocessingLatestOnly(
        db: Any, ctx: Any, app_version: str) -> Optional[BaseException]:
    inner = getattr(db, "db", db)
    sql = (
        "UPDATE module_version_states mvs SET "
        "status = (CASE WHEN status=200 THEN 520 WHEN status=290 THEN 521 END), "
        "next_processed_after = CURRENT_TIMESTAMP, last_processed_at = NULL "
        "FROM ("
        "SELECT DISTINCT ON (module_path) module_path, version FROM module_version_states "
        "ORDER BY module_path, incompatible, "
        "right(sort_version, 1) = '~' DESC, sort_version DESC) latest "
        "WHERE app_version < $1 AND (status=200 OR status=290) "
        "AND latest.module_path = mvs.module_path "
        "AND latest.version = mvs.version"
    )
    try:
        inner.Exec(ctx, sql, app_version)
    except BaseException as e:
        return e
    return None


def UpdateModuleVersionStatesForReprocessingSearchDocumentsOnly(
        db: Any, ctx: Any, app_version: str) -> Optional[BaseException]:
    inner = getattr(db, "db", db)
    sql = (
        "UPDATE module_version_states mvs SET "
        "status = (CASE WHEN status=200 THEN 520 WHEN status=290 THEN 521 END), "
        "next_processed_after = CURRENT_TIMESTAMP "
        "FROM (SELECT module_path, version FROM search_documents GROUP BY 1, 2 ORDER BY 1, 2) sd "
        "WHERE app_version < $1 AND (mvs.status=200 OR mvs.status=290) "
        "AND mvs.module_path = sd.module_path "
        "AND mvs.version = sd.version"
    )
    try:
        inner.Exec(ctx, sql, app_version)
    except BaseException as e:
        return e
    return None


def UpdateModuleVersionStatesWithStatus(db: Any, ctx: Any, status: int,
                                            app_version: str) -> Optional[BaseException]:
    inner = getattr(db, "db", db)
    sql = (
        "UPDATE module_version_states SET "
        "status = $2, next_processed_after = CURRENT_TIMESTAMP, last_processed_at = NULL "
        "WHERE app_version < $1 AND status = $3"
    )
    try:
        inner.Exec(ctx, sql, app_version, _to_reprocess_status(status), status)
    except BaseException as e:
        return e
    return None


largeModulePackageThreshold = 1500
largeModulesLimit = int(os.environ.get("GO_DISCOVERY_LARGE_MODULES_LIMIT", "100"))


_NEXT_MODULES_SQL_TEMPLATE = (
    "SELECT module_path, version, status, num_packages "
    "FROM ("
    "  SELECT module_path, version, status, COALESCE(num_packages, 0) AS num_packages "
    "  FROM module_version_states"
    ") s "
    "WHERE next_processed_after < CURRENT_TIMESTAMP "
    "AND (status = 0 OR status >= 500) "
    "ORDER BY "
    "CASE "
    "  WHEN status = 0 THEN 0 "
    "  WHEN status IN (503, 520, 521) THEN 3 "
    "  WHEN status IN (540, 541, 542) THEN 4 "
    "  ELSE 5 END, md5(module_path||version) "
    "LIMIT $1"
)


@dataclasses.dataclass
class _ModuleVersionStateLite:
    ModulePath: str = ""
    Version: str = ""
    Status: int = 0
    NumPackages: Optional[int] = None


def GetNextModulesToFetch(db: Any, ctx: Any, limit: int) -> List[Any]:
    inner = getattr(db, "db", db)
    out: List[Any] = []

    def _row(row: Any) -> None:
        if hasattr(row, "scan"):
            vals = row.scan(str, str, int, int)
        else:
            vals = tuple(row)
        if not vals:
            return
        out.append(_ModuleVersionStateLite(
            ModulePath=vals[0], Version=vals[1],
            Status=int(vals[2] or 0),
            NumPackages=int(vals[3]) if vals[3] is not None else None,
        ))

    try:
        inner.RunQuery(ctx, _NEXT_MODULES_SQL_TEMPLATE, _row, limit)
    except BaseException as e:
        _log.warning("GetNextModulesToFetch: %s", e)
        return []

    n_large_or_zero = 0
    for i, m in enumerate(out):
        if m.Status == 0 or (m.NumPackages is not None and m.NumPackages >= largeModulePackageThreshold):
            n_large_or_zero += 1
        if n_large_or_zero > largeModulesLimit:
            return out[:i]
    return out


__all__ = [
    "UpdateModuleVersionStatesForReprocessing",
    "UpdateModuleVersionStatesForReprocessingReleaseVersionsOnly",
    "UpdateModuleVersionStatesForReprocessingLatestOnly",
    "UpdateModuleVersionStatesForReprocessingSearchDocumentsOnly",
    "UpdateModuleVersionStatesWithStatus",
    "GetNextModulesToFetch",
    "largeModulePackageThreshold",
    "largeModulesLimit",
]
