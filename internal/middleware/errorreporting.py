"""Python port of internal/middleware/errorreporting.go.

``ErrorReporting`` wraps an ASGI application: any 5xx response (other
than the well-known soft errors that are silently dropped in Go) is
forwarded to the configured ``Reporter``.
"""
from __future__ import annotations

from typing import Any, Callable

from internal import config as _config
from internal import derrors as _derrors


def ErrorReporting(reporter: Any):
    def wrap(app: Callable):
        async def wrapped(scope, receive, send):
            state = {"status": 0, "bypass": False}

            async def _send(message):
                if message["type"] == "http.response.start":
                    state["status"] = message["status"]
                    headers = message.get("headers") or []
                    new_headers = []
                    for k, v in headers:
                        if (k.decode().lower()
                                == _config.BypassErrorReportingHeader.lower()
                                and v.decode() == "true"):
                            state["bypass"] = True
                            continue
                        new_headers.append((k, v))
                    message = dict(message, headers=new_headers)
                await send(message)

            await app(scope, receive, _send)
            status = state["status"]
            if state["bypass"] or status < 500:
                return
            if status == 503:
                return
            if status in (_derrors.ToStatus(_derrors.ProxyTimedOut),
                          _derrors.ToStatus(_derrors.ProxyError),
                          _derrors.ToStatus(_derrors.VulnDBError)):
                return
            path = scope.get("path", "")
            err = RuntimeError(
                f"handler for {path!r} returned status code {status}"
            )
            if reporter is not None and hasattr(reporter, "Report"):
                reporter.Report(err, scope, None)
        return wrapped

    return wrap
