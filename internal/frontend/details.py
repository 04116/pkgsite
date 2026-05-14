"""Python port of internal/frontend/details.go."""
from __future__ import annotations

import logging
from typing import Any, Optional

from starlette.responses import RedirectResponse, Response

from internal import stdlib as _stdlib
from internal.frontend.serrors import (
    InvalidVersionError,
    ServerError,
)
from internal.frontend.urlinfo import (
    ExtractURLPathInfo,
    IsSupportedVersion,
    UserError,
)


_log = logging.getLogger("pkgsite.frontend.details")


async def serveDetails(server: Any, request: Any, ds: Any) -> Optional[Response]:
    """Dispatch ``/<path>[@version]`` requests to the unit page.

    Mirrors ``(*Server).serveDetails``. Returns a response or raises a
    :class:`internal.frontend.serrors.ServerError` on hard failure.
    """
    if request.method not in ("GET", "HEAD"):
        raise ServerError(Status=405)
    path = request.url.path
    if path == "/":
        return await server.serve_homepage(request)
    if path.endswith("/"):
        return RedirectResponse(url=path.rstrip("/"), status_code=301)
    try:
        info = ExtractURLPathInfo(path)
    except UserError as e:
        from internal.frontend.page import ErrorPage
        raise ServerError(
            Status=400, Err=e,
            Epage=ErrorPage(MessageData=e.UserMessage),
        )
    if not IsSupportedVersion(info.FullPath, info.RequestedVersion):
        raise InvalidVersionError(info.FullPath, info.RequestedVersion)
    redirect = stdlibRedirectURL(info.FullPath)
    if redirect:
        return RedirectResponse(url=redirect, status_code=301)
    checkExcluded(None, ds, info.FullPath, info.RequestedVersion)
    return await server.serve_unit(request)


def stdlibRedirectURL(fullPath: str) -> str:
    """Return the canonical pkgsite URL for a stdlib mirror path."""
    github_repo = getattr(_stdlib, "GitHubRepo", "github.com/golang/go")
    if not fullPath.startswith(github_repo):
        return ""
    if fullPath == github_repo or fullPath == github_repo + "/src":
        return "/std"
    rest = fullPath[len(github_repo) + 1:]
    if rest.startswith("src/"):
        rest = rest[len("src/"):]
    if rest == fullPath:
        return ""
    return "/" + rest


def checkExcluded(ctx: Any, ds: Any, fullPath: str, version: str) -> None:
    if not hasattr(ds, "IsExcluded"):
        return
    try:
        excluded = ds.IsExcluded(ctx, fullPath, version)
    except BaseException as e:
        _log.warning("checkExcluded: %s", e)
        return
    if excluded:
        raise ServerError(Status=404)


def install(server_cls):
    server_cls.serveDetails = lambda self, r, ds: serveDetails(self, r, ds)


__all__ = [
    "serveDetails",
    "stdlibRedirectURL",
    "checkExcluded",
    "install",
]
