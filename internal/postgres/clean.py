"""Python port of internal/postgres/clean.go.

Helpers to identify and remove unwanted module versions from the
database. Mirrors the Go ``GetModuleVersionsToClean``,
``CleanModuleVersions`` and ``CleanAllModuleVersions`` functions and
drives them against the same SQL.
"""
from __future__ import annotations

import dataclasses
from typing import Any, List, Optional


@dataclasses.dataclass
class _Modver:
    Path: str = ""
    Version: str = ""


def _modver(path: str, version: str) -> Any:
    """Construct a :class:`internal.Modver` if available, else a stand-in."""
    try:
        from internal import Modver  # type: ignore
        return Modver(Path=path, Version=version)
    except (ImportError, TypeError):
        return _Modver(Path=path, Version=version)


_GET_PSEUDO_VERSIONS_TO_CLEAN_SQL = """
    SELECT
        m.module_path,
        m.version
    FROM
        modules m
    LEFT JOIN
        (
            SELECT p.path, l.good_version
            FROM latest_module_versions l
            JOIN paths p ON p.id = l.module_path_id
            WHERE l.good_version != ''
        ) latest ON m.module_path = latest.path AND m.version = latest.good_version
    LEFT JOIN
        search_documents sd ON m.module_path = sd.module_path AND m.version = sd.version
    LEFT JOIN
        (
            SELECT module_path, resolved_version
            FROM version_map
            WHERE requested_version IN ('master', 'main', 'dev.fuzz')
        ) vm_filtered ON m.module_path = vm_filtered.module_path AND m.version = vm_filtered.resolved_version
    WHERE
        m.version_type = 'pseudo'
        AND CURRENT_TIMESTAMP - m.updated_at > make_interval(days => $1)
        AND latest.path IS NULL
        AND sd.module_path IS NULL
        AND vm_filtered.module_path IS NULL
    LIMIT $2
"""


def GetModuleVersionsToClean(db: Any, ctx: Any, days_old: int, limit: int) -> List[Any]:
    """Return module versions safe to remove (pseudo, stale, not latest)."""
    inner = getattr(db, "db", db)
    out: List[Any] = []

    def _row(row: Any) -> None:
        if hasattr(row, "scan"):
            path, version = row.scan(str, str)
        else:
            path, version = row[0], row[1]
        out.append(_modver(path, version))

    inner.RunQuery(ctx, _GET_PSEUDO_VERSIONS_TO_CLEAN_SQL, _row, days_old, limit)
    return out


def CleanModuleVersions(db: Any, ctx: Any, mvs: List[Any], reason: str) -> Optional[BaseException]:
    """Delete module versions and update their status to "cleaned"."""
    try:
        from internal.derrors import Cleaned as _Cleaned, ToStatus as _ToStatus
        status = _ToStatus(_Cleaned)
    except (ImportError, AttributeError):
        status = 480  # Go default for "cleaned" in derrors.
    for mv in mvs:
        path = getattr(mv, "Path", "")
        version = getattr(mv, "Version", "")
        if hasattr(db, "UpdateModuleVersionStatus"):
            db.UpdateModuleVersionStatus(ctx, path, version, status, reason)
        if hasattr(db, "DeleteModule"):
            db.DeleteModule(ctx, path, version)
        else:
            from internal.postgres.delete import DeleteModule
            DeleteModule(db, ctx, path, version)
    return None


def CleanAllModuleVersions(db: Any, ctx: Any, module_path: str, reason: str) -> Optional[BaseException]:
    """Delete all versions of the given module path and mark them cleaned."""
    inner = getattr(db, "db", db)
    mvs: List[Any] = []

    def _row(row: Any) -> None:
        if hasattr(row, "scan"):
            (v,) = row.scan(str)
        else:
            v = row[0]
        mvs.append(_modver(module_path, v))

    inner.RunQuery(
        ctx,
        "SELECT version FROM modules WHERE module_path = $1",
        _row,
        module_path,
    )
    return CleanModuleVersions(db, ctx, mvs, reason)


__all__ = [
    "GetModuleVersionsToClean",
    "CleanModuleVersions",
    "CleanAllModuleVersions",
]
