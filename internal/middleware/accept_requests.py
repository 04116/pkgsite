"""Python port of internal/middleware/accept_requests.go.

Mirrors AcceptRequests: serves 405 for any method not on the given list,
and 414 for any URI exceeding maxURILength.
"""
from __future__ import annotations

from typing import Awaitable, Callable

from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response

from internal.middleware import middleware as _mw


maxURILength = 1000


def AcceptRequests(*methods: str) -> _mw.Middleware:
    allowed = {m.upper() for m in methods}

    def wrap(h: _mw.Handler) -> _mw.Handler:
        async def inner(request: Request) -> Response:
            url_str = str(request.url)
            if len(url_str) >= maxURILength:
                return PlainTextResponse("Request-URI Too Long", status_code=414)
            if request.method.upper() in allowed:
                return await h(request)
            return PlainTextResponse("Method Not Allowed", status_code=405)

        return inner

    return wrap
