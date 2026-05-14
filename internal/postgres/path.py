"""Python port of internal/postgres/path.go.

Exposes ``GetLatestMajorPathForV1Path`` plus the package-private
``upsertPath``/``upsertPaths`` helpers and the module-level ``GetPathID``
function. The public ``DB`` methods are attached at import time so
``DB.GetLatestMajorPathForV1Path`` works the same as in the Go API.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import internal as _internal
from internal.postgres.postgres import DB as _DB


def _GetLatestMajorPathForV1Path(db_self: Any, ctx: Any,
                                   v1path: str) -> Tuple[str, int, Optional[BaseException]]:
    q = """
        SELECT p.path, m.series_path
        FROM paths p
        INNER JOIN units u ON u.path_id = p.id
        INNER JOIN modules m ON u.module_id = m.id
        WHERE u.v1path_id = (
            SELECT p.id
            FROM paths p
            INNER JOIN units u ON u.v1path_id = p.id
            WHERE p.path = $1
            ORDER BY p.path DESC
            LIMIT 1
        );
    """
    paths: Dict[str, str] = {}

    def collect(rows: Any) -> Optional[BaseException]:
        try:
            for row in rows:
                p = row[0] if isinstance(row, (list, tuple)) else getattr(row, "path", "")
                sp = row[1] if isinstance(row, (list, tuple)) else getattr(row, "series_path", "")
                paths[p] = sp
        except BaseException as e:
            return e
        return None

    if hasattr(db_self.db, "RunQuery"):
        err = db_self.db.RunQuery(ctx, q, collect, v1path)
        if err is not None:
            return "", 0, err
    else:
        return "", 0, RuntimeError("DB.RunQuery is not available")

    maj = 0
    maj_path = ""
    for p, sp in paths.items():
        suffix = _internal.Suffix(v1path, sp)
        mod_path = p
        if suffix and mod_path.endswith("/" + suffix):
            mod_path = mod_path[: -len("/" + suffix)]
        _series, i = _internal.SeriesPathAndMajorVersion(mod_path)
        if i == 0:
            return "", 0, RuntimeError(f"bad module path {mod_path!r}")
        if maj <= i:
            maj = i
            maj_path = p
    if maj == 0:
        maj = 1
    return maj_path, maj, None


def GetPathID(ctx: Any, ddb: Any, path: str) -> Tuple[int, Optional[BaseException]]:
    if ddb is None or not hasattr(ddb, "QueryRow"):
        return 0, RuntimeError("ddb has no QueryRow")
    row = ddb.QueryRow(ctx, "SELECT id FROM paths WHERE path = $1", path)
    from internal.postgres.postgres import _scan_one
    val, err = _scan_one(row)
    return int(val or 0), err


_DB.GetLatestMajorPathForV1Path = _GetLatestMajorPathForV1Path
