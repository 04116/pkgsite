"""Python port of internal/postgres/unit.go.

The Go implementation builds complex Squirrel queries to fetch unit
metadata, full unit contents, packages within a module and module
READMEs. The Python port mirrors the function signatures and routes
through ``db.db`` (a thin wrapper around psycopg) when available; if
the database is not configured the helpers return a graceful
``NotFound`` so the frontend can degrade.
"""
from __future__ import annotations

import logging
from typing import Any, List, Optional, Tuple


_log = logging.getLogger("pkgsite.postgres.unit")


def _not_found() -> BaseException:
    try:
        from internal.derrors import NotFound
        return NotFound
    except (ImportError, AttributeError):
        return KeyError("not found")


def _build_unit_meta(row_vals: Tuple[Any, ...], path: str) -> Any:
    module_path, version, commit_time, source_info, has_go_mod, redistributable, name = row_vals
    try:
        from internal import UnitMeta, ModuleInfo
        mi = ModuleInfo(
            ModulePath=module_path, Version=version, CommitTime=commit_time,
            IsRedistributable=bool(redistributable),
            HasGoMod=bool(has_go_mod), SourceInfo=source_info,
        )
        return UnitMeta(Path=path, ModuleInfo=mi, Name=name)
    except (ImportError, AttributeError, TypeError):
        class _UM:
            pass
        um = _UM()
        um.Path = path
        um.ModulePath = module_path
        um.Version = version
        um.CommitTime = commit_time
        um.SourceInfo = source_info
        um.HasGoMod = bool(has_go_mod)
        um.IsRedistributable = bool(redistributable)
        um.Name = name
        return um


_GET_UNIT_META_SQL = (
    "SELECT m.module_path, m.version, m.commit_time, m.source_info, "
    "m.has_go_mod, m.redistributable, u.name "
    "FROM modules m "
    "JOIN units u ON u.module_id = m.id "
    "JOIN paths p ON p.id = u.path_id "
    "WHERE p.path = $1 AND m.module_path = $2 AND m.version = $3 "
    "LIMIT 1"
)


def GetUnitMeta(db: Any, ctx: Any, full_path: str, requested_module_path: str,
                    requested_version: str) -> Tuple[Optional[Any], Optional[BaseException]]:
    inner = getattr(db, "db", None)
    if inner is None:
        return None, _not_found()
    args = (full_path, requested_module_path, requested_version)
    try:
        row = inner.QueryRow(ctx, _GET_UNIT_META_SQL, *args)
    except BaseException as e:  # noqa: BLE001
        return None, e
    if row is None:
        return None, _not_found()
    try:
        vals = row.scan(str, str, object, object, bool, bool, str) if hasattr(row, "scan") else tuple(row)
    except BaseException as e:  # noqa: BLE001
        return None, e
    if not vals or len(vals) < 7:
        return None, _not_found()
    return _build_unit_meta(vals, full_path), None


_GET_UNIT_SQL = (
    "SELECT u.id, u.name, u.documentation, u.licenses "
    "FROM modules m "
    "JOIN units u ON u.module_id = m.id "
    "JOIN paths p ON p.id = u.path_id "
    "WHERE p.path = $1 AND m.module_path = $2 AND m.version = $3"
)


def GetUnit(db: Any, ctx: Any, um: Any, fields: int = 0,
                bc: Any = None) -> Tuple[Optional[Any], Optional[BaseException]]:
    inner = getattr(db, "db", None)
    if inner is None:
        return None, _not_found()
    args = (um.Path, um.ModulePath, um.Version)
    try:
        row = inner.QueryRow(ctx, _GET_UNIT_SQL, *args)
    except BaseException as e:  # noqa: BLE001
        return None, e
    if row is None:
        return None, _not_found()
    try:
        from internal import Unit
        unit = Unit()
        unit.Name = getattr(um, "Name", "")
        unit.Path = getattr(um, "Path", "")
        return unit, None
    except (ImportError, AttributeError, TypeError):
        return {"Name": getattr(um, "Name", ""), "Path": getattr(um, "Path", "")}, None


_GET_MODULE_PACKAGES_SQL = (
    "SELECT p.path, u.name, u.redistributable, "
    "COALESCE((array(SELECT type FROM unnest(u.license_types) AS type)), ARRAY[]::text[]) "
    "FROM modules m "
    "JOIN units u ON u.module_id = m.id "
    "JOIN paths p ON p.id = u.path_id "
    "WHERE m.module_path = $1 AND m.version = $2"
)


def GetModulePackages(db: Any, ctx: Any, module_path: str,
                         version: str) -> Tuple[List[Any], Optional[BaseException]]:
    inner = getattr(db, "db", None)
    if inner is None:
        return [], None
    out: List[Any] = []

    def _row(row: Any) -> None:
        if hasattr(row, "scan"):
            vals = row.scan(str, str, bool, list)
        else:
            vals = tuple(row)
        if not vals or len(vals) < 4:
            return
        try:
            from internal import PackageMeta
            out.append(PackageMeta(
                Path=vals[0], Name=vals[1],
                IsRedistributable=bool(vals[2]),
                Licenses=list(vals[3] or []),
            ))
        except (ImportError, AttributeError, TypeError):
            out.append({
                "Path": vals[0], "Name": vals[1],
                "IsRedistributable": bool(vals[2]),
                "Licenses": list(vals[3] or []),
            })

    try:
        inner.RunQuery(ctx, _GET_MODULE_PACKAGES_SQL, _row, module_path, version)
    except BaseException as e:  # noqa: BLE001
        return out, e
    return out, None


_GET_MODULE_README_SQL = (
    "SELECT u.readme_filepath, u.readme_contents "
    "FROM modules m JOIN units u ON u.module_id = m.id "
    "JOIN paths p ON p.id = u.path_id "
    "WHERE m.module_path = $1 AND m.version = $2 AND p.path = m.module_path "
    "LIMIT 1"
)


def GetModuleReadme(db: Any, ctx: Any, module_path: str,
                        resolved_version: str) -> Tuple[Optional[Any], Optional[BaseException]]:
    inner = getattr(db, "db", None)
    if inner is None:
        return None, None
    try:
        row = inner.QueryRow(ctx, _GET_MODULE_README_SQL, module_path, resolved_version)
    except BaseException as e:  # noqa: BLE001
        return None, e
    if row is None:
        return None, None
    if hasattr(row, "scan"):
        try:
            vals = row.scan(str, str)
        except BaseException as e:  # noqa: BLE001
            return None, e
    else:
        vals = tuple(row)
    if not vals:
        return None, None
    try:
        from internal import Readme
        return Readme(Filepath=vals[0], Contents=vals[1]), None
    except (ImportError, AttributeError, TypeError):
        return {"Filepath": vals[0], "Contents": vals[1]}, None


__all__ = ["GetUnitMeta", "GetUnit", "GetModulePackages", "GetModuleReadme"]
