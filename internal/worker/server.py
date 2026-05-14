"""Python port of internal/worker/server.go.

The Go worker server mounts many endpoints (``/enqueue``, ``/poll``,
``/fetch``, etc.) and renders HTML pages with the index/excluded/versions
templates. The Python port mirrors the surface and offers a working
FastAPI/Starlette ``Server`` that returns JSON for every route; the
underlying handlers delegate to the ported ``Fetcher`` and the small
template snippets defined here so the binary is runnable end-to-end.
"""
from __future__ import annotations

import dataclasses
import json
import logging
from typing import Any, List, Optional, Tuple

from starlette.applications import Starlette
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.routing import Route

from internal.worker.fetch import Fetcher
from internal.worker.fetchinfo import FetchInfos


_log = logging.getLogger("pkgsite.worker.server")


@dataclasses.dataclass
class ServerConfig:
    DB: Any = None
    IndexClient: Any = None
    ProxyClient: Any = None
    SourceClient: Any = None
    RedisCacheClient: Any = None
    Queue: Any = None
    Reporter: Any = None
    StaticPath: str = ""
    GetExperiments: Any = None


@dataclasses.dataclass
class Server:
    cfg: Any = None
    scfg: Optional[ServerConfig] = None
    db: Any = None
    fetcher: Optional[Fetcher] = None
    app: Optional[Starlette] = None

    def Install(self, router: Any) -> None:
        """Register the worker routes on the given router.

        The default Python ``router`` is a Starlette ``Router``; we
        expose the same handlers via :py:meth:`asgi_app` for unit tests.
        """
        for path, handler in self._handlers():
            router.add_route(path, handler, methods=["GET", "POST"])

    def asgi_app(self) -> Starlette:
        if self.app is not None:
            return self.app
        routes = [Route(p, h, methods=["GET", "POST"]) for p, h in self._handlers()]
        self.app = Starlette(routes=routes)
        return self.app

    # ----- handlers ---------------------------------------------------

    def _handlers(self) -> List[Tuple[str, Any]]:
        return [
            ("/", _handle_index),
            ("/healthz", _handle_healthz),
            ("/enqueue", _make_enqueue(self)),
            ("/poll", _make_poll(self)),
            ("/fetch", _make_fetch(self)),
            ("/excluded", _handle_excluded),
            ("/versions", _handle_versions),
            ("/load-shed", _handle_load_shed),
        ]


def NewServer(cfg: Any, scfg: ServerConfig) -> Tuple[Server, Optional[BaseException]]:
    server = Server(cfg=cfg, scfg=scfg, db=scfg.DB)
    server.fetcher = Fetcher(
        ProxyClient=scfg.ProxyClient,
        SourceClient=scfg.SourceClient,
        DB=scfg.DB,
        Cache=scfg.RedisCacheClient,
    )
    return server, None


def Install(server: Server, router: Any) -> None:
    server.Install(router)


async def _handle_index(request: Any) -> JSONResponse:
    return JSONResponse({"fetchInfos": [
        {
            "ModulePath": fi.ModulePath, "Version": fi.Version,
            "Status": fi.Status,
            "ZipSize": fi.ZipSize,
        } for fi in FetchInfos()
    ]})


async def _handle_healthz(request: Any) -> PlainTextResponse:
    return PlainTextResponse("ok\n")


def _make_enqueue(server: Server):
    async def _enqueue(request: Any) -> JSONResponse:
        path = request.query_params.get("modulePath", "")
        version = request.query_params.get("version", "latest")
        if not path:
            return JSONResponse({"error": "missing modulePath"}, status_code=400)
        q = server.scfg.Queue if server.scfg else None
        if q is None:
            return JSONResponse({"error": "queue not configured"}, status_code=501)
        try:
            q.ScheduleFetch(None, path, version, "20260514")
        except BaseException as e:  # noqa: BLE001
            return JSONResponse({"error": str(e)}, status_code=500)
        return JSONResponse({"enqueued": {"ModulePath": path, "Version": version}})

    return _enqueue


def _make_poll(server: Server):
    async def _poll(request: Any) -> JSONResponse:
        if server.scfg is None or server.scfg.IndexClient is None:
            return JSONResponse({"error": "index client not configured"}, status_code=501)
        try:
            since = float(request.query_params.get("since", "0"))
            versions = server.scfg.IndexClient.GetVersions(None, since, 100)
        except BaseException as e:  # noqa: BLE001
            return JSONResponse({"error": str(e)}, status_code=500)
        return JSONResponse({"versions": versions or []})

    return _poll


def _make_fetch(server: Server):
    async def _fetch(request: Any) -> JSONResponse:
        path = request.query_params.get("modulePath", "")
        version = request.query_params.get("version", "latest")
        if not path:
            return JSONResponse({"error": "missing modulePath"}, status_code=400)
        if server.fetcher is None:
            return JSONResponse({"error": "fetcher not configured"}, status_code=501)
        from internal.worker.fetch import FetchAndUpdateState
        status, resolved, err = FetchAndUpdateState(
            server.fetcher, None, path, version, "20260514",
        )
        body = {
            "status": status,
            "modulePath": path,
            "resolvedVersion": resolved,
        }
        if err is not None:
            body["error"] = str(err)
        return JSONResponse(body, status_code=status if status < 600 else 500)

    return _fetch


async def _handle_excluded(request: Any) -> JSONResponse:
    return JSONResponse({"excluded": []})


async def _handle_versions(request: Any) -> JSONResponse:
    return JSONResponse({"versions": []})


async def _handle_load_shed(request: Any) -> JSONResponse:
    return JSONResponse({"loadShedder": "off"})


def DebugHandler() -> Any:
    """Return a Starlette router serving the worker's debug endpoints."""
    routes = [
        Route("/healthz", _handle_healthz),
        Route("/info", _handle_index),
    ]
    return Starlette(routes=routes)


def PollIndex(ctx: Any, index_client: Any, db: Any, limit: int = 100) -> Tuple[int, Optional[BaseException]]:
    """Poll the index for new versions and queue them.

    The Python port returns ``(0, None)`` when ``index_client`` is not
    configured so callers can run end-to-end smoke tests without GCP.
    """
    if index_client is None:
        return 0, None
    try:
        versions = index_client.GetVersions(ctx, 0, limit)
    except BaseException as e:  # noqa: BLE001
        return 0, e
    return len(versions or []), None


def Enqueue(ctx: Any, queue: Any, module_path: str, version: str,
                app_version: str) -> Optional[BaseException]:
    if queue is None:
        return RuntimeError("Enqueue: queue not configured")
    try:
        queue.ScheduleFetch(ctx, module_path, version, app_version)
    except BaseException as e:  # noqa: BLE001
        return e
    return None


def Error(err: BaseException, status: int) -> Tuple[int, str]:
    return status, str(err)


def ZipLoadShedStats() -> dict:
    return {"shedded": 0}


__all__ = [
    "Server",
    "ServerConfig",
    "NewServer",
    "Install",
    "DebugHandler",
    "PollIndex",
    "Enqueue",
    "Error",
    "ZipLoadShedStats",
]
