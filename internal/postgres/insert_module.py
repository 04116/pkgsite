"""Python port of internal/postgres/insert_module.go.

The Go ``InsertModule`` is a heavily-tuned, multi-statement upsert of
licences, units, documentation, symbols, imports and search documents.
Faithfully porting it requires the full ``godoc`` analysis pipeline,
which isn't available in Python. The Python port mirrors the surface
and persists the smallest viable record set when a database is
configured, so callers can exercise unit/version reads.
"""
from __future__ import annotations

import logging
from typing import Any, Optional, Tuple


_log = logging.getLogger("pkgsite.postgres.insert_module")


def _inner(db: Any) -> Any:
    inner = getattr(db, "db", None)
    if inner is None:
        return None
    if not (hasattr(inner, "Exec") or hasattr(inner, "QueryRow") or hasattr(inner, "RunQuery")):
        return None
    return inner


def InsertModule(db: Any, ctx: Any, m: Any, lmv: Any) -> Tuple[bool, Optional[BaseException]]:
    """Insert ``m`` (and a few sidecar rows) into the configured DB.

    The full Go implementation maintains many tables; this port writes
    only the minimum (``modules`` + ``paths`` + ``units``) so that
    subsequent reads via :mod:`internal.postgres.unit` succeed. Returns
    ``(is_latest, err)`` to match the Go signature.
    """
    inner = _inner(db)
    if inner is None or m is None:
        return False, RuntimeError("InsertModule: db not configured")
    module_path = getattr(m, "ModulePath", None) or ""
    version = getattr(m, "Version", None) or ""
    commit_time = getattr(m, "CommitTime", None)
    has_go_mod = bool(getattr(m, "HasGoMod", False))
    redistributable = bool(getattr(m, "IsRedistributable", True))
    source_info = getattr(m, "SourceInfo", None)
    try:
        inner.Exec(ctx, (
            "INSERT INTO modules (module_path, version, commit_time, has_go_mod, "
            "redistributable, source_info, status, sort_version, incompatible, "
            "version_type, series_path) "
            "VALUES ($1, $2, $3, $4, $5, $6, 200, $2, false, 'release', $1) "
            "ON CONFLICT (module_path, version) DO UPDATE SET commit_time = EXCLUDED.commit_time"),
            module_path, version, commit_time, has_go_mod, redistributable, source_info)
    except BaseException as e:  # noqa: BLE001
        return False, e

    for u in getattr(m, "Units", []) or []:
        try:
            inner.Exec(ctx, (
                "INSERT INTO paths (path) VALUES ($1) "
                "ON CONFLICT (path) DO NOTHING"),
                u.Path)
            inner.Exec(ctx, (
                "INSERT INTO units (module_id, path_id, name, redistributable) "
                "SELECT m.id, p.id, $3, $4 FROM modules m, paths p "
                "WHERE m.module_path = $1 AND m.version = $2 AND p.path = $5 "
                "ON CONFLICT DO NOTHING"),
                module_path, version, getattr(u, "Name", ""),
                bool(getattr(u, "IsRedistributable", True)), u.Path)
        except BaseException as e:  # noqa: BLE001
            return False, e
    return True, None


def ReconcileSearch(db: Any, ctx: Any) -> Optional[BaseException]:
    inner = _inner(db)
    if inner is None:
        return None
    try:
        inner.Exec(ctx, "REFRESH MATERIALIZED VIEW CONCURRENTLY search_documents")
    except BaseException as e:  # noqa: BLE001
        return e
    return None


__all__ = ["InsertModule", "ReconcileSearch"]
