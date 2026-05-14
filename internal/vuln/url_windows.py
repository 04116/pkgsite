"""Python port of internal/vuln/url_windows.go.

Active only on Windows; on other systems ``url_other.py`` provides the
implementation.
"""
from __future__ import annotations

import os.path
from typing import Tuple


def _convert_file_url_path_windows(host: str, path: str) -> Tuple[str, "Exception | None"]:
    if not path or path[0] != "/":
        return "", RuntimeError("path is not absolute")
    if host and host != "localhost":
        return "\\\\" + host + path.replace("/", "\\"), None
    body = path[1:]
    if len(body) < 2 or body[1] != ":":
        return "", RuntimeError("file URL missing drive letter (e.g., file:///C:/path)")
    return os.path.normpath(body), None
