"""Python port of internal/middleware/timeout/timeout.go.

Mirrors timeout.Timeout: each request gets at most ``d`` seconds before
the underlying handler is cancelled. Implemented via ``asyncio.wait_for``.
"""
from __future__ import annotations

import asyncio
import datetime
from typing import Awaitable, Callable, Union

from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response

from internal.middleware import middleware as _mw


def Timeout(d: Union[float, datetime.timedelta]) -> _mw.Middleware:
    """Return a middleware that times out each request after duration ``d``.

    ``d`` may be seconds (float) or a ``timedelta``.
    """
    seconds = d.total_seconds() if isinstance(d, datetime.timedelta) else float(d)

    def wrap(h: _mw.Handler) -> _mw.Handler:
        async def inner(request: Request) -> Response:
            try:
                return await asyncio.wait_for(h(request), timeout=seconds)
            except asyncio.TimeoutError:
                return PlainTextResponse(
                    "request timed out",
                    status_code=503,
                    headers={"X-Pkgsite-Timeout": str(seconds)},
                )

        return inner

    return wrap
