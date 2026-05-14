"""Python port of internal/frontend/server.go.

Mirrors the Server / ServerConfig types. Minimal runnable subset: the
Server can be constructed and Install()ed onto a FastAPI router so that
``cmd/frontend/main.py`` produces a real, bootable HTTP server.

Most route handlers are stubs at this stage of the port; the file
structure is faithful and additional handlers can be filled in over
time without changing this seam.
"""
from __future__ import annotations

import asyncio
import dataclasses
import threading
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable, List, Optional, Protocol

from fastapi import APIRouter, FastAPI, Request, Response
from starlette.responses import HTMLResponse, JSONResponse, PlainTextResponse

from internal import derrors as _derrors
from internal import log as _log
from internal.config import config as _config


RecordClickFunc = Callable[[Any, str, str, str, str], None]


_STDLIB_TOP_LEVEL = {
    "archive", "bufio", "builtin", "bytes", "compress", "container",
    "context", "crypto", "database", "debug", "embed", "encoding",
    "errors", "expvar", "flag", "fmt", "go", "hash", "html", "image",
    "index", "io", "iter", "log", "maps", "math", "mime", "net", "os",
    "path", "plugin", "reflect", "regexp", "runtime", "slices", "sort",
    "strconv", "strings", "structs", "sync", "syscall", "testing", "text",
    "time", "unicode", "unique", "unsafe",
}


def _is_stdlib_path(p: str) -> bool:
    if not p:
        return False
    first = p.split("/", 1)[0]
    return first in _STDLIB_TOP_LEVEL


class FetchServerInterface(Protocol):
    async def ServeFetch(self, w: Any, r: Request, ds: Any) -> Optional[BaseException]: ...
    async def ServePathNotFoundPage(self, w: Any, r: Request, ds: Any,
                                    full_path: str, module_path: str,
                                    requested_version: str) -> Optional[BaseException]: ...


@dataclass
class LocalModule:
    ModulePath: str = ""
    Path: str = ""


@dataclass
class ServerConfig:
    Config: Optional[_config.Config] = None
    FetchServer: Optional[FetchServerInterface] = None
    DataSourceGetter: Optional[Callable[[Any], Any]] = None
    Queue: Any = None
    TemplateFS: Any = None
    StaticFS: Any = None
    ThirdPartyFS: Any = None
    DevMode: bool = False
    LocalMode: bool = False
    GoDocMode: bool = False
    LocalModules: List[LocalModule] = field(default_factory=list)
    Reporter: Any = None
    VulndbClient: Any = None
    HTTPClient: Any = None
    RecordCodeWikiMetrics: Optional[RecordClickFunc] = None


class Server:
    """Mirrors internal/frontend/server.go::Server.

    The Go server holds a great deal of state (templates, FS handles,
    fetch server, vuln client, etc.). The Python version retains the
    same fields so that subsequent file-by-file ports of handlers can
    drop straight in.
    """

    def __init__(
        self,
        fetch_server: Optional[FetchServerInterface],
        get_data_source: Optional[Callable[[Any], Any]],
        queue: Any,
        template_fs: Any,
        static_fs: Any,
        third_party_fs: Any,
        dev_mode: bool,
        go_doc_mode: bool,
        local_mode: bool,
        local_modules: List[LocalModule],
        app_version_label: str,
        google_tag_manager_id: str,
        serve_stats: bool,
        reporter: Any,
        vuln_client: Any,
        version_id: str,
        instance_id: str,
        http_client: Any,
        record_code_wiki_metrics: Optional[RecordClickFunc],
    ) -> None:
        self.fetchServer = fetch_server
        self.getDataSource = get_data_source
        self.queue = queue
        self.templateFS = template_fs
        self.staticFS = static_fs
        self.thirdPartyFS = third_party_fs
        self.devMode = dev_mode
        self.goDocMode = go_doc_mode
        self.localMode = local_mode
        self.localModules = local_modules
        self.errorPage: bytes = b"<!doctype html><html><body><h1>Error</h1></body></html>"
        self.appVersionLabel = app_version_label
        self.googleTagManagerID = google_tag_manager_id
        self.serveStats = serve_stats
        self.reporter = reporter
        self.vulnClient = vuln_client
        self.versionID = version_id
        self.instanceID = instance_id
        self.HTTPClient = http_client
        self.recordCodeWikiMetrics = record_code_wiki_metrics

        self._mu = threading.Lock()
        self.templates: dict[str, Any] = {}

    # --- Route handlers (minimal subset; see internal/frontend/*.go for full set) ---

    async def _render_page(self, page: str, **extra: Any) -> Response:
        """Render the named static page using the real Go templates."""
        from internal.frontend.templates import get_templates
        ctx = {
            "AppVersionLabel": getattr(self, "app_version_label", "")
                or getattr(self, "appVersionLabel", "20260514t000000"),
            "GoogleTagManagerID": getattr(self, "google_tag_manager_id", ""),
            "LocalMode": bool(getattr(self, "local_mode", False)),
            "DevMode": bool(getattr(self, "dev_mode", False)),
            "AllowWideContent": False,
            "UseResponsiveLayout": True,
            "SearchPrompt": "Search packages or symbols",
            "Query": "",
            "SearchMode": "",
            "HTMLTitle": "",
            "PageType": "",
        }
        ctx.update(extra)
        body = get_templates().render("frontend", ctx, page=page)
        return HTMLResponse(body)

    async def serve_homepage(self, request: Request) -> Response:
        # Overridden by internal/frontend/homepage.py when imported.
        return HTMLResponse(
            "<!doctype html>"
            "<html><head><title>pkg.go.dev (python port)</title></head>"
            "<body><h1>Welcome to pkg.go.dev</h1>"
            "<p>This is the Python port of pkgsite, mirroring the Go file structure.</p>"
            "</body></html>"
        )

    async def serve_about(self, request: Request) -> Response:
        return await self._render_page("about", HTMLTitle="About")

    async def serve_license_policy(self, request: Request) -> Response:
        from internal.licenses import AcceptedLicenses
        return await self._render_page(
            "license-policy",
            HTMLTitle="License policy",
            Licenses=[
                {"Name": lic.Name, "URL": lic.URL} for lic in AcceptedLicenses()
            ],
        )

    async def serve_license_policy_legacy(self, request: Request) -> Response:
        # Render the accepted licenses table.
        from internal.licenses import AcceptedLicenses
        rows = "".join(
            f"<tr><td>{lic.Name}</td>"
            f"<td><a href='{lic.URL}'>{lic.URL}</a></td></tr>"
            for lic in AcceptedLicenses()
        )
        return HTMLResponse(
            "<!doctype html><html><head><title>License policy – pkg.go.dev</title></head>"
            "<body><h1>License policy</h1>"
            "<p>pkg.go.dev distributes only modules whose top-level "
            "license is on this list:</p>"
            "<table border='1' cellpadding='4'>"
            "<thead><tr><th>SPDX identifier</th><th>Reference</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>"
            "<p><a href='/'>Back to homepage</a></p></body></html>"
        )

    async def serve_search_help(self, request: Request) -> Response:
        return await self._render_page("search-help", HTMLTitle="Search help")

    async def serve_search(self, request: Request) -> Response:
        from internal.frontend.paginate import (
            newPagination, newPaginationParams,
        )
        from internal.frontend.search import searchProxy, dbSearch

        q = request.query_params.get("q", "") if hasattr(request, "query_params") else ""
        mode = request.query_params.get("m", "") if hasattr(request, "query_params") else ""
        params = newPaginationParams(request, 25)
        results: list = []
        total = 0
        if q:
            ds = self._get_data_source(request)
            if ds is not None:
                # Hit the same ``search_documents`` table the Go server uses.
                results, total = dbSearch(ds, q, mode, params.limit, params.offset())
            if not results:
                # Fallback: live module-index lookup.
                results = searchProxy(q, params.limit, params.offset())
                total = max(total, len(results))
        pagination = newPagination(params, len(results), total)
        return await self._render_page(
            "search",
            HTMLTitle=f"{q} - Search results",
            Query=q,
            SearchMode=mode,
            SearchModePackage="package",
            SearchModeSymbol="symbol",
            SearchModeVuln="vuln",
            PackageTabQuery=q,
            Results=results,
            Pagination=pagination,
            VulnEntriesCount=0,
        )

    def _get_data_source(self, request: Any) -> Any:
        """Resolve the configured DataSource for *request*."""
        getter = getattr(self, "getDataSource", None) or getattr(self, "get_data_source", None)
        if getter is None:
            return None
        try:
            return getter(request)
        except BaseException:  # noqa: BLE001
            return None

    async def serve_healthz(self, request: Request) -> Response:
        return PlainTextResponse("ok")

    async def serve_version(self, request: Request) -> Response:
        return JSONResponse({"version": self.appVersionLabel, "instance": self.instanceID})

    async def serve_badge(self, request: Request) -> Response:
        from internal.frontend.badge import badgeHandler
        return await badgeHandler(self, request)

    async def serve_unit(self, request: Request) -> Response:
        from internal.frontend.unit import serveUnit
        return await serveUnit(self, request)

    async def serve_not_implemented(self, request: Request) -> Response:
        path = request.url.path.lstrip("/").split("@", 1)[0]
        # Route Go-import-path-shaped requests to the unit page handler,
        # which knows how to fetch live data from proxy.golang.org.
        first = path.split("/", 1)[0] if path else ""
        looks_like_module = bool(path and (
            "." in first  # github.com, golang.org, ...
            or path.startswith("std")
            or path.startswith("cmd/")
            or _is_stdlib_path(path)
        ))
        if looks_like_module:
            return await self.serve_unit(request)
        return PlainTextResponse(
            f"Route {request.url.path!r} is not yet implemented in the Python port. "
            f"See the Go implementation in internal/frontend/.",
            status_code=501,
        )

    def Install(
        self,
        handle: Callable[[str, Callable[[Request], Awaitable[Response]]], None],
        cacher: Any,
        auth_values: List[str],
    ) -> None:
        """Mirror Server.Install: register routes on the supplied router.

        ``handle`` is a function ``(path, handler) -> None``. In Go this is
        ``router.Handle``; the Python port adapts a FastAPI/Starlette router
        the same way.
        """
        # The full Go server has dozens of routes registered via several
        # ServeMuxes (see internal/frontend/server.go::Install). The Python
        # port wires up the minimum needed to serve a real response and a
        # catch-all 501 for everything else.
        handle("/", self.serve_homepage)
        handle("/about", self.serve_about)
        handle("/healthz", self.serve_healthz)
        handle("/version", self.serve_version)
        handle("/search", self.serve_search)
        handle("/search-help", self.serve_search_help)
        handle("/license-policy", self.serve_license_policy)
        handle("/badge/{path:path}", self.serve_badge)
        # /pkg and /mod redirects (see internal/frontend/redirect.go).
        from internal.frontend.redirect import (
            handlePackageDetailsRedirect, handleModuleDetailsRedirect,
        )

        async def _pkg_redirect(request: Request) -> Response:
            return await handlePackageDetailsRedirect(self, request)

        async def _mod_redirect(request: Request) -> Response:
            return await handleModuleDetailsRedirect(self, request)

        handle("/pkg/{path:path}", _pkg_redirect)
        handle("/mod/{path:path}", _mod_redirect)
        # Catch-all: report 501 for routes not yet ported.
        handle("/{path:path}", self.serve_not_implemented)

    def PanicHandler(self) -> tuple[Callable[[Request, BaseException], Response], Optional[BaseException]]:
        """Return a panic-handler callable. Mirrors Server.PanicHandler()."""

        def handler(request: Request, exc: BaseException) -> Response:
            _log.Errorf(None, "panic in handler %s: %v", request.url.path, exc)
            return PlainTextResponse(self.errorPage, status_code=500)

        return handler, None


def NewServer(scfg: ServerConfig) -> tuple[Optional[Server], Optional[BaseException]]:
    """Mirrors internal/frontend/server.go::NewServer."""
    try:
        cfg = scfg.Config or _config.Config()
        s = Server(
            fetch_server=scfg.FetchServer,
            get_data_source=scfg.DataSourceGetter,
            queue=scfg.Queue,
            template_fs=scfg.TemplateFS,
            static_fs=scfg.StaticFS,
            third_party_fs=scfg.ThirdPartyFS,
            dev_mode=scfg.DevMode,
            go_doc_mode=scfg.GoDocMode,
            local_mode=scfg.LocalMode,
            local_modules=scfg.LocalModules,
            app_version_label=cfg.AppVersionLabel(),
            google_tag_manager_id=cfg.GoogleTagManagerID,
            serve_stats=cfg.ServeStats,
            reporter=scfg.Reporter,
            vuln_client=scfg.VulndbClient,
            version_id=cfg.VersionID,
            instance_id=cfg.InstanceID,
            http_client=scfg.HTTPClient,
            record_code_wiki_metrics=scfg.RecordCodeWikiMetrics,
        )
        return s, None
    except BaseException as e:
        return None, _derrors.DError(f"NewServer(...): {e}", wraps=e)


def TagRoute(route: str, request: Request) -> str:
    """Mirrors internal/frontend/server.go::TagRoute (used for stat tagging)."""
    return route


# Wire up additional ported helpers as methods on the Server class.
def _wire_extras() -> None:
    try:
        from internal.frontend.latest_version import install as _install_latest
        _install_latest(Server)
    except ImportError:  # pragma: no cover
        pass


_wire_extras()
