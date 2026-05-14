"""Python port of internal/middleware/godocredirect.go.

Redirects requests from godoc.org to pkg.go.dev. Mirrors the Go file's
URL-rewriting rules verbatim so the same paths produce the same
redirects.
"""
from __future__ import annotations

import urllib.parse
from typing import Awaitable, Callable

from starlette.requests import Request
from starlette.responses import RedirectResponse, Response

from internal.middleware import middleware as _mw


goGithubRepoURLPath = "/github.com/golang/go"
pkgGoDevHost = "pkg.go.dev"


def GodocOrgRedirect() -> _mw.Middleware:
    def wrap(h: _mw.Handler) -> _mw.Handler:
        async def inner(request: Request) -> Response:
            host = (request.headers.get("host") or "").lower()
            if not host.endswith("godoc.org"):
                return await h(request)
            target = pkgGoDevURL(request.url).geturl()
            return RedirectResponse(target, status_code=301)

        return inner

    return wrap


def pkgGoDevURL(godoc_url) -> urllib.parse.SplitResult:
    """Translate a godoc.org URL to its pkg.go.dev equivalent.

    Accepts either a Starlette URL object or a urllib SplitResult/string.
    """
    if hasattr(godoc_url, "path"):
        path = godoc_url.path
        raw_query = godoc_url.query if isinstance(godoc_url.query, str) else ""
    else:
        u = urllib.parse.urlsplit(str(godoc_url))
        path, raw_query = u.path, u.query

    query = urllib.parse.parse_qs(raw_query, keep_blank_values=True)
    out_query: dict[str, list[str]] = {"utm_source": ["godoc"]}

    out_host = pkgGoDevHost
    out_path = path

    if "/vendor/" in path or path.endswith("/vendor"):
        out_path = "/"
        return _split("https", out_host, out_path, out_query)

    if path.startswith(goGithubRepoURLPath) or path.startswith(goGithubRepoURLPath + "/src"):
        trimmed = path.removeprefix(goGithubRepoURLPath)
        trimmed = trimmed.removeprefix("/src") if trimmed.startswith("/src") else trimmed
        if trimmed == "":
            trimmed = "/std"
        return _split("https", out_host, trimmed, out_query)

    if "status.svg" in query or "status.png" in query:
        out_path = "/badge" + path
        return _split("https", out_host, out_path, out_query)

    if path == "/-/go":
        out_path = "/std"
    elif path == "/-/about":
        out_path = "/about"
    elif path == "/C":
        out_path = "/C"
    elif path == "/":
        qparam = query.get("q", [""])[0]
        if qparam:
            out_path = "/search"
            out_query["q"] = [qparam]
        else:
            out_path = "/"
    elif path == "":
        out_path = ""
    elif path == "/-/subrepo":
        out_path = "/search"
        out_query["q"] = ["golang.org/x"]
    else:
        out_path = path.rstrip("/")
        # If "imports" or "importers" appear in the query, translate them.
        if "imports" in query:
            out_query["tab"] = ["imports"]
        elif "importers" in query:
            out_query["tab"] = ["importedby"]

    return _split("https", out_host, out_path, out_query)


def _split(scheme: str, host: str, path: str, query: dict[str, list[str]]) -> urllib.parse.SplitResult:
    qs = urllib.parse.urlencode(query, doseq=True)
    return urllib.parse.SplitResult(scheme=scheme, netloc=host, path=path, query=qs, fragment="")
