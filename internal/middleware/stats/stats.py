"""Python port of internal/middleware/stats/stats.go.

Replaces the rendered page with a JSON document of statistics about it
(byte-count, FNV-1a hash, response time, status code, and any
caller-recorded ``Other`` stats).

Mirrors:
    Stats() Middleware
    Elapsed(ctx, name) -> callable that records elapsed ms
    PageStats dataclass
"""
from __future__ import annotations

import dataclasses
import json
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, Dict, Optional

from starlette.requests import Request
from starlette.responses import Response

from internal.middleware import middleware as _mw


class _StatsKey:
    """Sentinel mirroring Go's statsKey struct (used only as a request.state attr)."""


_STATE_ATTR = "_pkgsite_stats_other"


@dataclass
class PageStats:
    MillisToFirstByte: int = 0
    MillisToLastByte: int = 0
    Hash: int = 0
    Size: int = 0
    StatusCode: int = 0
    Other: Dict[str, Any] = field(default_factory=dict)


def _fnv64a(data: bytes) -> int:
    h = 0xCBF29CE484222325
    for b in data:
        h ^= b
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def Stats() -> _mw.Middleware:
    """Wrap a handler so its response is replaced by a JSON stats document."""

    def wrap(h: _mw.Handler) -> _mw.Handler:
        async def inner(request: Request) -> Response:
            other: Dict[str, Any] = {}
            setattr(request.state, _STATE_ATTR, other)
            start = time.monotonic()
            resp = await h(request)
            ms_first = int((time.monotonic() - start) * 1000)
            body = resp.body if hasattr(resp, "body") else b""
            stats = PageStats(
                MillisToFirstByte=ms_first,
                MillisToLastByte=ms_first,
                Hash=_fnv64a(body) if body else 0,
                Size=len(body) if body else 0,
                StatusCode=resp.status_code,
                Other=other,
            )
            return Response(
                content=json.dumps(dataclasses.asdict(stats)),
                media_type="application/json",
                status_code=200,
            )

        return inner

    return wrap


def _set(ctx: Any, key: str, value: Any) -> None:
    other = None
    if hasattr(ctx, "state") and hasattr(ctx.state, _STATE_ATTR):
        other = getattr(ctx.state, _STATE_ATTR)
    elif isinstance(ctx, dict):
        other = ctx.get(_STATE_ATTR)
    if not isinstance(other, dict):
        return
    if key not in other:
        other[key] = value
    elif isinstance(other[key], list):
        other[key].append(value)
    else:
        other[key] = [other[key], value]


def Elapsed(ctx: Any, name: str) -> Callable[[], None]:
    """Return a callable that records ``time.now() - start`` ms under ``name + " ms"``."""
    start = time.monotonic()

    def done() -> None:
        ms = int((time.monotonic() - start) * 1000)
        _set(ctx, name + " ms", ms)

    return done
