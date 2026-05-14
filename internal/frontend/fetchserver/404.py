"""Python port of internal/frontend/fetchserver/404.go.

The DB-heavy bits (``previousFetchStatusAndResponse``, etc.) need a
real PostgresDB; the simpler helpers ``githubPathRedirect`` and
``pathNotFoundError`` are implemented natively.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Optional

from internal import stdlib as _stdlib
from internal import version as _version
from internal.frontend.page import ErrorPage
from internal.frontend.serrors import (
    InvalidVersionError,
    ServerError,
    ErrUnitNotFoundWithoutFetch,
)
from internal.frontend.urlinfo import IsSupportedVersion
from internal.frontend.versions import ConstructUnitURL


_log = logging.getLogger("pkgsite.frontend.fetchserver.404")


githubRegexp = re.compile(r"(blob|tree)(/[^/]+)?")


def githubPathRedirect(fullPath: str) -> str:
    parts = fullPath.split("/")
    if len(parts) <= 3 or parts[0] != "github.com":
        return ""
    m = githubRegexp.search(fullPath)
    if m is None:
        return ""
    pre = fullPath[: m.start()].rstrip("/")
    post = fullPath[m.end():]
    p = pre + post if post else pre
    return ConstructUnitURL(p, p, getattr(_version, "Latest", "latest"))


def pathNotFoundError(ctx: Any, fullPath: str, requestedVersion: str) -> ServerError:
    if not IsSupportedVersion(fullPath, requestedVersion):
        return InvalidVersionError(fullPath, requestedVersion)
    if _stdlib.Contains(fullPath):
        return ServerError(Status=404)
    path = fullPath
    if requestedVersion != getattr(_version, "Latest", "latest"):
        path = f"{fullPath}@{requestedVersion}"
    return ServerError(
        Status=404,
        Epage=ErrorPage(TemplateName="fetch", MessageData=path),
    )


def ServePathNotFoundPage(server: Any, request: Any, db: Any,
                              fullPath: str, modulePath: str,
                              requestedVersion: str) -> Optional[ServerError]:
    """Best-effort 404 dispatcher.

    Falls back to the simpler ``pathNotFoundError`` path when the
    database APIs needed to resolve a previous fetch attempt are not
    available (Python port).
    """
    if _stdlib.Contains(fullPath):
        return ServerError(Status=404)
    return pathNotFoundError(None, fullPath, requestedVersion)


def stdlibPathForShortcut(ctx: Any, db: Any, shortcut: str) -> str:
    if not _stdlib.Contains(shortcut):
        return ""
    if not hasattr(db, "GetStdlibPathsWithSuffix"):
        return ""
    try:
        matches = list(db.GetStdlibPathsWithSuffix(ctx, shortcut) or [])
    except BaseException as e:
        _log.warning("stdlibPathForShortcut: %s", e)
        return ""
    if len(matches) == 1:
        return matches[0]
    return ""


__all__ = [
    "githubRegexp",
    "githubPathRedirect",
    "pathNotFoundError",
    "ServePathNotFoundPage",
    "stdlibPathForShortcut",
]
