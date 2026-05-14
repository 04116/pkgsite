"""Python port of internal/postgres/stdlib.go."""
from __future__ import annotations

from typing import Any, List


_GET_STDLIB_PATHS_WITH_SUFFIX_SQL = """
SELECT p.path
FROM units u
INNER JOIN paths p ON p.id = u.path_id
WHERE module_id = (
    SELECT id
    FROM modules
    WHERE module_path = $1
    ORDER BY version_type = 'release' DESC, sort_version DESC
    LIMIT 1)
    AND u.name != ''
    AND p.path NOT LIKE 'cmd/%'
    AND p.path NOT LIKE 'internal/%'
    AND p.path NOT LIKE '%/internal/%'
    AND p.path LIKE '%/' || $2
ORDER BY p.path
"""


def GetStdlibPathsWithSuffix(db: Any, ctx: Any, suffix: str) -> List[str]:
    """Return stdlib paths whose last component is ``suffix``.

    Mirrors the Go ``DB.GetStdlibPathsWithSuffix``. Excludes ``cmd/`` and
    internal packages.
    """
    inner = getattr(db, "db", db)
    try:
        from internal.stdlib import ModulePath as _StdlibModulePath
    except (ImportError, AttributeError):
        _StdlibModulePath = "std"

    out: List[str] = []

    def _row(row: Any) -> None:
        if hasattr(row, "scan"):
            (p,) = row.scan(str)
        else:
            p = row[0]
        out.append(p)

    inner.RunQuery(ctx, _GET_STDLIB_PATHS_WITH_SUFFIX_SQL, _row,
                    _StdlibModulePath, suffix)
    return out


__all__ = ["GetStdlibPathsWithSuffix"]
