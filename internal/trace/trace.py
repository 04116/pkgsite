"""Python port of internal/trace/trace.go.

Tracing wrapper. ``SetTraceFunction`` installs a custom span starter;
``StartSpan`` delegates to it (or returns a no-op span).
"""
from __future__ import annotations

from typing import Any, Callable, Optional, Protocol, Tuple


class Span(Protocol):
    def End(self) -> None: ...


_start_span: Optional[Callable[[Any, str], Tuple[Any, Span]]] = None


class _TrivialSpan:
    def End(self) -> None:
        pass


def SetTraceFunction(f: Callable[[Any, str], Tuple[Any, Span]]) -> None:
    global _start_span
    _start_span = f


def StartSpan(ctx: Any, name: str) -> Tuple[Any, Span]:
    if _start_span is not None:
        return _start_span(ctx, name)
    return ctx, _TrivialSpan()
