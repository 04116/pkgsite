"""Happy-path tests for Round-2 ported packages.

Covers the newly-real ``internal/middleware/*.py`` shims, the
``internal/middleware/timeout/`` and ``internal/middleware/stats/``
sub-packages, plus the top-level ``internal/`` Go-package files
(``util.py``, ``experiment.py``, ``request_info.py``).
"""
from __future__ import annotations

import asyncio
import os
import tempfile
import urllib.parse

import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.routing import Route
from starlette.testclient import TestClient

import internal
from internal.middleware import (
    accept_requests,
    godocredirect,
    middleware,
    panic,
    secureheaders,
    stats,
)
from internal.middleware.timeout import timeout as timeout_mw


# --- Helper: build a Starlette app whose root handler is wrapped by a single Middleware

def _app_with_middleware(mw, status: int = 200, body: str = "ok",
                        method: str = "GET", path: str = "/") -> Starlette:
    async def base_handler(request: Request) -> Response:
        return PlainTextResponse(body, status_code=status)

    wrapped = mw(base_handler)

    async def endpoint(request: Request) -> Response:
        return await wrapped(request)

    app = Starlette(routes=[Route(path, endpoint, methods=[method, "POST", "HEAD"])])
    return app


# --- accept_requests ---------------------------------------------------------


def test_accept_requests_returns_405_for_disallowed_method() -> None:
    mw = accept_requests.AcceptRequests("GET")
    app = _app_with_middleware(mw)
    client = TestClient(app)
    resp = client.post("/")
    assert resp.status_code == 405


def test_accept_requests_passes_through_allowed_method() -> None:
    mw = accept_requests.AcceptRequests("GET", "POST")
    app = _app_with_middleware(mw, body="hello")
    client = TestClient(app)
    resp = client.post("/")
    assert resp.status_code == 200
    assert resp.text == "hello"


def test_accept_requests_returns_414_for_overly_long_uri() -> None:
    mw = accept_requests.AcceptRequests("GET")
    app = _app_with_middleware(mw)
    client = TestClient(app)
    very_long_query = "x" * 1500
    resp = client.get(f"/?q={very_long_query}")
    assert resp.status_code == 414


# --- panic -------------------------------------------------------------------


def test_panic_middleware_invokes_panic_handler_on_exception() -> None:
    sentinel: dict = {}

    async def raising_handler(request: Request) -> Response:
        raise RuntimeError("boom")

    async def panic_handler(request: Request, exc: BaseException) -> Response:
        sentinel["caught"] = str(exc)
        return PlainTextResponse("safe", status_code=500)

    mw = panic.Panic(panic_handler)
    wrapped = mw(raising_handler)

    async def endpoint(request: Request) -> Response:
        return await wrapped(request)

    app = Starlette(routes=[Route("/", endpoint)])
    client = TestClient(app)
    resp = client.get("/")
    assert resp.status_code == 500
    assert resp.text == "safe"
    assert sentinel["caught"] == "boom"


# --- secureheaders -----------------------------------------------------------


def test_secureheaders_sets_csp_when_enabled() -> None:
    mw = secureheaders.SecureHeaders(True)
    app = _app_with_middleware(mw)
    client = TestClient(app)
    resp = client.get("/")
    assert "Content-Security-Policy" in resp.headers
    assert "object-src 'none'" in resp.headers["Content-Security-Policy"]
    assert resp.headers["X-Frame-Options"] == "deny"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"


def test_secureheaders_omits_csp_when_disabled() -> None:
    mw = secureheaders.SecureHeaders(False)
    app = _app_with_middleware(mw)
    client = TestClient(app)
    resp = client.get("/")
    assert "Content-Security-Policy" not in resp.headers
    assert resp.headers["X-Frame-Options"] == "deny"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"


# --- godocredirect -----------------------------------------------------------


def test_godocredirect_translates_root_search_query() -> None:
    u = urllib.parse.urlsplit("https://godoc.org/?q=fmt")
    out = godocredirect.pkgGoDevURL(u)
    assert out.netloc == "pkg.go.dev"
    assert out.path == "/search"
    qs = urllib.parse.parse_qs(out.query)
    assert qs["q"] == ["fmt"]
    assert qs["utm_source"] == ["godoc"]


def test_godocredirect_translates_about_path() -> None:
    u = urllib.parse.urlsplit("https://godoc.org/-/about")
    out = godocredirect.pkgGoDevURL(u)
    assert out.path == "/about"


def test_godocredirect_translates_status_svg_to_badge() -> None:
    u = urllib.parse.urlsplit("https://godoc.org/example.com/foo?status.svg")
    out = godocredirect.pkgGoDevURL(u)
    assert out.path == "/badge/example.com/foo"


# --- timeout -----------------------------------------------------------------


def test_timeout_returns_503_when_handler_exceeds_deadline() -> None:
    async def slow_handler(request: Request) -> Response:
        await asyncio.sleep(0.5)
        return PlainTextResponse("late")

    mw = timeout_mw.Timeout(0.05)
    wrapped = mw(slow_handler)

    async def endpoint(request: Request) -> Response:
        return await wrapped(request)

    app = Starlette(routes=[Route("/", endpoint)])
    client = TestClient(app)
    resp = client.get("/")
    assert resp.status_code == 503


def test_timeout_passes_through_fast_handler() -> None:
    async def fast_handler(request: Request) -> Response:
        return PlainTextResponse("fast")

    mw = timeout_mw.Timeout(1.0)
    wrapped = mw(fast_handler)

    async def endpoint(request: Request) -> Response:
        return await wrapped(request)

    app = Starlette(routes=[Route("/", endpoint)])
    client = TestClient(app)
    resp = client.get("/")
    assert resp.status_code == 200
    assert resp.text == "fast"


# --- stats -------------------------------------------------------------------


def test_stats_middleware_replaces_response_with_json_stats() -> None:
    mw = stats.Stats()
    app = _app_with_middleware(mw, body="hello world")
    client = TestClient(app)
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["StatusCode"] == 200
    assert body["Size"] == len(b"hello world")
    assert "Hash" in body and isinstance(body["Hash"], int)


# --- internal.util -----------------------------------------------------------


def test_internal_read_file_lines_skips_blanks_and_comments() -> None:
    with tempfile.NamedTemporaryFile("w", delete=False) as f:
        f.write("# comment\n\n  alpha  \nbeta\n# another\ngamma\n")
        path = f.name
    try:
        lines, err = internal.ReadFileLines(path)
        assert err is None
        assert lines == ["alpha", "beta", "gamma"]
    finally:
        os.unlink(path)


# --- internal.experiment (top-level Go package) -----------------------------


def test_internal_experiment_constant_in_experiments_map() -> None:
    assert internal.ExperimentEnableStdFrontendFetch in internal.Experiments
    assert internal.Experiment(Name="x", Rollout=10).Rollout == 10


# --- internal.request_info --------------------------------------------------


def test_internal_request_info_state_load_store_roundtrip() -> None:
    ri = internal.RequestInfo()
    ri.state_store("hello")
    assert ri.state_load() == "hello"


def test_internal_request_state_restorer_resets_to_old_value() -> None:
    ri = internal.NewRequestInfo(None)  # gives empty initial state ""
    ctx = internal.NewContextWithRequestInfo({}, ri)
    restore = internal.RequestState(ctx, "phase1")
    assert ri.state_load() == "phase1"
    restore()
    assert ri.state_load() == ""
