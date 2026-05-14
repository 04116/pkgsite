"""Python port of internal/middleware/experiment.go.

Provides Experimenter and NewExperimenter for periodic experiment-getter polling.
The Python port does a single initial fetch and exposes the results; periodic
polling via background tasks can be added without changing this seam.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Awaitable, Callable, List, Optional, Tuple

from starlette.requests import Request
from starlette.responses import Response

from internal import derrors as _derrors
from internal import log as _log
from internal.middleware import middleware as _mw


ExperimentGetter = Callable[[Any], Tuple[List[Any], Optional[BaseException]]]


class Experimenter:
    """Mirrors middleware.Experimenter - holds the current set of experiments."""

    def __init__(self, getter: ExperimentGetter, reporter: Any) -> None:
        self._getter = getter
        self._reporter = reporter
        self._mu = threading.Lock()
        self._experiments: List[Any] = []

    def Experiments(self) -> List[Any]:
        with self._mu:
            return list(self._experiments)

    def update(self, ctx: Any) -> Optional[BaseException]:
        es, err = self._getter(ctx)
        if err is not None:
            return err
        with self._mu:
            self._experiments = es
        return None


def NewExperimenter(
    ctx: Any,
    poll_interval_seconds: float,
    getter: ExperimentGetter,
    reporter: Any,
) -> Tuple[Optional[Experimenter], Optional[BaseException]]:
    """Create and prime an Experimenter.

    Polling is not yet implemented; the initial set is fetched synchronously.
    """
    e = Experimenter(getter, reporter)
    err = e.update(ctx)
    if err is not None:
        return None, _derrors.DError(f"NewExperimenter: {err}", wraps=err)
    return e, None


def Experiment(experimenter: Optional[Experimenter]) -> _mw.Middleware:
    """Mirrors middleware.Experiment - install active experiments into request scope."""

    def wrap(h: _mw.Handler) -> _mw.Handler:
        async def inner(request: Request) -> Response:
            request.state.experiments = experimenter.Experiments() if experimenter else []
            return await h(request)

        return inner

    return wrap
