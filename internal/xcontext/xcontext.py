"""Python port of internal/xcontext/xcontext.go.

Offers extra functionality beyond the standard ``context`` package. The
Python port wraps ``contextvars.Context`` style values; the Go-style
``Detach`` returns a wrapper that preserves values but ignores
cancellation/deadline of the parent.
"""
from __future__ import annotations

from typing import Any, Optional


class _DetachedContext:
    """Mirrors the Go detachedContext struct."""

    def __init__(self, parent: Any) -> None:
        self._parent = parent

    def Deadline(self) -> tuple[Optional[float], bool]:
        return None, False

    def Done(self) -> Any:
        return None

    def Err(self) -> Optional[BaseException]:
        return None

    def Value(self, key: Any) -> Any:
        if self._parent is None:
            return None
        # Mirror context.Context.Value(key); honour the Go API name.
        if hasattr(self._parent, "Value"):
            return self._parent.Value(key)
        if isinstance(self._parent, dict):
            return self._parent.get(key)
        return None


def Detach(ctx: Any) -> _DetachedContext:
    """Return a context that keeps values but detaches cancellation/error.

    Mirrors xcontext.Detach.
    """
    return _DetachedContext(ctx)
