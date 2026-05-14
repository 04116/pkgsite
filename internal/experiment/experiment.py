"""Python port of internal/experiment/experiment.go.

Provides experiment Set + context plumbing.
"""
from __future__ import annotations

from typing import Any, Optional


class _ContextKey:
    """Sentinel mirroring Go's contextKey struct."""


_CONTEXT_KEY = _ContextKey()


class Set:
    """Set of experiments enabled for a request."""

    def __init__(self, names: Optional[list[str]] = None) -> None:
        self._set: dict[str, bool] = {n: True for n in (names or [])}

    def Active(self) -> list[str]:
        if self is None:
            return []
        return list(self._set.keys())

    def IsActive(self, experiment: str) -> bool:
        if self is None:
            return False
        return self._set.get(experiment, False)


def NewSet(*experiment_names: str) -> Set:
    return Set(list(experiment_names))


class _Context(dict):
    """Lightweight context.Context analog: a dict subclass keyed by sentinel."""

    def Value(self, key: Any) -> Any:
        return self.get(id(key))

    def WithValue(self, key: Any, value: Any) -> "_Context":
        new = _Context(self)
        new[id(key)] = value
        return new


def NewContext(ctx: Any, *experiment_names: str) -> Any:
    """Return a context with the given experiments stored."""
    if ctx is None:
        ctx = _Context()
    if isinstance(ctx, _Context):
        return ctx.WithValue(_CONTEXT_KEY, NewSet(*experiment_names))
    # Best-effort for non-_Context (e.g. dict): attach attribute
    new = _Context()
    new[id(_CONTEXT_KEY)] = NewSet(*experiment_names)
    return new


def FromContext(ctx: Any) -> Set:
    if ctx is None:
        return Set()
    if isinstance(ctx, _Context):
        s = ctx.Value(_CONTEXT_KEY)
        return s if isinstance(s, Set) else Set()
    return Set()


def IsActive(ctx: Any, experiment: str) -> bool:
    return FromContext(ctx).IsActive(experiment)
