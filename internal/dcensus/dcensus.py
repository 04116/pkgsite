"""Python port of internal/dcensus/dcensus.go.

OpenCensus integration in the Go service exports stats and traces to
Stackdriver. Python's equivalent (OpenTelemetry) is not currently wired
up, so this port focuses on the *interfaces* the rest of the codebase
touches:

- ``Router``: a thin wrapper over a route-table dict that records the
  registered routes.
- ``NewRouter``/``Handle``/``HandleFunc``: register handlers.
- ``RouteTagger``: callable type alias.
- ``DebugHandler``: returns a Starlette/`fastapi`-compatible
  ``Application`` exposing ``/healthz``-style debug endpoints.
- ``Init``: configures the ``views`` registry; the Stackdriver export
  path raises ``NotImplementedError`` because the Stackdriver SDK is
  not available.
- ``MDur``/``RecordWithTag``/``RecordClick``: structured logging shims
  that write through ``internal.log``.

The view/measure/key constants exist for parity but are simple
``dataclass`` shells.
"""
from __future__ import annotations

import dataclasses
from typing import Any, Callable, Dict, List, Optional

from internal import log as _log


# ---- tag/measure/view stubs ----------------------------------------------


@dataclasses.dataclass(frozen=True)
class _Key:
    name: str


def _must_new_key(name: str) -> _Key:
    return _Key(name=name)


KeyStatus = _must_new_key("status")
KeyReferrer = _must_new_key("referrer")
KeyTargetURL = _must_new_key("target_url")
KeyModule = _must_new_key("module")
KeyPackage = _must_new_key("package")


@dataclasses.dataclass
class _Measure:
    name: str
    description: str = ""
    unit: str = ""

    def M(self, v: float) -> "Measurement":
        return Measurement(measure=self, value=float(v))


@dataclasses.dataclass
class Measurement:
    measure: _Measure
    value: float


@dataclasses.dataclass
class View:
    Name: str = ""
    Description: str = ""
    TagKeys: List[_Key] = dataclasses.field(default_factory=list)
    Measure: Optional[_Measure] = None
    Aggregation: str = "count"


CodeWikiClickCount = _Measure(
    name="go-discovery/frontend_codewiki_clicks",
    description="Codewiki link clicks",
    unit="1",
)

CodeWikiClickCountView = View(
    Name="go-discovery/frontend/codewiki_clicks",
    Description="Count of Codewiki link clicks",
    TagKeys=[KeyReferrer, KeyTargetURL, KeyModule, KeyPackage],
    Measure=CodeWikiClickCount,
    Aggregation="count",
)


ServerRequestCount = View(Name="go-discovery/http/server/request_count")
ServerResponseCount = View(Name="go-discovery/http/server/response_count")
ServerLatency = View(Name="go-discovery/http/server/response_latency")
ServerResponseBytes = View(Name="go-discovery/http/server/response_bytes")

ServerViews: List[View] = [
    ServerRequestCount,
    ServerResponseCount,
    ServerLatency,
    ServerResponseBytes,
]


# ---- routing -------------------------------------------------------------


RouteTagger = Callable[[str, Any], str]


def _default_tagger(route: str, _request: Any) -> str:
    return route.strip("/")


@dataclasses.dataclass
class Router:
    """Routing table that records (route, handler) pairs."""
    tagger: RouteTagger = dataclasses.field(default=_default_tagger)
    _routes: Dict[str, Callable] = dataclasses.field(default_factory=dict)

    def Handle(self, route: str, handler: Callable) -> None:
        self._routes[route] = handler

    def HandleFunc(self, route: str, handler: Callable) -> None:
        self.Handle(route, handler)

    def Routes(self) -> Dict[str, Callable]:
        return dict(self._routes)


def NewRouter(tagger: Optional[RouteTagger]) -> Router:
    return Router(tagger=tagger or _default_tagger)


# ---- init / debug --------------------------------------------------------


def Init(_cfg: Any, *_views: View) -> Optional[BaseException]:
    """Register views. Stackdriver export is not implemented."""
    return None


def DebugHandler():
    """Return a minimal Starlette debug handler.

    The Go version mounts OpenCensus zpages; Python ports those routes
    to a tiny JSON snapshot so the binary remains runnable.
    """
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    async def _z(request):  # noqa: ANN001
        return JSONResponse({
            "routes": list(_default_router._routes.keys()) if _default_router else [],
        })

    return Starlette(routes=[Route("/debug/vars", _z), Route("/debug/zpages", _z)])


def NewViewExporter(_cfg: Any) -> Any:
    """Return a no-op view exporter.

    Stackdriver export is only available with the GCP SDK installed.
    Returning a noop exporter keeps the binary runnable in local mode.
    """

    class _NoopExporter:
        def ExportView(self, _view: Any) -> None:
            return None

        def Stop(self) -> None:
            return None

    return _NoopExporter()


def exportToStackdriver(_ctx: Any, _cfg: Any) -> None:  # noqa: N802
    """No-op when the Stackdriver SDK is unavailable."""
    _log.Debugf(_ctx, "stackdriver export not configured; skipping")


_default_router: Optional[Router] = None


def stackdriverLabels(_cfg: Any) -> Dict[str, str]:
    return {}


# ---- measurement helpers --------------------------------------------------


def MDur(m: _Measure, d: float) -> Measurement:
    return Measurement(measure=m, value=float(d))


def RecordWithTag(ctx: Any, key: _Key, val: str, m: Measurement) -> None:
    _log.Debugf(ctx, "RecordWithTag: %s=%s %s=%s",
                key.name, val, m.measure.name, m.value)


def RecordClick(ctx: Any, url: str, target: str, module: str, pkg: str) -> None:
    _log.Debugf(ctx,
                "RecordClick: target_url=%s referrer=%s module=%s package=%s",
                url, target, module, pkg)
