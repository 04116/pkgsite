"""Python port of internal/postgres/delete.go."""
from __future__ import annotations

import logging
from typing import Any, List

_log = logging.getLogger("pkgsite.postgres.delete")


def DeleteModule(db: Any, ctx: Any, modulePath: str, resolvedVersion: str) -> None:
    """Delete a (module, version) pair from the database.

    Requires a :class:`internal.postgres.DB` instance with an underlying
    ``internal.database.DB``. Mirrors the Go implementation.
    """
    inner = getattr(db, "Underlying", lambda: None)()
    if inner is None:
        raise RuntimeError("DeleteModule: no underlying database")

    def _do(tx: Any) -> None:
        tx.Exec(ctx,
                 "DELETE FROM modules WHERE module_path=$1 AND version=$2",
                 modulePath, resolvedVersion)
        tx.Exec(ctx,
                 "DELETE FROM version_map WHERE module_path = $1 AND resolved_version = $2",
                 modulePath, resolvedVersion)
        row = tx.QueryRow(ctx,
                           "SELECT 1 FROM modules WHERE module_path=$1 LIMIT 1",
                           modulePath)
        # If at least one row exists, leave latest_module_versions alone.
        try:
            row_exists = bool(row.scan_one())
        except BaseException:
            row_exists = False
        if row_exists:
            return
        tx.Exec(ctx, (
            "DELETE FROM latest_module_versions "
            "WHERE module_path_id = (SELECT id FROM paths WHERE path = $1)"
        ), modulePath)
        tx.Exec(ctx, (
            "DELETE FROM imports_unique WHERE from_module_path = $1"
        ), modulePath)
    return inner.Transact(ctx, "default", _do)


def DeletePseudoversionsExcept(db: Any, ctx: Any, modulePath: str,
                                 resolvedVersion: str) -> List[str]:
    """Delete pseudo-versions of ``modulePath`` older than ``resolvedVersion``.

    Returns the list of deleted versions, matching the Go signature.
    """
    inner = getattr(db, "Underlying", lambda: None)()
    if inner is None:
        raise RuntimeError("DeletePseudoversionsExcept: no underlying database")
    versions: List[str] = []

    def _do(tx: Any) -> None:
        rows = tx.Query(ctx, (
            "SELECT version FROM modules WHERE module_path = $1 "
            "AND version_type = 'pseudo' AND version != $2"
        ), modulePath, resolvedVersion)
        for r in rows:
            try:
                versions.append(r[0])
            except BaseException:
                continue
        tx.Exec(ctx, (
            "DELETE FROM modules WHERE module_path = $1 "
            "AND version_type = 'pseudo' AND version != $2"
        ), modulePath, resolvedVersion)
    inner.Transact(ctx, "default", _do)
    return versions


def install(db_cls):
    """Attach DeleteModule and DeletePseudoversionsExcept to the DB class."""
    db_cls.DeleteModule = lambda self, ctx, mp, ver: DeleteModule(self, ctx, mp, ver)
    db_cls.DeletePseudoversionsExcept = lambda self, ctx, mp, ver: \
        DeletePseudoversionsExcept(self, ctx, mp, ver)


__all__ = ["DeleteModule", "DeletePseudoversionsExcept", "install"]
