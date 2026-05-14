"""Python port of internal/postgres/details.go.

Reads detail-page data from the database: nested modules, imported-by
counts, module info.
"""
from __future__ import annotations

import dataclasses
import json
import logging
from typing import Any, List, Optional


_log = logging.getLogger("pkgsite.postgres.details")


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


def _scan_module_info(row: Any) -> Any:
    if hasattr(row, "scan"):
        vals = row.scan(str, str, Any, bool, bool, Any)  # type: ignore[arg-type]
    elif row is None:
        return None
    else:
        vals = tuple(row)
    if not vals:
        return None
    mi = _new_module_info()
    si = vals[5]
    if isinstance(si, (bytes, bytearray)):
        try:
            si = json.loads(si)
        except json.JSONDecodeError:
            si = None
    _set(mi,
           ModulePath=vals[0], Version=vals[1], CommitTime=vals[2],
           IsRedistributable=bool(vals[3]), HasGoMod=bool(vals[4]),
           SourceInfo=si)
    return mi


_NESTED_MODULES_SQL = """
SELECT DISTINCT ON (series_path)
    m.module_path, m.version, m.commit_time,
    m.redistributable, m.has_go_mod, m.source_info
FROM modules m
WHERE m.module_path LIKE $1 || '/%'
ORDER BY
    m.series_path,
    m.incompatible,
    m.version_type = 'release' DESC,
    m.sort_version DESC
"""


def GetNestedModules(db: Any, ctx: Any, module_path: str) -> List[Any]:
    inner = getattr(db, "db", db)
    out: List[Any] = []

    def _row(row: Any) -> None:
        mi = _scan_module_info(row)
        if mi is None:
            return
        excluded = False
        if hasattr(db, "IsExcluded"):
            try:
                excluded = bool(db.IsExcluded(ctx, mi.ModulePath, mi.Version))
            except BaseException:
                excluded = False
        if not excluded:
            out.append(mi)

    try:
        from internal import SeriesPathForModule
        series = SeriesPathForModule(module_path)
    except (ImportError, AttributeError):
        series = module_path
    inner.RunQuery(ctx, _NESTED_MODULES_SQL, _row, series)
    return out


_IMPORTED_BY_SQL = """
SELECT DISTINCT from_path
FROM imports_unique
WHERE to_path = $1
  AND from_module_path <> $2
  AND from_path >= $3
ORDER BY from_path
LIMIT $4
"""


def GetImportedBy(db: Any, ctx: Any, pkg_path: str, module_path: str,
                     start: str, limit: int) -> List[str]:
    if not pkg_path:
        raise ValueError("pkgPath cannot be empty")
    inner = getattr(db, "db", db)
    out: List[str] = []

    def _row(row: Any) -> None:
        if hasattr(row, "scan"):
            (path,) = row.scan(str)
        else:
            path = row[0]
        out.append(path)

    inner.RunQuery(ctx, _IMPORTED_BY_SQL, _row, pkg_path, module_path, start, limit)
    return out


def GetImportedByCount(db: Any, ctx: Any, pkg_path: str, module_path: str) -> int:
    if not pkg_path:
        raise ValueError("pkgPath cannot be empty")
    inner = getattr(db, "db", db)
    try:
        row = inner.QueryRow(
            ctx,
            "SELECT imported_by_count FROM search_documents WHERE package_path = $1",
            pkg_path,
        )
        if hasattr(row, "scan"):
            (n,) = row.scan(int)
        else:
            n = (row or [0])[0]
    except BaseException as e:
        _log.warning("GetImportedByCount: %s", e)
        return 0
    return int(n or 0)


def GetModuleInfo(db: Any, ctx: Any, module_path: str, resolved_version: str) -> Any:
    inner = getattr(db, "db", db)
    sql = (
        "SELECT module_path, version, commit_time, redistributable, "
        "has_go_mod, source_info FROM modules "
        "WHERE module_path = $1 AND version = $2"
    )
    row = inner.QueryRow(ctx, sql, module_path, resolved_version)
    return _scan_module_info(row)


def Scan(value: Any, ptr: Any) -> Optional[BaseException]:
    """Mirror of ``jsonbScanner.Scan``: unmarshal ``value`` (jsonb bytes) into ``ptr``."""
    if value is None:
        return None
    if isinstance(value, (bytes, bytearray)):
        try:
            data = json.loads(value)
        except json.JSONDecodeError as e:
            return e
    else:
        data = value
    try:
        if hasattr(ptr, "__setstate__"):
            ptr.__setstate__(data)
        elif isinstance(ptr, dict):
            ptr.clear()
            ptr.update(data)
        else:
            for k, v in (data or {}).items():
                try:
                    setattr(ptr, k, v)
                except AttributeError:
                    pass
    except BaseException as e:
        return e
    return None


__all__ = [
    "GetNestedModules",
    "GetImportedBy",
    "GetImportedByCount",
    "GetModuleInfo",
    "Scan",
]
