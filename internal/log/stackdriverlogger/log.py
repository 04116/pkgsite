"""Python port of internal/log/stackdriverlogger/log.go.

Stackdriver client is not portable directly. This module exposes a
``logger`` adapter that satisfies the ``internal.log.Logger`` shape
but emits records through Python's :mod:`logging` module, mirroring
the Go fallback when running outside GCP.

The Go ``init`` block redirects stdlog to stdout when running on
GKE; the Python port does the same when ``GO_DISCOVERY_ON_GKE`` is
set, simply by configuring the root logger to use a stdout stream
handler if none is configured.
"""
from __future__ import annotations

import logging
import os
import sys
import threading
from typing import Any, Dict, Optional, Tuple


from internal import log as _log


# Sentinel context key (mirrors the Go ``labelsKey{}`` empty struct).
_LABELS_KEY = "stackdriverlogger.labels"


_mu = threading.Lock()
_already_called = False


if os.getenv("GO_DISCOVERY_ON_GKE", "") != "":  # pragma: no cover - depends on env
    root = logging.getLogger()
    if not root.handlers:
        h = logging.StreamHandler(sys.stdout)
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        root.addHandler(h)


def NewContextWithLabel(ctx: Any, key: str, value: str) -> Any:
    """Attach a label to ``ctx``.

    ``ctx`` may be ``None`` (creates a fresh dict), a plain ``dict``,
    or any object with attribute access. Returns the resulting
    context-like object.
    """
    labels: Dict[str, str] = {}
    if isinstance(ctx, dict):
        existing = ctx.get(_LABELS_KEY)
        if isinstance(existing, dict):
            labels.update(existing)
        labels[key] = value
        new_ctx = dict(ctx)
        new_ctx[_LABELS_KEY] = labels
        return new_ctx
    if ctx is None:
        return {_LABELS_KEY: {key: value}}
    # object with attributes
    existing = getattr(ctx, _LABELS_KEY, None)
    if isinstance(existing, dict):
        labels.update(existing)
    labels[key] = value
    try:
        setattr(ctx, _LABELS_KEY, labels)
        return ctx
    except AttributeError:
        return {_LABELS_KEY: labels}


def experimentString(ctx: Any) -> str:
    try:
        from internal.experiment import FromContext

        exps = FromContext(ctx)
        active = exps.Active() if hasattr(exps, "Active") else []
        return ", ".join(active)
    except Exception:
        return ""


_GO_TO_PY_SEVERITY = {
    "Default": logging.INFO,
    "Debug": logging.DEBUG,
    "Info": logging.INFO,
    "Warning": logging.WARNING,
    "Error": logging.ERROR,
    "Critical": logging.CRITICAL,
}


def stackdriverSeverity(s: Any) -> int:
    """Map an ``internal.log`` severity name (or value) to stdlib level."""
    if isinstance(s, int):
        return s
    name = getattr(s, "name", str(s)).replace("Severity", "")
    return _GO_TO_PY_SEVERITY.get(name, logging.INFO)


class _Logger:
    """Adapter satisfying the ``internal.log.Logger`` shape."""

    def __init__(self, name: str = "stackdriver") -> None:
        self._log = logging.getLogger(f"pkgsite.{name}")

    def Log(self, ctx: Any, severity: Any, payload: Any) -> None:
        if isinstance(payload, BaseException):
            payload = str(payload)
        labels: Dict[str, str] = {}
        if isinstance(ctx, dict):
            existing = ctx.get(_LABELS_KEY)
            if isinstance(existing, dict):
                labels.update(existing)
        es = experimentString(ctx)
        if es:
            labels = dict(labels)
            labels["experiments"] = es
        level = stackdriverSeverity(severity)
        extra = {"labels": labels} if labels else {}
        try:
            self._log.log(level, "%s", payload, extra=extra)
        except Exception:
            self._log.log(level, "%s", payload)

    def Flush(self) -> None:
        for h in self._log.handlers:
            try:
                h.flush()
            except Exception:
                pass


def Log(ctx: Any, severity: Any, payload: Any) -> None:
    """Module-level helper mirroring the Go method dispatch."""
    _Logger().Log(ctx, severity, payload)


def Flush() -> None:
    """No-op flush mirroring the Go method."""
    logging.shutdown()


def New(ctx: Any, logName: str, projectID: str, opts: Any) -> Tuple[Any, Any, Optional[BaseException]]:
    """Create a Logger pair (child, parent).

    Stackdriver is not available; we return a pair of stdlib-backed
    loggers and record the ``already-called`` semantics of the Go API.
    """
    global _already_called
    with _mu:
        if _already_called:
            return None, None, RuntimeError("already called once")
        _already_called = True
    child = _Logger(name=f"{logName}-child")
    parent = _Logger(name=logName)
    return child, parent, None


__all__ = [
    "NewContextWithLabel",
    "experimentString",
    "stackdriverSeverity",
    "Log",
    "Flush",
    "New",
]
