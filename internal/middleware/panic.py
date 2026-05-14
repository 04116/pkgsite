"""Python port of internal/middleware/panic.go.

Mirrors Panic: catch any exception from the wrapped handler, log it, and
delegate to the configured panic handler (which produces the response).
"""
from __future__ import annotations

from typing import Awaitable, Callable

from starlette.requests import Request
from starlette.responses import Response

from internal import log as _log
from internal.middleware import middleware as _mw


PanicHandler = Callable[[Request, BaseException], Awaitable[Response]]


def Panic(panic_handler: PanicHandler) -> _mw.Middleware:
    """Return a middleware that funnels handler exceptions to ``panic_handler``."""

    def wrap(h: _mw.Handler) -> _mw.Handler:
        async def inner(request: Request) -> Response:
            try:
                return await h(request)
            except BaseException as e:
                _log.Errorf(None, "middleware.Panic: %v", e)
                return await panic_handler(request, e)

        return inner

    return wrap
