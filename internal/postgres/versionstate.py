"""Python port of internal/postgres/versionstate.go.

Implements the ``module_version_states`` interactions used by the
worker. Most operations are simple INSERT / UPDATE / SELECT statements;
without a configured database they short-circuit gracefully so
callers can no-op in tests.
"""
from __future__ import annotations

import dataclasses
import datetime
import logging
from typing import Any, List, Optional, Tuple


_log = logging.getLogger("pkgsite.postgres.versionstate")


def _inner(db: Any) -> Any:
    inner = getattr(db, "db", None)
    if inner is None:
        return None
    if not (hasattr(inner, "Exec") or hasattr(inner, "QueryRow") or hasattr(inner, "RunQuery")):
        return None
    return inner


def _err(prefix: str, exc: BaseException) -> BaseException:
    return RuntimeError(f"{prefix}: {exc}")


def InsertIndexVersions(db: Any, ctx: Any, versions: List[Any]) -> Optional[BaseException]:
    inner = _inner(db)
    if inner is None:
        return RuntimeError("InsertIndexVersions: db not configured")
    sql = (
        "INSERT INTO module_version_states "
        "(module_path, version, sort_version, status, error, go_mod_path, incompatible, index_timestamp) "
        "VALUES ($1, $2, $3, 0, '', '', $4, $5) "
        "ON CONFLICT (module_path, version) DO UPDATE SET "
        "index_timestamp = EXCLUDED.index_timestamp, next_processed_after = CURRENT_TIMESTAMP"
    )
    try:
        for v in versions:
            inner.Exec(ctx, sql,
                       getattr(v, "Path", v.get("Path") if isinstance(v, dict) else ""),
                       getattr(v, "Version", v.get("Version") if isinstance(v, dict) else ""),
                       getattr(v, "Version", ""),
                       False,
                       getattr(v, "Timestamp", None))
    except BaseException as e:  # noqa: BLE001
        return _err("InsertIndexVersions", e)
    return None


def InsertNewModuleVersionFromFrontendFetch(db: Any, ctx: Any, module_path: str,
                                                  resolved_version: str) -> Optional[BaseException]:
    inner = _inner(db)
    if inner is None:
        return RuntimeError("InsertNewModuleVersionFromFrontendFetch: db not configured")
    sql = (
        "INSERT INTO module_version_states "
        "(module_path, version, sort_version, status, error, go_mod_path, incompatible) "
        "VALUES ($1, $2, $2, 0, '', '', false) "
        "ON CONFLICT (module_path, version) DO NOTHING"
    )
    try:
        inner.Exec(ctx, sql, module_path, resolved_version)
    except BaseException as e:  # noqa: BLE001
        return _err("InsertNewModuleVersionFromFrontendFetch", e)
    return None


def UpdateModuleVersionState(db: Any, ctx: Any, mvs: Any) -> Optional[BaseException]:
    inner = _inner(db)
    if inner is None:
        return RuntimeError("UpdateModuleVersionState: db not configured")
    sql_err = getattr(mvs, "Error", "") or ""
    num_packages = getattr(mvs, "NumPackages", None)
    sql = (
        "UPDATE module_version_states SET "
        "app_version=$1, status=$2, has_go_mod=$3, go_mod_path=$4, error=$5, "
        "num_packages=$6, try_count=try_count+1, last_processed_at=CURRENT_TIMESTAMP "
        "WHERE module_path=$7 AND version=$8"
    )
    try:
        inner.Exec(ctx, sql,
                   getattr(mvs, "AppVersion", ""), getattr(mvs, "Status", 0),
                   getattr(mvs, "HasGoMod", False), getattr(mvs, "GoModPath", ""),
                   sql_err, num_packages,
                   getattr(mvs, "ModulePath", ""), getattr(mvs, "Version", ""))
    except BaseException as e:  # noqa: BLE001
        return _err("UpdateModuleVersionState", e)
    return None


def UpdateModuleVersionStatus(db: Any, ctx: Any, module_path: str, version: str,
                                   status: int, error: str) -> Optional[BaseException]:
    inner = _inner(db)
    if inner is None:
        return None
    sql = "UPDATE module_version_states SET status = $3, error = $4 WHERE module_path = $1 AND version = $2"
    try:
        inner.Exec(ctx, sql, module_path, version, status, error)
    except BaseException as e:  # noqa: BLE001
        return _err("UpdateModuleVersionStatus", e)
    return None


def LatestIndexTimestamp(db: Any, ctx: Any) -> Tuple[Optional[datetime.datetime], Optional[BaseException]]:
    inner = _inner(db)
    if inner is None:
        return None, None
    sql = "SELECT COALESCE(MAX(index_timestamp), TIMESTAMP '1970-01-01') FROM module_version_states"
    try:
        row = inner.QueryRow(ctx, sql)
    except BaseException as e:  # noqa: BLE001
        return None, _err("LatestIndexTimestamp", e)
    if row is None:
        return None, None
    if hasattr(row, "scan"):
        vals = row.scan(object)
        return (vals[0] if vals else None), None
    return tuple(row)[0], None


def _select_recent_versions(db: Any, ctx: Any, sql: str, *args: Any) -> Tuple[List[Any], Optional[BaseException]]:
    inner = _inner(db)
    if inner is None:
        return [], None
    out: List[Any] = []

    def _row(row: Any) -> None:
        if hasattr(row, "scan"):
            vals = row.scan(str, str, int)
        else:
            vals = tuple(row)
        if vals and len(vals) >= 3:
            out.append({"ModulePath": vals[0], "Version": vals[1], "Status": int(vals[2] or 0)})

    try:
        inner.RunQuery(ctx, sql, _row, *args)
    except BaseException as e:  # noqa: BLE001
        return out, _err("select recent versions", e)
    return out, None


def GetRecentFailedVersions(db: Any, ctx: Any, limit: int) -> Tuple[List[Any], Optional[BaseException]]:
    sql = (
        "SELECT module_path, version, status FROM module_version_states "
        "WHERE status >= 400 ORDER BY last_processed_at DESC NULLS LAST LIMIT $1"
    )
    return _select_recent_versions(db, ctx, sql, limit)


def GetRecentVersions(db: Any, ctx: Any, limit: int) -> Tuple[List[Any], Optional[BaseException]]:
    sql = (
        "SELECT module_path, version, status FROM module_version_states "
        "ORDER BY last_processed_at DESC NULLS LAST LIMIT $1"
    )
    return _select_recent_versions(db, ctx, sql, limit)


def GetModuleVersionState(db: Any, ctx: Any, module_path: str,
                              version: str) -> Tuple[Optional[Any], Optional[BaseException]]:
    inner = _inner(db)
    if inner is None:
        return None, None
    sql = (
        "SELECT module_path, version, status, error FROM module_version_states "
        "WHERE module_path = $1 AND version = $2"
    )
    try:
        row = inner.QueryRow(ctx, sql, module_path, version)
    except BaseException as e:  # noqa: BLE001
        return None, _err("GetModuleVersionState", e)
    if row is None:
        return None, None
    vals = row.scan(str, str, int, str) if hasattr(row, "scan") else tuple(row)
    if not vals:
        return None, None
    return {"ModulePath": vals[0], "Version": vals[1], "Status": vals[2], "Error": vals[3]}, None


def GetPackageVersionStatesForModule(db: Any, ctx: Any, module_path: str,
                                          version: str) -> Tuple[List[Any], Optional[BaseException]]:
    inner = _inner(db)
    if inner is None:
        return [], None
    sql = (
        "SELECT package_path, module_path, version, status, error "
        "FROM package_version_states WHERE module_path = $1 AND version = $2"
    )
    out: List[Any] = []

    def _row(row: Any) -> None:
        if hasattr(row, "scan"):
            vals = row.scan(str, str, str, int, str)
        else:
            vals = tuple(row)
        if vals and len(vals) >= 5:
            out.append({
                "PackagePath": vals[0], "ModulePath": vals[1],
                "Version": vals[2], "Status": vals[3], "Error": vals[4],
            })

    try:
        inner.RunQuery(ctx, sql, _row, module_path, version)
    except BaseException as e:  # noqa: BLE001
        return out, _err("GetPackageVersionStatesForModule", e)
    return out, None


def GetPackageVersionState(db: Any, ctx: Any, package_path: str, module_path: str,
                                version: str) -> Tuple[Optional[Any], Optional[BaseException]]:
    inner = _inner(db)
    if inner is None:
        return None, None
    sql = (
        "SELECT package_path, module_path, version, status, error FROM package_version_states "
        "WHERE package_path = $1 AND module_path = $2 AND version = $3"
    )
    try:
        row = inner.QueryRow(ctx, sql, package_path, module_path, version)
    except BaseException as e:  # noqa: BLE001
        return None, _err("GetPackageVersionState", e)
    if row is None:
        return None, None
    vals = row.scan(str, str, str, int, str) if hasattr(row, "scan") else tuple(row)
    return {"PackagePath": vals[0], "ModulePath": vals[1], "Version": vals[2],
            "Status": vals[3], "Error": vals[4]}, None


def GetVersionStats(db: Any, ctx: Any) -> Tuple[Optional[Any], Optional[BaseException]]:
    inner = _inner(db)
    if inner is None:
        return None, None
    sql = (
        "SELECT status, COUNT(*) FROM module_version_states GROUP BY status"
    )
    out: dict[int, int] = {}

    def _row(row: Any) -> None:
        if hasattr(row, "scan"):
            vals = row.scan(int, int)
        else:
            vals = tuple(row)
        if vals and len(vals) >= 2:
            out[int(vals[0] or 0)] = int(vals[1] or 0)

    try:
        inner.RunQuery(ctx, sql, _row)
    except BaseException as e:  # noqa: BLE001
        return None, _err("GetVersionStats", e)
    return {"VersionCounts": out}, None


def HasGoMod(db: Any, ctx: Any, module_path: str,
                 version: str) -> Tuple[bool, Optional[BaseException]]:
    inner = _inner(db)
    if inner is None:
        return False, None
    sql = "SELECT has_go_mod FROM module_version_states WHERE module_path = $1 AND version = $2"
    try:
        row = inner.QueryRow(ctx, sql, module_path, version)
    except BaseException as e:  # noqa: BLE001
        return False, _err("HasGoMod", e)
    if row is None:
        return False, None
    vals = row.scan(bool) if hasattr(row, "scan") else tuple(row)
    return bool(vals[0]) if vals else False, None


__all__ = [
    "InsertIndexVersions",
    "InsertNewModuleVersionFromFrontendFetch",
    "UpdateModuleVersionState",
    "UpdateModuleVersionStatus",
    "LatestIndexTimestamp",
    "GetRecentFailedVersions",
    "GetRecentVersions",
    "GetModuleVersionState",
    "GetPackageVersionStatesForModule",
    "GetPackageVersionState",
    "GetVersionStats",
    "HasGoMod",
]
