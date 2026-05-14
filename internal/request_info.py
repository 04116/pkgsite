"""Python port of internal/request_info.go.

Mirrors:
    type RequestInfo struct {...}
    NewRequestInfo(r) -> *RequestInfo
    NewContextWithRequestInfo(ctx, ri) -> ctx
    RequestInfoFromContext(ctx) -> *RequestInfo
    RequestState(ctx, s) -> func()
"""
from __future__ import annotations

import datetime
import threading
import urllib.parse
from dataclasses import dataclass, field
from typing import Any, Callable, Optional


@dataclass
class RequestInfo:
    """Information about an HTTP request."""

    Request: Any = None
    TrimmedURL: str = ""
    TraceID: str = ""
    Start: datetime.datetime = field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc))
    Cancel: Optional[Callable[[Optional[BaseException]], None]] = None

    # Atomic-like state field (string).
    _state_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    _state: Optional[str] = field(default="", repr=False)

    def state_load(self) -> Optional[str]:
        with self._state_lock:
            return self._state

    def state_store(self, s: Optional[str]) -> None:
        with self._state_lock:
            self._state = s


def NewRequestInfo(r: Any) -> RequestInfo:
    """Construct a RequestInfo for ``r`` (a Starlette Request or similar)."""
    trimmed = ""
    trace_id = ""
    if r is not None:
        try:
            url = r.url
            parsed = urllib.parse.urlsplit(str(url))
            trimmed = urllib.parse.urlunsplit(("", "", parsed.path, parsed.query, parsed.fragment))
            trace_id = r.headers.get("X-Cloud-Trace-Context", "")
        except Exception:
            pass
    ri = RequestInfo(
        Request=r,
        TrimmedURL=trimmed,
        TraceID=trace_id,
        Start=datetime.datetime.now(datetime.timezone.utc),
    )
    ri.state_store("")
    return ri


class _RequestInfoKey:
    """Sentinel mirroring Go's requestInfoKey struct."""


_REQUEST_INFO_KEY = _RequestInfoKey()


def NewContextWithRequestInfo(ctx: Any, ri: RequestInfo) -> Any:
    """Return a context-like object carrying ``ri``."""
    if ctx is None:
        ctx = {}
    if isinstance(ctx, dict):
        ctx = dict(ctx)
        ctx[id(_REQUEST_INFO_KEY)] = ri
        return ctx
    if hasattr(ctx, "WithValue"):
        return ctx.WithValue(_REQUEST_INFO_KEY, ri)
    return {id(_REQUEST_INFO_KEY): ri}


def RequestInfoFromContext(ctx: Any) -> RequestInfo:
    if isinstance(ctx, dict):
        ri = ctx.get(id(_REQUEST_INFO_KEY))
        if isinstance(ri, RequestInfo):
            return ri
    if hasattr(ctx, "Value"):
        ri = ctx.Value(_REQUEST_INFO_KEY)
        if isinstance(ri, RequestInfo):
            return ri
    return RequestInfo()


def RequestState(ctx: Any, s: str) -> Callable[[], None]:
    """Set the State field on the current request and return a restorer."""
    ri = RequestInfoFromContext(ctx)
    old = ri.state_load()
    if old is None:
        return lambda: None
    ri.state_store(s)
    return lambda: ri.state_store(old)
