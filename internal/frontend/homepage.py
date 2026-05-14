"""Python port of internal/frontend/homepage.go.

Renders the homepage using the real Go templates shipped under
``static/`` via the :mod:`internal.frontend.templates` engine, so the
HTML output is byte-for-byte the same shape as pkg.go.dev.
"""
from __future__ import annotations

import dataclasses
import random
from typing import Any, List

from starlette.requests import Request
from starlette.responses import HTMLResponse, Response

from internal.frontend.templates import get_templates


@dataclasses.dataclass
class _SearchTip:
    Text: str = ""
    Example1: str = ""
    Example2: str = ""


searchTips: List[_SearchTip] = [
    _SearchTip(
        Text="Search for a package, for example",
        Example1="http", Example2="command",
    ),
    _SearchTip(
        Text="Search for a symbol, for example",
        Example1="Unmarshal", Example2="io.Reader",
    ),
    _SearchTip(
        Text=("Search for symbols within a package using the # filter. "
              "For example"),
        Example1="golang.org/x #error", Example2="#reader io",
    ),
]


@dataclasses.dataclass
class LocalModule:
    ModulePath: str = ""
    Dir: str = ""


@dataclasses.dataclass
class Homepage:
    Title: str = "Go Packages"
    TipIndex: int = 0
    SearchTips: List[_SearchTip] = dataclasses.field(default_factory=list)
    LocalModules: List[LocalModule] = dataclasses.field(default_factory=list)


def _base_context(server: Any) -> dict:
    cfg = getattr(server, "cfg", None)
    return {
        "AppVersionLabel": getattr(cfg, "AppVersionLabel", "20260514t000000"),
        "GoogleTagManagerID": getattr(cfg, "GoogleTagManagerID", ""),
        "LocalMode": bool(getattr(server, "localMode", False)),
        "DevMode": bool(getattr(server, "devMode", False)),
        "AllowWideContent": False,
        "UseResponsiveLayout": True,
        "SearchPrompt": "Search packages or symbols",
        "Query": "",
        "SearchMode": "",
        "HTMLTitle": "",
        "PageType": "",
    }


async def serveHomepage(server: Any, request: Request) -> Response:
    tips = list(searchTips)
    ctx = _base_context(server)
    ctx.update({
        "TipIndex": random.randrange(len(tips)) if tips else 0,
        "SearchTips": [dataclasses.asdict(t) for t in tips],
        "LocalModules": [dataclasses.asdict(m) for m in getattr(server, "localModules", []) or []],
    })
    body = get_templates().render("frontend", ctx, page="homepage")
    return HTMLResponse(body)


from internal.frontend.server import Server as _Server  # noqa: E402


async def _serve_homepage_method(self: Any, request: Request) -> Response:
    return await serveHomepage(self, request)


_Server.serveHomepage = staticmethod(serveHomepage)
_Server.serve_homepage = _serve_homepage_method
