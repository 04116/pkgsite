"""Python port of internal/vuln/url.go.

``URLToFilePath`` converts a ``file://`` URL to an absolute filesystem path.
"""
from __future__ import annotations

import os
import os.path
from typing import Tuple
from urllib.parse import ParseResult, urlparse


_err_not_absolute = "path is not absolute"


def URLToFilePath(u) -> Tuple[str, "Exception | None"]:
    if isinstance(u, str):
        u = urlparse(u)
    if u.scheme != "file":
        return "", RuntimeError("non-file URL")
    if u.path == "":
        if u.netloc or not getattr(u, "params", ""):
            return "", RuntimeError("file URL missing path")
        return _check_abs(getattr(u, "params", ""))
    path, err = _convert_file_url_path(u.netloc, u.path)
    if err is not None:
        return path, err
    return _check_abs(path)


def _check_abs(path: str) -> Tuple[str, "Exception | None"]:
    if not os.path.isabs(path):
        return "", RuntimeError(_err_not_absolute)
    return path, None
