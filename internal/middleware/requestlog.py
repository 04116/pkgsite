"""Python port of internal/middleware/requestlog.go.

Provides ``Logger`` interface, ``LocalLogger``, and the ``RequestLog``
middleware. GCP Stackdriver integration is not ported; the local
logger emits structured records via Python's stdlib :mod:`logging`.
"""
from __future__ import annotations

import logging
import time
from typing import Any

from starlette.requests import Request
from starlette.responses import Response

from internal.middleware import middleware as _mw


_log = logging.getLogger("pkgsite.request")


# Match the Go file's exported user-agent prefix list.
browserAgentPrefixes = (
    "MobileSafari/",
    "Mozilla/",
    "Opera/",
    "Safari/",
)


def isRobot(userAgent: str) -> bool:
    """Mirrors ``isRobot``: True if UA looks like a bot rather than a browser."""
    ua = (userAgent or "")
    low = ua.lower()
    if "bot/" in low or "robot" in low:
        return True
    for b in browserAgentPrefixes:
        if ua.startswith(b):
            return False
    return True


def translateStatus(code: int) -> int:
    return 200 if code == 0 else code


class Logger:
    """Mirrors ``middleware.Logger`` interface from Go."""

    def Log(self, entry: Any) -> None:  # pragma: no cover - protocol method
        raise NotImplementedError


class LocalLogger(Logger):
    """Mirrors ``middleware.LocalLogger``.

    Writes a one-line summary of each request through stdlib logging,
    matching the Go ``log.Info`` fallback used outside GCP.
    """

    def Log(self, entry: Any) -> None:
        if isinstance(entry, dict):
            status = entry.get("status", "")
            url = entry.get("url", "")
            _log.info("%s %s %s", status, url, {k: v for k, v in entry.items()
                                                       if k not in {"status", "url"}})
        else:
            _log.info("%s", entry)


def RequestLog(lg: Logger) -> _mw.Middleware:
    """Mirrors ``middleware.RequestLog``: log every request via ``lg``."""

    def wrap(h: _mw.Handler) -> _mw.Handler:
        async def inner(request: Request) -> Response:
            start = time.monotonic()
            try:
                lg.Log({
                    "requestType": "request start",
                    "method": request.method,
                    "url": str(request.url),
                })
            except Exception as e:  # pragma: no cover
                _log.warning("RequestLog: start log failed: %s", e)
            resp = await h(request)
            elapsed_ms = (time.monotonic() - start) * 1000.0
            status = translateStatus(getattr(resp, "status_code", 0))
            entry = {
                "requestType": "request end",
                "method": request.method,
                "url": str(request.url),
                "status": status,
                "latency_ms": round(elapsed_ms, 2),
                "isRobot": isRobot(request.headers.get("user-agent", "")),
                "remote": request.client.host if request.client else "",
            }
            try:
                lg.Log(entry)
            except Exception as e:  # pragma: no cover
                _log.warning("RequestLog: end log failed: %s", e)
            return resp

        return inner

    return wrap


__all__ = [
    "Logger",
    "LocalLogger",
    "RequestLog",
    "browserAgentPrefixes",
    "isRobot",
    "translateStatus",
]
