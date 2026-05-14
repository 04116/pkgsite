"""Python port of internal/postgres/excluded.go."""
from __future__ import annotations

from typing import Any, List, Optional, Tuple


def excludes(pattern: str, path: str, version: str) -> bool:
    is_exact = pattern.startswith("exact:")
    if is_exact:
        pattern = pattern[len("exact:"):]
    if "@" in pattern:
        mod, _, ver = pattern.partition("@")
        if is_exact:
            return mod == path and ver == version
        return mod.lower() == path.lower() and ver == version
    pattern = pattern.rstrip("/")
    if is_exact:
        return pattern == path or path.startswith(pattern + "/")
    return (pattern.lower() == path.lower()
            or path.lower().startswith(pattern.lower() + "/"))


def _IsExcluded(db_self: Any, ctx: Any, path: str,
                 version: str) -> bool:
    eps = []
    if db_self.expoller is not None and hasattr(db_self.expoller, "Current"):
        cur = db_self.expoller.Current()
        if isinstance(cur, list):
            eps = cur
    for pattern in eps:
        if excludes(pattern, path, version):
            from internal import log as _log
            _log.Infof(ctx,
                       "path %q and version %q matched excluded pattern %q",
                       path, version, pattern)
            return True
    return False


def _InsertExcludedPattern(db_self: Any, ctx: Any, pattern: str, user: str,
                            reason: str) -> Optional[BaseException]:
    _, err = db_self.db.Exec(
        ctx,
        "INSERT INTO excluded_prefixes (prefix, created_by, reason) VALUES ($1, $2, $3)",
        pattern, user, reason,
    )
    if err is None and db_self.expoller is not None:
        try:
            db_self.expoller.Poll(ctx)
        except BaseException:
            pass
    return err


def _GetExcludedPatterns(db_self: Any,
                          ctx: Any) -> Tuple[List[str], Optional[BaseException]]:
    return getExcludedPatterns(ctx, db_self.db), None


def getExcludedPatterns(ctx: Any, db: Any) -> List[str]:
    if db is None or not hasattr(db, "Query"):
        return []
    rows, err = db.Query(ctx, "SELECT prefix FROM excluded_prefixes")
    if err is not None or rows is None:
        return []
    out: List[str] = []
    try:
        # ``internal.database.Rows`` mirrors Go's ``sql.Rows`` API:
        # ``Next()`` advances, ``Values()`` returns the row tuple.
        while rows.Next():
            values = rows.Values()
            if values:
                v = values[0]
                if v is not None:
                    out.append(v)
    finally:
        if hasattr(rows, "Close"):
            try:
                rows.Close()
            except BaseException:
                pass
    return out


def _install(DB: Any) -> None:
    DB.IsExcluded = _IsExcluded
    DB.InsertExcludedPattern = _InsertExcludedPattern
    DB.GetExcludedPatterns = _GetExcludedPatterns


from internal.postgres.postgres import DB as _DB  # noqa: E402
_install(_DB)
