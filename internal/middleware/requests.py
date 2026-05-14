"""Python port of internal/middleware/requests.go.

``RequestInfo`` returns an ASGI middleware that constructs an
``internal.RequestInfo`` for each request, registers it under its
``TraceID`` while in flight, and exposes the running set via
``ActiveRequests`` / ``RequestForTraceID``.
"""
from __future__ import annotations

import threading
from typing import Any, Callable, Dict, List, Optional

import internal as _internal


_request_map_lock = threading.Lock()
_request_map: Dict[str, "_internal.RequestInfo"] = {}


class _CaseInsensitiveHeaders(dict):
    """Header mapping that compares keys case-insensitively."""

    def get(self, key, default=None):  # type: ignore[override]
        if not isinstance(key, str):
            return default
        lower = key.lower()
        for k, v in self.items():
            if isinstance(k, str) and k.lower() == lower:
                return v
        return default


class _ScopeRequest:
    """Adapter exposing the small subset ``internal.NewRequestInfo`` needs."""

    __slots__ = ("scope", "url", "headers")

    def __init__(self, scope) -> None:
        self.scope = scope
        path = scope.get("path", "")
        query = scope.get("query_string", b"").decode()
        self.url = path + (("?" + query) if query else "")
        self.headers = _CaseInsensitiveHeaders(
            (k.decode(), v.decode()) for k, v in scope.get("headers", [])
        )


def RequestInfo():
    def wrap(app: Callable):
        async def wrapped(scope, receive, send):
            req = _ScopeRequest(scope)
            ri = _internal.NewRequestInfo(req)
            ri.Cancel = lambda _err=None: None
            registered = False
            if ri.TraceID:
                with _request_map_lock:
                    _request_map[ri.TraceID] = ri
                registered = True
            try:
                scope = dict(scope)
                scope["request_info"] = ri
                await app(scope, receive, send)
            finally:
                if registered:
                    with _request_map_lock:
                        _request_map.pop(ri.TraceID, None)
        return wrapped

    return wrap


def ActiveRequests() -> List["_internal.RequestInfo"]:
    with _request_map_lock:
        items = list(_request_map.values())
    items.sort(key=lambda r: r.Start)
    return items


def RequestForTraceID(id_: str) -> Optional["_internal.RequestInfo"]:
    with _request_map_lock:
        return _request_map.get(id_)
