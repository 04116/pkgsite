"""Happy-path tests for the ``internal.api`` Python port.

Covers the pieces that are fully implemented (no DataSource needed):
``ParseParams``, page-token round-trips, ``paginate``, ``serveJSON``,
``ServeError``, ``trimPath``, ``filter``, ``versionCacheDur``, ``Error``
constructors, and ``OpenAPISpec`` loading.
"""
from __future__ import annotations

import datetime
import json
import os
from typing import Dict, List, Optional, Tuple

import pytest

from internal import api
from internal.api import params as params_mod
from internal.api import token as token_mod


# ---- ParseParams -----------------------------------------------------------


def test_ParseParams_populates_string_int_and_bool_fields_from_query() -> None:
    p = api.PackageParams()
    err = api.ParseParams(
        {"version": "v1.2.3", "examples": "true", "doc": "html"},
        p,
    )
    assert err is None
    assert p.Version == "v1.2.3"
    assert p.Examples is True
    assert p.Doc == "html"


def test_ParseParams_walks_into_embedded_ListParams_for_limit() -> None:
    p = api.SearchParams()
    err = api.ParseParams({"q": "foo", "limit": "50", "token": "abc"}, p)
    assert err is None
    assert p.Query == "foo"
    assert p.ListParams.Limit == 50
    assert p.ListParams.Token == "abc"


def test_ParseParams_returns_BadRequest_for_invalid_int() -> None:
    p = api.SymbolsParams()
    err = api.ParseParams({"limit": "not-an-int"}, p)
    assert isinstance(err, api.Error)
    assert err.Code == 400


def test_ParseParams_skips_field_not_present_in_query() -> None:
    p = api.PackageParams(Version="default")
    err = api.ParseParams({}, p)
    assert err is None
    assert p.Version == "default"  # untouched


# ---- token round-trips -----------------------------------------------------


@pytest.fixture(autouse=True)
def _set_k_service(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("K_SERVICE", "pkgsite-py-test")
    token_mod._reset_cipher_for_test()


def test_encodePageToken_and_decodePageToken_round_trip_integer_offset() -> None:
    enc, err = api.encodePageToken(42)
    assert err is None and enc
    assert api.decodePageToken(enc) == 42


def test_decodePageToken_rejects_overly_large_offset() -> None:
    enc, err = api.encodePageToken(api.maxOffset + 1)
    assert err is None
    with pytest.raises(RuntimeError, match="offset too large"):
        api.decodePageToken(enc)


def test_decodePageToken_rejects_token_older_than_expiry() -> None:
    past = datetime.datetime.now(datetime.timezone.utc) - api.tokenExpiry - datetime.timedelta(seconds=10)
    enc, err = api.encodePageToken1(7, past)
    assert err is None
    with pytest.raises(RuntimeError, match="expired"):
        api.decodePageToken(enc)


def test_encodeStringPageToken_round_trip_recovers_string() -> None:
    enc, err = api.encodeStringPageToken("cursor-state-xyz")
    assert err is None and enc
    assert api.decodeStringPageToken(enc) == "cursor-state-xyz"


def test_tokenCipher_falls_back_to_pkgsite_py_when_K_SERVICE_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without ``K_SERVICE`` the Python port derives a stable AES key from
    ``"pkgsite-py"`` so the v1beta JSON API still works locally."""
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.delenv("GO_DISCOVERY_SERVICE", raising=False)
    token_mod._reset_cipher_for_test()
    key, err = api.tokenCipher()
    import hashlib
    assert err is None
    assert key == hashlib.sha256(b"pkgsite-py").digest()


def test_tokenCipher_uses_K_SERVICE_when_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("K_SERVICE", "my-service")
    token_mod._reset_cipher_for_test()
    key, err = api.tokenCipher()
    import hashlib
    assert err is None
    assert key == hashlib.sha256(b"my-service").digest()


# ---- paginate --------------------------------------------------------------


def test_paginate_returns_first_page_with_next_token_when_more_remain() -> None:
    items = list(range(50))
    lp = api.ListParams(Limit=10)
    page, err = api.paginate(items, lp, default_limit=10)
    assert err is None
    assert page.Items == list(range(10))
    assert page.Total == 50
    assert page.NextPageToken != ""


def test_paginate_returns_last_page_without_next_token() -> None:
    items = list(range(8))
    lp = api.ListParams(Limit=20)
    page, err = api.paginate(items, lp, default_limit=20)
    assert err is None
    assert page.Items == items
    assert page.NextPageToken == ""


def test_paginate_uses_default_limit_when_unset() -> None:
    items = list(range(100))
    lp = api.ListParams()
    page, err = api.paginate(items, lp, default_limit=25)
    assert err is None and len(page.Items) == 25


def test_paginate_resumes_from_token_returned_by_first_page() -> None:
    items = list(range(30))
    page1, err = api.paginate(items, api.ListParams(Limit=10), default_limit=10)
    assert err is None
    page2, err = api.paginate(items, api.ListParams(Limit=10, Token=page1.NextPageToken), default_limit=10)
    assert err is None
    assert page2.Items == list(range(10, 20))


# ---- serveJSON / ServeError ------------------------------------------------


class _FakeResponse:
    def __init__(self) -> None:
        self.headers: Dict[str, str] = {}
        self.status: int = 0
        self.body: bytes = b""

    def setters(self):
        return (
            lambda b: setattr(self, "body", self.body + b),
            lambda k, v: self.headers.__setitem__(k, v),
            lambda s: setattr(self, "status", s),
        )


def test_serveJSON_writes_body_and_cache_control_for_long_dur() -> None:
    resp = _FakeResponse()
    write, set_h, set_s = resp.setters()
    err = api.serveJSON(write, set_h, set_s, 200, {"hello": "world"}, api.longCacheDur)
    assert err is None
    assert resp.status == 200
    assert json.loads(resp.body) == {"hello": "world"}
    assert resp.headers["Content-Type"] == "application/json"
    assert resp.headers["Cache-Control"] == f"public, max-age={int(api.longCacheDur.total_seconds())}"


def test_serveJSON_uses_no_store_for_zero_cache_dur() -> None:
    resp = _FakeResponse()
    err = api.serveJSON(*resp.setters(), 200, {"x": 1}, api.noCache)
    assert err is None
    assert resp.headers["Cache-Control"] == "no-store"


def test_ServeError_serializes_Error_to_json_with_provided_status() -> None:
    resp = _FakeResponse()
    err = api.BadRequest("nope", "fix it")
    werr = api.ServeError(*resp.setters(), err)
    assert werr is None
    assert resp.status == 400
    body = json.loads(resp.body)
    assert body["code"] == 400 and body["message"] == "nope"
    assert body["fixes"] == ["fix it"]


def test_ServeError_wraps_arbitrary_exception_into_500_response() -> None:
    resp = _FakeResponse()
    werr = api.ServeError(*resp.setters(), RuntimeError("internal kaboom"))
    assert werr is None
    assert resp.status == 500
    body = json.loads(resp.body)
    assert body["code"] == 500


# ---- helpers --------------------------------------------------------------


def test_trimPath_strips_prefix_and_surrounding_slashes() -> None:
    assert api.trimPath("/v1beta/package/golang.org/x/time/", "/v1beta/package/") == "golang.org/x/time"


def test_filter_returns_subset_matching_regex() -> None:
    items = [{"path": "alpha"}, {"path": "beta"}, {"path": "gamma"}]
    out, err = api.filter(items, r"^a.+", values=lambda i: [i["path"]])
    assert err is None and out == [{"path": "alpha"}]


def test_filter_returns_BadRequest_for_invalid_regex() -> None:
    out, err = api.filter([1, 2, 3], r"(unclosed", values=lambda i: [str(i)])
    assert out == []
    assert isinstance(err, api.Error) and err.Code == 400


def test_versionCacheDur_uses_long_for_immutable_version() -> None:
    assert api.versionCacheDur("v1.2.3") == api.longCacheDur


def test_versionCacheDur_uses_short_for_latest_alias() -> None:
    from internal import version as ver

    assert api.versionCacheDur(ver.Latest) == api.shortCacheDur


# ---- types / Error constructors -------------------------------------------


def test_BadRequest_returns_Error_with_status_400_and_fixes() -> None:
    e = api.BadRequest("oops", "try x")
    assert e.Code == 400
    assert e.Fixes == ["try x"]


def test_InternalServerError_returns_500_with_lowercased_phrase() -> None:
    e = api.InternalServerError("boom %s", "bang")
    assert e.Code == 500 and e.Message == "internal server error"
    assert "bang" in str(e)


# ---- OpenAPISpec ----------------------------------------------------------


def test_OpenAPISpec_loads_spec_bytes_at_import() -> None:
    assert isinstance(api.OpenAPISpec, bytes)
    assert b"openapi" in api.OpenAPISpec


# ---- makeCandidates -------------------------------------------------------


def test_makeCandidates_extracts_module_and_package_paths_from_unit_metas() -> None:
    class _UM:
        def __init__(self, m: str, p: str) -> None:
            self.ModulePath = m
            self.Path = p

    out = api.makeCandidates([_UM("m/1", "m/1/pkg"), _UM("m/2", "m/2/pkg")])
    assert out == [
        api.Candidate(ModulePath="m/1", PackagePath="m/1/pkg"),
        api.Candidate(ModulePath="m/2", PackagePath="m/2/pkg"),
    ]


# ---- Live v1beta JSON API (DB-backed) -------------------------------------


def _live_v1beta_client_or_skip():
    """Build a TestClient over the real frontend app, or skip if no DB."""
    if not os.environ.get("GO_DISCOVERY_DATABASE_HOST"):
        pytest.skip("GO_DISCOVERY_DATABASE_HOST not set; skipping live v1beta tests")
    from cmd.frontend.main import build_app, _build_arg_parser
    from starlette.testclient import TestClient

    args = _build_arg_parser().parse_args([])
    app = build_app(args)
    return TestClient(app)


def test_v1beta_module_returns_real_metadata_for_known_module():
    c = _live_v1beta_client_or_skip()
    r = c.get("/v1beta/module/golang.org/x/tools")
    assert r.status_code == 200
    payload = r.json()
    assert payload["path"] == "golang.org/x/tools"
    assert payload["version"].startswith("v")
    assert payload["isRedistributable"] is True


def test_v1beta_module_returns_404_for_unknown_module():
    c = _live_v1beta_client_or_skip()
    r = c.get("/v1beta/module/zzz.invalid/nope")
    assert r.status_code == 404
    assert r.json() == {"code": 404, "message": "not found", "fixes": []}


def test_v1beta_module_returns_400_when_path_is_missing():
    c = _live_v1beta_client_or_skip()
    r = c.get("/v1beta/module/")
    assert r.status_code == 400
    body = r.json()
    assert body["code"] == 400
    assert "module path" in body["message"]


def test_v1beta_versions_lists_known_module_versions_in_descending_order():
    c = _live_v1beta_client_or_skip()
    r = c.get("/v1beta/versions/golang.org/x/tools?limit=3")
    assert r.status_code == 200
    versions = r.json()["items"]
    assert versions, "expected at least one version row"
    assert all(v["modulePath"] == "golang.org/x/tools" for v in versions)


def test_v1beta_packages_lists_packages_under_a_module():
    c = _live_v1beta_client_or_skip()
    r = c.get("/v1beta/packages/golang.org/x/tools?limit=5")
    assert r.status_code == 200
    body = r.json()
    assert body["modulePath"] == "golang.org/x/tools"
    paths = [p["path"] for p in body["packages"]["items"]]
    assert any(p.startswith("golang.org/x/tools/") for p in paths)


def test_v1beta_search_returns_results_for_popular_query():
    c = _live_v1beta_client_or_skip()
    r = c.get("/v1beta/search?q=tool&limit=3")
    assert r.status_code == 200
    items = r.json()["items"]
    assert items, "expected non-empty popular_search results for 'tool'"
    paths = [it["packagePath"] for it in items]
    assert any("tools/cmd" in p for p in paths)


def test_v1beta_search_returns_400_when_query_is_missing():
    c = _live_v1beta_client_or_skip()
    r = c.get("/v1beta/search")
    assert r.status_code == 400
    assert r.json()["message"] == "missing query"


def test_v1beta_package_serves_doc_text_for_encoding_json():
    c = _live_v1beta_client_or_skip()
    r = c.get("/v1beta/package/encoding/json?doc=text")
    assert r.status_code == 200
    payload = r.json()
    assert payload["isStandardLibrary"] is True
    assert payload["packageInfo"]["path"] == "encoding/json"
    assert "Package json" in payload["docs"]


def test_v1beta_symbols_lists_exported_identifiers_for_encoding_json():
    c = _live_v1beta_client_or_skip()
    r = c.get("/v1beta/symbols/encoding/json?limit=10")
    assert r.status_code == 200
    body = r.json()
    names = [s["name"] for s in body["symbols"]["items"]]
    assert "Marshal" in names or "Unmarshal" in names or "Compact" in names


def test_v1beta_imported_by_returns_importers_for_encoding_json():
    c = _live_v1beta_client_or_skip()
    r = c.get("/v1beta/imported-by/encoding/json?limit=5")
    assert r.status_code == 200
    body = r.json()
    assert body["modulePath"] == "std"
    assert isinstance(body["importedBy"]["items"], list)
    assert body["importedBy"]["total"] >= 0


def test_v1beta_vulns_returns_empty_paginated_response_when_no_client():
    c = _live_v1beta_client_or_skip()
    r = c.get("/v1beta/vulns/golang.org/x/tools")
    assert r.status_code == 200
    assert r.json() == {"items": [], "total": 0, "nextPageToken": ""}


def test_v1beta_routes_set_correct_cache_control_headers():
    c = _live_v1beta_client_or_skip()
    # Search results: short cache.
    r = c.get("/v1beta/search?q=tool&limit=1")
    assert r.headers["cache-control"] == "public, max-age=3600"
    # Module info for a tagged version: long cache.
    r = c.get("/v1beta/module/golang.org/x/tools?version=v0.45.0")
    if r.status_code == 200:
        assert r.headers["cache-control"] == "public, max-age=10800"


# ---- Stub-replacement guard (regression: API handlers used to 501) --------


def test_serve_handlers_are_no_longer_501_stubs():
    """The Serve* functions used to be NotImplementedError stubs that returned
    501 from the live server. Make sure they're real coroutines now."""
    import inspect
    for name in (
        "ServePackage", "ServeModule", "ServeModuleVersions",
        "ServeModulePackages", "ServeSearch", "ServePackageSymbols",
        "ServePackageImportedBy", "ServeVulnerabilities",
    ):
        handler = getattr(api, name)
        assert inspect.iscoroutinefunction(handler), \
            f"{name} should be an async handler, got {type(handler).__name__}"
