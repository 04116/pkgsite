"""Python port of internal/frontend/redirect.go."""
from __future__ import annotations

from typing import Any

from starlette.responses import RedirectResponse


async def handlePackageDetailsRedirect(server: Any, request: Any) -> RedirectResponse:
    """Redirect ``/pkg/...`` URLs to ``/...``."""
    url_path = request.url.path
    if url_path.startswith("/pkg"):
        url_path = url_path[len("/pkg"):]
    if not url_path:
        url_path = "/"
    return RedirectResponse(url=url_path, status_code=301)


async def handleModuleDetailsRedirect(server: Any, request: Any) -> RedirectResponse:
    """Redirect ``/mod/...`` URLs to ``/...``."""
    url_path = request.url.path
    if url_path.startswith("/mod"):
        url_path = url_path[len("/mod"):]
    if not url_path:
        url_path = "/"
    return RedirectResponse(url=url_path, status_code=301)


def install(server_cls):
    server_cls.handlePackageDetailsRedirect = handlePackageDetailsRedirect
    server_cls.handleModuleDetailsRedirect = handleModuleDetailsRedirect


__all__ = [
    "handlePackageDetailsRedirect",
    "handleModuleDetailsRedirect",
    "install",
]
