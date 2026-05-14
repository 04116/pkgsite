"""Python port of internal/middleware/middleware.go.

Implements a simple middleware pattern. In Go: ``Middleware = func(http.Handler) http.Handler``.
In Python we operate on Starlette/ASGI handler callables:
``Handler = Callable[[Request], Awaitable[Response]]``.
"""
from __future__ import annotations

from typing import Awaitable, Callable

from starlette.requests import Request
from starlette.responses import Response


Handler = Callable[[Request], Awaitable[Response]]
Middleware = Callable[[Handler], Handler]


def Chain(*middlewares: Middleware) -> Middleware:
    """Compose middlewares so they run in order: Chain(m1, m2)(h) == m1(m2(h))."""

    def wrap(h: Handler) -> Handler:
        wrapped = h
        for m in reversed(middlewares):
            wrapped = m(wrapped)
        return wrapped

    return wrap


def Identity() -> Middleware:
    """Middleware that does nothing."""

    def wrap(h: Handler) -> Handler:
        return h

    return wrap
