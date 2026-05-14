"""Python port of internal/frontend/fetchserver/fetch.go.

The full Go fetch flow drives the worker via Postgres queues plus
OpenCensus stats. The Python port provides the ``FetchServer`` shell
and the high-level ``ServeFetch`` entry point with a clear error
indicating that on-demand fetch requires a real PostgresDB and queue.
"""
from __future__ import annotations

import dataclasses
import logging
from typing import Any, Optional

from internal.frontend.serrors import (
    DatasourceNotSupportedError,
    ServerError,
)
from internal.frontend.urlinfo import ExtractURLPathInfo, UserError


_log = logging.getLogger("pkgsite.frontend.fetchserver.fetch")
fetchTimeout = 30.0
pollEvery = 1.0
statusNotFoundInVersionMap = 470


# Sentinel errors mirroring the Go names.
errModuleDoesNotExist = Exception("module does not exist")
errPathDoesNotExistInModule = Exception("path does not exist in module")


@dataclasses.dataclass
class FetchServer:
    Queue: Any = None
    TaskIDChangeInterval: float = 600.0

    async def ServeFetch(self, request: Any, ds: Any) -> Optional[ServerError]:
        if not hasattr(ds, "GetModuleInfo"):
            return DatasourceNotSupportedError()
        if request.method != "POST":
            return ServerError(Status=404)
        path = request.url.path
        if path.startswith("/fetch"):
            path = path[len("/fetch"):]
        try:
            info = ExtractURLPathInfo(path)
        except UserError as e:
            return ServerError(Status=400, Err=e)
        # Without the queue + worker port we can't truly enqueue.
        _log.warning(
            "ServeFetch(%s): on-demand fetch is not implemented in the Python port",
            info.FullPath,
        )
        return ServerError(Status=501, ResponseText="fetch is not supported")

    async def ServePathNotFoundPage(self, request: Any, db: Any,
                                       fullPath: str, modulePath: str,
                                       requestedVersion: str) -> Optional[ServerError]:
        # The Go file is named ``404.go`` (and ``404.py`` here). Python
        # cannot import that name directly, so the parent package exposes
        # ``ServePathNotFoundPage`` after loading it via ``importlib``.
        from internal.frontend.fetchserver import ServePathNotFoundPage
        return ServePathNotFoundPage(self, request, db, fullPath, modulePath,
                                       requestedVersion)


@dataclasses.dataclass
class fetchResult:
    modulePath: str = ""
    goModPath: str = ""
    status: int = 0
    resolvedVersion: str = ""
    responseText: str = ""
    err: Optional[BaseException] = None
    updatedAt: Any = None


def fetchAndPoll(server: FetchServer, ctx: Any, ds: Any, modulePath: str,
                    fullPath: str, requestedVersion: str) -> tuple:
    """Stub: returns 501 because on-demand fetch requires the worker."""
    return 501, "fetchAndPoll is not implemented in the Python port"


__all__ = [
    "FetchServer",
    "fetchResult",
    "fetchTimeout",
    "pollEvery",
    "statusNotFoundInVersionMap",
    "errModuleDoesNotExist",
    "errPathDoesNotExistInModule",
    "fetchAndPoll",
]
