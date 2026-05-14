"""Python port of cmd/frontend/main.go.

The frontend runs a service to serve user-facing traffic. This entry
point mirrors the command-line surface of the Go ``main`` package and
wires up the same dependency graph using the Python ports of the
``internal/`` packages.

Run with::

    python -m cmd.frontend.main --host localhost:8080
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
from typing import Any, Awaitable, Callable, List, Optional

from fastapi import FastAPI, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from cmd.internal.cmdconfig import cmdconfig as _cmdconfig
from internal.config import config as _config
from internal.config.serverconfig import config as _serverconfig
from internal.log import log as _log
from internal.middleware import middleware as _middleware
from internal.frontend import server as _frontend


# Mirrors the Go package-level vars defined with serverconfig.GetEnv / flag.*.
queueName = _serverconfig.GetEnv("GO_DISCOVERY_FRONTEND_TASK_QUEUE", "")


def _build_arg_parser() -> argparse.ArgumentParser:
    """Mirror cmd/frontend/main.go's flag.* definitions."""
    p = argparse.ArgumentParser(
        prog="cmd-frontend",
        description="The frontend runs a service to serve user-facing traffic.",
    )
    p.add_argument("--workers", type=int, default=10,
                   help="number of concurrent requests to the fetch service, when running locally")
    p.add_argument("--static", default="static",
                   help="path to folder containing static files served")
    p.add_argument("--third_party", default="third_party",
                   help="path to folder containing third-party libraries")
    p.add_argument("--dev", action="store_true",
                   help="enable developer mode (reload templates on each page load, serve non-minified JS/CSS)")
    p.add_argument("--local", action="store_true",
                   help="enable local mode (hide irrelevant content and links to go.dev)")
    p.add_argument("--nocsp", action="store_true", help="disable Content Security Policy")
    p.add_argument("--proxy_url", default="https://proxy.golang.org",
                   help="module proxy URL for direct proxy mode and frontend fetches")
    p.add_argument("--direct_proxy", action="store_true",
                   help="if set, use the module proxy as a direct backend, bypassing the database")
    p.add_argument("--bypass_license_check", action="store_true",
                   help="display all information, even for non-redistributable paths")
    p.add_argument("--host", default="localhost:8080",
                   help="Host address for the server")
    p.add_argument("--queue", default="inmemory",
                   help='queue implementation when not on GCP: "inmemory" or "postgres"')
    # Production-only flags (mirrors Go's serverconfig env vars).
    p.add_argument("--production", action="store_true",
                   help="enable production mode (uvicorn workers, structured access logs, no reload)")
    p.add_argument("--uvicorn_workers", type=int, default=0,
                   help="number of uvicorn worker processes (0 = single-process, default)")
    p.add_argument("--access_log", action="store_true",
                   help="enable uvicorn access logging (always on in --production)")
    return p


def build_app(args: argparse.Namespace) -> FastAPI:
    """Construct a FastAPI app wired up the same way main.go wires its router.

    Returns the app; the caller decides how to serve it (uvicorn, ASGI test
    client, etc.).
    """
    ctx: Any = None  # Python port does not yet propagate a real context.

    cfg, err = _serverconfig.Init(ctx)
    if err is not None or cfg is None:
        _log.Fatal(ctx, err or RuntimeError("serverconfig.Init returned no config"))
        raise SystemExit(1)
    cfg.Dump(sys.stderr)

    if args.bypass_license_check:
        _log.Info(ctx, "BYPASSING LICENSE CHECKING: DISPLAYING NON-REDISTRIBUTABLE INFORMATION")

    _log.Infof(ctx, "cmd/frontend: initializing cmdconfig.ExperimentGetter")
    expg = _cmdconfig.ExperimentGetter(ctx, cfg)
    _log.Infof(ctx, "cmd/frontend: initialized cmdconfig.ExperimentGetter")

    # Open the postgres data source. When ``GO_DISCOVERY_DATABASE_HOST``
    # is set (e.g. ``docker compose up`` with the bundled ``db`` service)
    # this opens a real psycopg connection and routes search / unit / etc.
    # through the existing ``postgres.DB``. When unset we fall back to
    # the proxy.golang.org-backed path so the server still boots.
    pg_ds: Any = None
    if not args.direct_proxy:
        try:
            pg_ds = _cmdconfig.OpenDB(ctx, cfg, args.bypass_license_check)
        except BaseException as e:  # noqa: BLE001
            _log.Errorf(ctx, "OpenDB failed; continuing without DB: %v", e)
            pg_ds = None
        if pg_ds is not None:
            _log.Infof(ctx, "cmd/frontend: connected to postgres at %s:%s/%s",
                       cfg.DBHost, cfg.DBPort, cfg.DBName)
        else:
            _log.Infof(ctx, "cmd/frontend: no postgres DB; routes will use proxy.golang.org fallback")

    dsg: Callable[[Any], Any] = lambda _ctx: pg_ds
    fetch_queue: Any = None

    reporter = _cmdconfig.Reporter(ctx, cfg)

    fetch_server = None  # internal.frontend.fetchserver.FetchServer when ported.
    server, err = _frontend.NewServer(_frontend.ServerConfig(
        Config=cfg,
        FetchServer=fetch_server,
        DataSourceGetter=dsg,
        Queue=fetch_queue,
        TemplateFS=args.static,
        StaticFS=args.static,
        ThirdPartyFS=args.third_party,
        DevMode=args.dev,
        LocalMode=args.local,
        Reporter=reporter,
        VulndbClient=None,
        HTTPClient=None,
        RecordCodeWikiMetrics=None,
    ))
    if err is not None or server is None:
        _log.Fatalf(ctx, "frontend.NewServer: %v", err)
        raise SystemExit(1)

    app = FastAPI(title="pkgsite (python port)", redirect_slashes=False)

    # Static asset serving mirrors the Go server's StaticFS / ThirdPartyFS
    # handlers (internal/frontend/server.go -> r.PathPrefix("/static/")).
    # Mount these BEFORE installing API routes so they're matched first.
    from starlette.staticfiles import StaticFiles
    static_dir = os.path.abspath(args.static)
    if os.path.isdir(static_dir):
        app.mount("/static", StaticFiles(directory=static_dir), name="static")
    third_party_dir = os.path.abspath(args.third_party)
    if os.path.isdir(third_party_dir):
        app.mount("/third_party", StaticFiles(directory=third_party_dir),
                  name="third_party")

    # Import the homepage handler so it patches ``_Server.serve_homepage``
    # to render the real Go templates from static/frontend/homepage/.
    from internal.frontend import homepage as _homepage  # noqa: F401

    # ``Install`` registers routes on the FastAPI app via add_api_route, which
    # is the Python equivalent of Go's router.Handle.
    def _handle(path: str, handler: Callable[[Request], Awaitable[Response]]) -> None:
        app.add_api_route(path, handler, methods=["GET", "HEAD", "POST"])

    # Expose the DataSource on app.state so the v1beta JSON API handlers can
    # find it via ``request.app.state.ds`` (mirrors Go's
    # ``ServeXxx(w, r, ds)`` signature).
    app.state.ds = pg_ds

    # Register the v1beta JSON API routes. Each handler reads the DataSource
    # from app.state and queries the real ``discovery-db`` schema.
    from internal.api import (
        ServeModule, ServeModuleVersions, ServeModulePackages,
        ServePackage, ServePackageImportedBy, ServePackageSymbols,
        ServeSearch, ServeVulnerabilities,
    )

    # Register v1beta routes via Starlette's lower-level ``Route`` so we
    # bypass FastAPI's parameter inspection (the handlers take a raw
    # ``Request`` and need no body/query-parameter injection).
    from starlette.routing import Route

    def _api(prefix: str, handler: Any) -> None:
        app.router.routes.append(
            Route(prefix + "{path:path}", endpoint=handler, methods=["GET", "HEAD"])
        )

    _api("/v1beta/module/", ServeModule)
    _api("/v1beta/versions/", ServeModuleVersions)
    _api("/v1beta/packages/", ServeModulePackages)
    _api("/v1beta/package/", ServePackage)
    _api("/v1beta/symbols/", ServePackageSymbols)
    _api("/v1beta/imported-by/", ServePackageImportedBy)
    _api("/v1beta/vulns/", ServeVulnerabilities)
    app.router.routes.append(
        Route("/v1beta/search", endpoint=ServeSearch, methods=["GET", "HEAD"])
    )

    server.Install(_handle, cacher=None, auth_values=cfg.AuthValues)

    # Middleware chain mirrors main.go's middleware.Chain(...) call.
    # Translated middlewares are installed; remaining ones (RequestInfo,
    # ErrorReporting, Quota) live in internal/middleware/*.py as scaffolds
    # and are wired in as they are filled out.
    from internal.middleware import accept_requests as _accept
    from internal.middleware import godocredirect as _godocredirect
    from internal.middleware import secureheaders as _secureheaders
    from internal.middleware import panic as _panic
    from internal.middleware.timeout import timeout as _timeout
    from starlette.responses import PlainTextResponse as _Plain

    async def _panic_handler(req, exc):
        return _Plain(b"<!doctype html><html><body><h1>Server error</h1></body></html>",
                       status_code=500, media_type="text/html")

    chain = _middleware.Chain(
        _accept.AcceptRequests("GET", "POST", "HEAD"),
        _godocredirect.GodocOrgRedirect(),
        _secureheaders.SecureHeaders(not args.nocsp),
        _panic.Panic(_panic_handler),
        _timeout.Timeout(54.0),
    )

    class _ChainAsStarletteMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request: Request, call_next):
            async def handler(req: Request) -> Response:
                return await call_next(req)
            wrapped = chain(handler)
            return await wrapped(request)

    app.add_middleware(_ChainAsStarletteMiddleware)

    addr = cfg.HostAddr(args.host)
    _log.Infof(ctx, "Listening on addr %s", addr)
    return app


def _split_host_addr(addr: str) -> tuple[str, int]:
    """Parse Go-style ``host:port`` or ``:port`` into a (host, port) pair."""
    if addr.startswith(":"):
        return "127.0.0.1", int(addr[1:])
    host, _, port = addr.rpartition(":")
    if not host:
        host = "127.0.0.1"
    return host, int(port)


def main() -> None:
    parser = _build_arg_parser()
    args = parser.parse_args()

    import signal
    import uvicorn  # imported here so build_app can be unit-tested without a server

    addr = args.host
    if args.host == "localhost:8080":
        # Honour cfg.HostAddr override resolved inside build_app via PORT envvar.
        addr = os.environ.get("PORT") and f":{os.environ['PORT']}" or args.host
    host, port = _split_host_addr(addr)

    if args.production or args.uvicorn_workers > 0:
        # Multi-worker / production-grade boot path. We delegate to
        # ``uvicorn.run`` (which uses ``uvicorn.supervisors.Multiprocess``
        # to spawn one process per worker) rather than constructing a
        # ``uvicorn.Server`` directly, because the supervisor only
        # activates when called through the module-level ``run`` API.
        workers = args.uvicorn_workers or max(2, (os.cpu_count() or 2))
        os.environ["PKGSITE_PY_PRODUCTION_ARGS"] = " ".join(sys.argv[1:])
        uvicorn.run(
            "cmd.frontend.main:_uvicorn_factory",
            host=host, port=port,
            workers=workers,
            log_level="info",
            access_log=True,
            factory=True,
            timeout_graceful_shutdown=30,
            proxy_headers=True,
            forwarded_allow_ips="*",
            server_header=False,
            date_header=True,
        )
        return

    # Single-process development boot path.
    app = build_app(args)
    config = uvicorn.Config(
        app, host=host, port=port,
        log_level="info",
        access_log=bool(args.access_log),
        timeout_graceful_shutdown=10,
        proxy_headers=True,
    )
    server = uvicorn.Server(config)

    def _handle_sigterm(signum: int, frame: Any) -> None:  # pragma: no cover
        server.should_exit = True

    signal.signal(signal.SIGTERM, _handle_sigterm)
    signal.signal(signal.SIGINT, _handle_sigterm)
    server.run()


def _uvicorn_factory():
    """Factory used by uvicorn workers to build a fresh app per process."""
    parser = _build_arg_parser()
    saved = os.environ.get("PKGSITE_PY_PRODUCTION_ARGS", "")
    argv = saved.split() if saved else sys.argv[1:]
    args, _unknown = parser.parse_known_args(argv)
    return build_app(args)


if __name__ == "__main__":
    main()
