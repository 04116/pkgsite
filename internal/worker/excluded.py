"""Python port of internal/worker/excluded.go."""
from __future__ import annotations

import dataclasses
import io
import logging
import os
from typing import IO, Any, List, Tuple


_log = logging.getLogger("pkgsite.worker.excluded")


@dataclasses.dataclass
class exclusion:
    pattern: str = ""
    reason: str = ""


def readExcludedLines(reader: IO[str]) -> Tuple[List[exclusion], BaseException]:
    """Parse a tab-separated exclusion file (``# `` comments allowed)."""
    out: List[exclusion] = []
    for raw in reader:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        sep_idx = -1
        for i, ch in enumerate(line):
            if ch in (" ", "\t"):
                sep_idx = i
                break
        prefix = ""
        reason = ""
        if sep_idx >= 0:
            prefix = line[:sep_idx]
            reason = line[sep_idx + 1:].strip()
        if not reason:
            return out, ValueError(f"missing reason in line {line!r}")
        out.append(exclusion(pattern=prefix, reason=reason))
    return out, None  # type: ignore[return-value]


def PopulateExcluded(ctx: Any, cfg: Any, db: Any) -> None:
    """Insert each line in the exclusion file into the database.

    GCS-hosted exclusion files (``gs://`` URIs) are not supported by the
    Python port; only local files are read.
    """
    location = getattr(cfg, "DynamicExcludeLocation", "")
    if not location:
        return
    if location.startswith("gs://"):
        _log.warning("PopulateExcluded: GCS exclusion files are not supported in the Python port")
        return
    with open(location, "r", encoding="utf-8") as fh:
        lines, err = readExcludedLines(fh)
    if err is not None:
        raise err
    user = os.environ.get("USER") or "worker"
    existing = list(db.GetExcludedPatterns(ctx) or [])
    for line in lines:
        if line.pattern not in existing:
            db.InsertExcludedPattern(ctx, line.pattern, user, line.reason)


__all__ = ["PopulateExcluded", "readExcludedLines", "exclusion"]
