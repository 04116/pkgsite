"""Python port of internal/postgres/version_map.go.

Reads and writes rows in the ``version_map`` table.
"""
from __future__ import annotations

import dataclasses
from typing import Any, List, Optional


_VERSION_MAP_COLS = (
    "module_path",
    "requested_version",
    "resolved_version",
    "go_mod_path",
    "status",
    "error",
    "updated_at",
)


@dataclasses.dataclass
class _VersionMapLite:
    ModulePath: str = ""
    RequestedVersion: str = ""
    ResolvedVersion: str = ""
    GoModPath: str = ""
    Status: int = 0
    Error: str = ""
    UpdatedAt: Any = None


def _new_vm() -> Any:
    try:
        from internal import VersionMap  # type: ignore
        return VersionMap()
    except (ImportError, TypeError):
        return _VersionMapLite()


def _set(vm: Any, **kwargs: Any) -> Any:
    for k, v in kwargs.items():
        try:
            setattr(vm, k, v)
        except AttributeError:
            pass
    return vm


def UpsertVersionMap(db: Any, ctx: Any, vm: Any) -> Optional[BaseException]:
    """Insert/update a ``version_map`` row."""
    inner = getattr(db, "db", db)
    module_id = 0
    resolved = getattr(vm, "ResolvedVersion", "")
    module_path = getattr(vm, "ModulePath", "")
    if resolved:
        try:
            row = inner.QueryRow(
                ctx,
                "SELECT id FROM modules WHERE module_path=$1 AND version=$2",
                module_path, resolved,
            )
            if hasattr(row, "scan_one"):
                module_id = int(row.scan_one() or 0)
            elif hasattr(row, "scan"):
                module_id = int((row.scan(int) or [0])[0])
        except BaseException:
            module_id = 0
    sort_version = ""
    if resolved:
        try:
            from internal.version import ForSorting
            sort_version = ForSorting(resolved)
        except (ImportError, AttributeError):
            sort_version = resolved
    sql = (
        "INSERT INTO version_map("
        "module_path, requested_version, resolved_version, go_mod_path, "
        "status, error, sort_version, module_id"
        ") VALUES($1,$2,$3,$4,$5,$6,$7,$8) "
        "ON CONFLICT (module_path, requested_version) DO UPDATE SET "
        "module_path=excluded.module_path,"
        "go_mod_path=excluded.go_mod_path,"
        "requested_version=excluded.requested_version,"
        "resolved_version=excluded.resolved_version,"
        "status=excluded.status,"
        "error=excluded.error,"
        "sort_version=excluded.sort_version,"
        "module_id=excluded.module_id"
    )
    try:
        inner.Exec(
            ctx, sql,
            module_path,
            getattr(vm, "RequestedVersion", ""),
            resolved,
            getattr(vm, "GoModPath", ""),
            getattr(vm, "Status", 0),
            getattr(vm, "Error", ""),
            sort_version,
            module_id,
        )
    except BaseException as e:
        return e
    return None


def _scan_vm(row: Any) -> Any:
    if hasattr(row, "scan"):
        vals = row.scan(str, str, str, str, int, str, Any)  # type: ignore[arg-type]
    else:
        vals = tuple(row)
    if vals is None:
        return None
    vm = _new_vm()
    return _set(vm, ModulePath=vals[0], RequestedVersion=vals[1],
                  ResolvedVersion=vals[2], GoModPath=vals[3],
                  Status=int(vals[4] or 0), Error=vals[5] or "",
                  UpdatedAt=vals[6])


def GetVersionMap(db: Any, ctx: Any, module_path: str,
                    requested_version: str) -> Any:
    """Return the ``version_map`` row for ``(module_path, requested_version)``."""
    if not module_path:
        raise ValueError("modulePath must be specified")
    inner = getattr(db, "db", db)
    cols = ", ".join(_VERSION_MAP_COLS)
    sql = (
        f"SELECT {cols} FROM version_map "
        "WHERE module_path=$1 AND requested_version=$2"
    )
    row = inner.QueryRow(ctx, sql, module_path, requested_version)
    return _scan_vm(row)


def GetVersionMaps(db: Any, ctx: Any, paths: List[str], requested_version: str) -> List[Any]:
    """Return all version maps matching any of ``paths`` and the version."""
    inner = getattr(db, "db", db)
    cols = ", ".join(_VERSION_MAP_COLS)
    sql = (
        f"SELECT {cols} FROM version_map "
        "WHERE module_path = ANY($1) "
        "AND (requested_version=$2 OR resolved_version=$2) "
        "ORDER BY module_path DESC"
    )
    out: List[Any] = []
    seen: set = set()

    def _collect(row: Any) -> None:
        vm = _scan_vm(row)
        if vm is None:
            return
        if getattr(vm, "ModulePath", "") in seen:
            return
        seen.add(getattr(vm, "ModulePath", ""))
        out.append(vm)

    inner.RunQuery(ctx, sql, _collect, list(paths), requested_version)
    return out


__all__ = ["UpsertVersionMap", "GetVersionMap", "GetVersionMaps"]
