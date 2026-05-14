"""Python port of internal/postgres/version.go.

Reads/writes version-tracking tables (``modules``,
``latest_module_versions``). Only the read paths used by the live
frontend are wired up; admin/write paths return ``None`` and log a
warning when called against a non-DB ``ds``.
"""
from __future__ import annotations

import dataclasses
import logging
from typing import Any, List, Optional


_log = logging.getLogger("pkgsite.postgres.version")


@dataclasses.dataclass
class _ModuleInfoLite:
    ModulePath: str = ""
    Version: str = ""
    CommitTime: Any = None
    IsRedistributable: bool = False
    HasGoMod: bool = False
    SourceInfo: Any = None


def _new_module_info() -> Any:
    try:
        from internal import ModuleInfo  # type: ignore
        return ModuleInfo()
    except (ImportError, TypeError):
        return _ModuleInfoLite()


def _set(obj: Any, **kwargs: Any) -> Any:
    for k, v in kwargs.items():
        try:
            setattr(obj, k, v)
        except AttributeError:
            pass
    return obj


_PATH_VERSIONS_SQL = """
SELECT
    m.module_path,
    m.version,
    m.commit_time,
    m.redistributable,
    m.has_go_mod,
    m.source_info
FROM modules m
INNER JOIN units u ON u.module_id = m.id
WHERE
    u.v1path_id = (
        SELECT u2.v1path_id
        FROM units as u2
        INNER JOIN paths p ON p.id = u2.path_id
        WHERE p.path = $1
        LIMIT 1
    )
    AND version_type = ANY($2)
ORDER BY
    m.incompatible,
    m.module_path DESC,
    m.sort_version DESC
"""


def _get_path_versions(ctx: Any, db: Any, path: str, version_types: List[str]) -> List[Any]:
    inner = getattr(db, "db", db)
    out: List[Any] = []

    def _row(row: Any) -> None:
        if hasattr(row, "scan"):
            vals = row.scan(str, str, Any, bool, bool, Any)  # type: ignore[arg-type]
        else:
            vals = tuple(row)
        if not vals:
            return
        mi = _new_module_info()
        out.append(_set(mi,
                          ModulePath=vals[0], Version=vals[1],
                          CommitTime=vals[2], IsRedistributable=bool(vals[3]),
                          HasGoMod=bool(vals[4]), SourceInfo=vals[5]))

    inner.RunQuery(ctx, _PATH_VERSIONS_SQL, _row, path, version_types)
    return out


def GetVersionsForPath(db: Any, ctx: Any, path: str) -> List[Any]:
    """Return tagged versions or, if none, pseudo-versions for ``path``."""
    versions = _get_path_versions(ctx, db, path, ["release", "prerelease"])
    if versions:
        return versions
    return _get_path_versions(ctx, db, path, ["pseudo"])


def GetLatestInfo(db: Any, ctx: Any, unitPath: str, modulePath: str,
                     latest_unit_meta: Any = None) -> Any:
    """Return a ``LatestInfo`` for the given unit/module pair.

    Implemented natively against the Postgres-style ``db`` provided.
    Falls back to ``None`` when ``db`` lacks the required query layer.
    """
    inner = getattr(db, "db", db)
    if inner is None or not hasattr(inner, "QueryRow"):
        return None
    try:
        from internal import LatestInfo  # type: ignore
    except (ImportError, TypeError):
        LatestInfo = None  # type: ignore[assignment]
    try:
        row = inner.QueryRow(
            ctx,
            "SELECT good_version, modules.module_path FROM latest_module_versions "
            "JOIN paths ON paths.id = latest_module_versions.module_path_id "
            "JOIN modules ON modules.module_path = paths.path "
            "WHERE paths.path = $1 LIMIT 1",
            modulePath,
        )
        if hasattr(row, "scan"):
            vals = row.scan(str, str)
        else:
            vals = tuple(row or ())
    except BaseException as e:
        _log.warning("GetLatestInfo: %s", e)
        return None
    if not vals:
        return None
    if LatestInfo is None:
        return {"MinorVersion": vals[0], "MajorModulePath": vals[1] or modulePath}
    return LatestInfo(MinorVersion=vals[0], MajorModulePath=vals[1] or modulePath)


def GetLatestModuleVersions(db: Any, ctx: Any, modulePath: str) -> Any:
    inner = getattr(db, "db", db)
    if inner is None or not hasattr(inner, "QueryRow"):
        return None
    try:
        row = inner.QueryRow(
            ctx,
            "SELECT good_version FROM latest_module_versions "
            "JOIN paths ON paths.id = latest_module_versions.module_path_id "
            "WHERE paths.path = $1 LIMIT 1",
            modulePath,
        )
        if hasattr(row, "scan"):
            (good,) = row.scan(str)
        else:
            good = (row or ("",))[0]
    except BaseException as e:
        _log.warning("GetLatestModuleVersions: %s", e)
        return None
    return good or None


def UpdateLatestModuleVersions(db: Any, ctx: Any, lmv: Any) -> Optional[BaseException]:
    """Upsert a row into ``latest_module_versions``. Best-effort port."""
    inner = getattr(db, "db", db)
    if inner is None or not hasattr(inner, "Exec"):
        _log.warning("UpdateLatestModuleVersions: no Exec on db")
        return None
    try:
        inner.Exec(
            ctx,
            "INSERT INTO latest_module_versions "
            "(module_path_id, raw_version, cooked_version, good_version) "
            "VALUES ((SELECT id FROM paths WHERE path=$1), $2, $3, $4) "
            "ON CONFLICT (module_path_id) DO UPDATE SET "
            "raw_version=excluded.raw_version, "
            "cooked_version=excluded.cooked_version, "
            "good_version=excluded.good_version",
            getattr(lmv, "ModulePath", ""),
            getattr(lmv, "RawVersion", ""),
            getattr(lmv, "CookedVersion", ""),
            getattr(lmv, "GoodVersion", ""),
        )
    except BaseException as e:
        return e
    return None


def UpdateLatestModuleVersionsStatus(db: Any, ctx: Any, modulePath: str,
                                        status: int) -> Optional[BaseException]:
    inner = getattr(db, "db", db)
    if inner is None or not hasattr(inner, "Exec"):
        return None
    try:
        inner.Exec(
            ctx,
            "UPDATE latest_module_versions "
            "SET status=$2 "
            "WHERE module_path_id=(SELECT id FROM paths WHERE path=$1)",
            modulePath, int(status),
        )
    except BaseException as e:
        return e
    return None


def UpdateLatestGoodVersion(db: Any, ctx: Any, modulePath: str,
                               version: str) -> Optional[BaseException]:
    inner = getattr(db, "db", db)
    if inner is None or not hasattr(inner, "Exec"):
        return None
    try:
        inner.Exec(
            ctx,
            "UPDATE latest_module_versions "
            "SET good_version=$2 "
            "WHERE module_path_id=(SELECT id FROM paths WHERE path=$1)",
            modulePath, version,
        )
    except BaseException as e:
        return e
    return None


__all__ = [
    "GetVersionsForPath",
    "GetLatestInfo",
    "GetLatestModuleVersions",
    "UpdateLatestModuleVersions",
    "UpdateLatestModuleVersionsStatus",
    "UpdateLatestGoodVersion",
]
