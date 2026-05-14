"""Python port of internal/vuln/url_other.go (non-Windows)."""
from __future__ import annotations

from typing import Tuple


def _convert_file_url_path(host: str, path: str) -> Tuple[str, "Exception | None"]:
    if host not in ("", "localhost"):
        return "", RuntimeError("file URL specifies non-local host")
    return path, None
