"""Python port of internal/frontend/experiments.go."""
from __future__ import annotations

import logging
from typing import Any, List

from internal import experiment as _experiment


_log = logging.getLogger("pkgsite.frontend.experiments")


def setExperimentsFromQueryParam(ctx: Any, request: Any) -> Any:
    """Read ``?exp=`` params from ``request`` and apply them to ``ctx``.

    The Python port operates on the same ``experiment`` package used by
    the rest of the codebase. ``request`` is expected to have a
    ``query_params`` mapping (Starlette/FastAPI's :class:`Request`).
    """
    try:
        params = request.query_params
        exps = params.getlist("exp") if hasattr(params, "getlist") else (
            params.get("exp", "").split(",") if params.get("exp") else []
        )
    except BaseException as e:  # pragma: no cover — defensive
        _log.error("ParseForm: %s", e)
        return ctx
    return newContextFromExps(ctx, [e for e in exps if e])


def newContextFromExps(ctx: Any, expMods: List[str]) -> Any:
    """Apply add/remove experiment modifications to ``ctx``."""
    exps: List[str] = []
    remove: dict = {}
    set_ = _experiment.FromContext(ctx)
    for exp in expMods:
        if exp.startswith("!"):
            name = exp[1:]
            if set_.IsActive(name):
                remove[name] = True
        else:
            if not set_.IsActive(exp):
                exps.append(exp)
    if not exps and not remove:
        return ctx
    for a in set_.Active():
        if not remove.get(a):
            exps.append(a)
    return _experiment.NewContext(ctx, *exps)


__all__ = ["setExperimentsFromQueryParam", "newContextFromExps"]
