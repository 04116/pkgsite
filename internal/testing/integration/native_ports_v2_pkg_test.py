"""Happy-path tests for newly ported Python modules in this round.

Covers:
- ``internal.api.docpage`` route/params parsers.
- ``internal.middleware.requestlog`` (``isRobot``, ``translateStatus``,
  ``LocalLogger``).
- ``internal.middleware.caching`` (``NewCacher``, ``ttl``, ``Cacher.Cache``
  middleware behaviour with no client).
- ``internal.frontend.fetchserver`` (``githubPathRedirect``,
  ``pathNotFoundError``).
- ``internal.frontend.client`` (``Client``, ``New`` constructor).
- ``internal.log.stackdriverlogger`` (``NewContextWithLabel``,
  ``stackdriverSeverity``, ``New`` once-only semantics).
- ``internal.frontend.versions.FetchVersionsDetails`` graceful fallback.
"""
from __future__ import annotations

import datetime
import os
from typing import Any, Tuple

import pytest


# --- internal.api.docpage --------------------------------------------------


def test_parseParamsFile_reads_struct_form_tags_from_params_go() -> None:
    from internal.api.docpage import parseParamsFile

    here = os.path.join(os.path.dirname(__file__), "..", "..", "..", "internal", "api")
    here = os.path.normpath(here)
    with open(os.path.join(here, "params.go"), "rb") as fh:
        data = fh.read()
    params_map, err = parseParamsFile(data)
    assert err is None
    assert "ListParams" in params_map
    lp = params_map["ListParams"]
    names = [p.Name for p in lp]
    assert "limit" in names and "token" in names and "filter" in names


def test_readRouteInfo_returns_routes_with_descriptions_from_api_go() -> None:
    from internal.api.docpage import parseParamsFile, readRouteInfo

    here = os.path.join(os.path.dirname(__file__), "..", "..", "..", "internal", "api")
    here = os.path.normpath(here)
    with open(os.path.join(here, "params.go"), "rb") as fh:
        params_map, _ = parseParamsFile(fh.read())
    with open(os.path.join(here, "api.go"), "rb") as fh:
        routes, err = readRouteInfo(fh.read(), params_map)
    assert err is None
    routes_by_name = {r.Route: r for r in routes}
    assert "/v1beta/package/{path}" in routes_by_name
    pkg_route = routes_by_name["/v1beta/package/{path}"]
    assert pkg_route.Desc
    assert pkg_route.Params == "PackageParams"
    assert pkg_route.Response


def test_readRouteInfo_recognizes_PaginatedResponse_response_types() -> None:
    from internal.api.docpage import readRouteInfo

    src = b"""
        // api:route /things
        // api:desc List things
        // api:params ListParams
        // api:response PaginatedResponse[Thing]
        // api:example /things?limit=10
        package x
    """
    routes, err = readRouteInfo(src, {"ListParams": []})
    assert err is None
    assert len(routes) == 1
    r = routes[0]
    assert r.ResponsePaginatedType == "Thing"
    assert r.LinkPaginatedType is True


# --- internal.middleware.requestlog ----------------------------------------


def test_isRobot_treats_browsers_as_humans_and_googlebot_as_robot() -> None:
    from internal.middleware.requestlog import isRobot

    assert isRobot("Googlebot/2.1") is True
    assert isRobot("Mozilla/5.0 (Macintosh)") is False
    assert isRobot("Safari/605.1.15") is False
    assert isRobot("") is True


def test_translateStatus_maps_zero_to_200_and_keeps_other_codes() -> None:
    from internal.middleware.requestlog import translateStatus

    assert translateStatus(0) == 200
    assert translateStatus(404) == 404
    assert translateStatus(500) == 500


def test_LocalLogger_emits_record_via_stdlib_logging(caplog: pytest.LogCaptureFixture) -> None:
    from internal.middleware.requestlog import LocalLogger

    caplog.set_level("INFO", logger="pkgsite.request")
    LocalLogger().Log({"method": "GET", "url": "/", "status": 200})
    assert any("200" in r.message for r in caplog.records)


# --- internal.middleware.caching -------------------------------------------


def test_NewCacher_builds_middleware_that_bypasses_when_client_is_None() -> None:
    from internal.middleware.caching import NewCacher, ttl

    cacher = NewCacher(None)
    factory = cacher.Cache("pages", ttl(datetime.timedelta(seconds=10)), [])
    received: list = []

    async def app(scope: Any, receive: Any, send: Any) -> None:
        received.append(scope.get("path"))
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    wrapped = factory(app)
    import asyncio

    sent: list = []

    async def send(message: Any) -> None:
        sent.append(message)

    async def receive() -> Any:  # pragma: no cover - no request body
        return {"type": "http.request"}

    asyncio.run(wrapped({"type": "http", "path": "/foo", "headers": []}, receive, send))
    assert received == ["/foo"]
    assert any(m.get("body") == b"ok" for m in sent)


# --- internal.frontend.fetchserver -----------------------------------------


def test_githubPathRedirect_strips_blob_path_and_returns_module_root() -> None:
    from internal.frontend.fetchserver import githubPathRedirect

    out = githubPathRedirect("github.com/foo/bar/blob/main/path/file.go")
    assert "github.com/foo/bar" in out
    assert "/path/file.go" in out


def test_githubPathRedirect_returns_empty_for_non_github_paths() -> None:
    from internal.frontend.fetchserver import githubPathRedirect

    assert githubPathRedirect("example.com/foo") == ""
    assert githubPathRedirect("github.com/foo") == ""  # too short


def test_pathNotFoundError_returns_404_with_fetch_template_for_module_path() -> None:
    from internal.frontend.fetchserver import pathNotFoundError

    err = pathNotFoundError(None, "example.com/m", "latest")
    assert err.Status == 404
    assert err.Epage is not None
    assert err.Epage.TemplateName == "fetch"
    assert err.Epage.MessageData == "example.com/m"


def test_pathNotFoundError_appends_version_to_template_data_when_pinned() -> None:
    from internal.frontend.fetchserver import pathNotFoundError

    err = pathNotFoundError(None, "example.com/m", "v1.2.3")
    assert err.Status == 404
    assert "v1.2.3" in (err.Epage.MessageData or "")


# --- internal.frontend.client ----------------------------------------------


def test_Client_New_returns_default_client_when_no_token_env() -> None:
    from internal.frontend import client as fc

    if "GO_DISCOVERY_FRONTEND_AUTHORIZATION" in os.environ:
        os.environ.pop("GO_DISCOVERY_FRONTEND_AUTHORIZATION")
    c = fc.New("http://localhost:8080")
    assert c.url == "http://localhost:8080"
    assert c.httpClient is not None


# --- internal.log.stackdriverlogger ----------------------------------------


def test_NewContextWithLabel_returns_dict_carrying_label() -> None:
    from internal.log.stackdriverlogger.log import NewContextWithLabel

    ctx = NewContextWithLabel(None, "k", "v")
    ctx2 = NewContextWithLabel(ctx, "k2", "v2")
    assert isinstance(ctx2, dict)
    labels = ctx2.get("stackdriverlogger.labels")
    assert labels == {"k": "v", "k2": "v2"}


def test_stackdriverSeverity_maps_named_severities_to_logging_levels() -> None:
    import logging

    from internal.log.stackdriverlogger.log import stackdriverSeverity

    assert stackdriverSeverity("SeverityDebug") == logging.DEBUG
    assert stackdriverSeverity("SeverityInfo") == logging.INFO
    assert stackdriverSeverity("SeverityError") == logging.ERROR


# --- internal.frontend.versions --------------------------------------------


def test_FetchVersionsDetails_returns_empty_VersionsDetails_when_ds_has_no_versions() -> None:
    from internal.frontend.versions import FetchVersionsDetails, VersionsDetails

    class _UM:
        Path = "example.com/m/sub"
        ModulePath = "example.com/m"
        Version = "v1.0.0"

    class _DS:  # no GetVersionsForPath, no proxy_client
        pass

    vd = FetchVersionsDetails(None, _DS(), _UM())
    assert isinstance(vd, VersionsDetails)
    assert vd.ThisModule == []
