"""Happy-path tests for internal/frontend/search.py helpers."""
from __future__ import annotations

import datetime

from internal.frontend.search import (
    SearchPage,
    SearchResult,
    elapsedTime,
    isCapitalized,
    modulePaths,
    newSearchResult,
    packagePaths,
    rawSearchMode,
    rawSearchQuery,
    searchMode,
    searchModePackage,
    searchModeSymbol,
    searchQueryAndFilters,
    shouldDefaultToSymbolSearch,
    subResult,
)


class _QP(dict):
    def __init__(self, **kwargs):
        super().__init__(kwargs)


class _Req:
    def __init__(self, q: str = "", m: str = "") -> None:
        self.query_params = _QP(q=q, m=m)


def test_rawSearchQuery_trims_whitespace_from_q_parameter():
    assert rawSearchQuery(_Req(q="  hello  ")) == "hello"


def test_rawSearchMode_trims_whitespace_from_m_parameter():
    assert rawSearchMode(_Req(q="x", m="  symbol ")) == "symbol"


def test_searchQueryAndFilters_separates_hash_prefixed_filters():
    q, f = searchQueryAndFilters(_Req(q="#Foo bar"))
    assert q == "Foo bar"
    assert f == ["Foo"]


def test_isCapitalized_returns_true_for_uppercase_start():
    assert isCapitalized("Unmarshal") is True
    assert isCapitalized("unmarshal") is False
    assert isCapitalized("") is False


def test_shouldDefaultToSymbolSearch_detects_single_capitalised_word():
    assert shouldDefaultToSymbolSearch("Unmarshal") is True
    assert shouldDefaultToSymbolSearch("unmarshal") is False
    assert shouldDefaultToSymbolSearch("foo bar") is False


def test_shouldDefaultToSymbolSearch_treats_url_like_input_as_package_search():
    assert shouldDefaultToSymbolSearch("example.com") is False


def test_searchMode_returns_symbol_when_query_contains_filter():
    assert searchMode(_Req(q="#Unmarshal")) == searchModeSymbol


def test_searchMode_returns_package_for_general_phrase_queries():
    assert searchMode(_Req(q="foo bar")) == searchModePackage


def test_packagePaths_returns_none_for_empty_input():
    assert packagePaths("Other", []) is None


def test_packagePaths_constructs_subResult_with_module_relative_links():
    class _R:
        PackagePath = "example.com/m/sub"
        ModulePath = "example.com/m"
    out = packagePaths("hdr", [_R()])
    assert isinstance(out, subResult)
    assert out.Links[0].Body == "sub"


def test_modulePaths_orders_results_by_descending_major_version():
    out = modulePaths("Other", {"a/v1": 1, "a/v2": 2, "a/v3": 3})
    assert [l.Body for l in out.Links] == ["v3", "v2", "v1"]


def test_elapsedTime_returns_today_within_six_to_twenty_four_hour_window():
    now = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=10)
    assert elapsedTime(now) == "today"


def test_elapsedTime_returns_hour_string_for_recent_timestamps():
    now = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=3)
    assert "hours ago" in elapsedTime(now)


def test_newSearchResult_marks_main_packages_as_commands():
    class _R:
        Name = "main"
        PackagePath = "example.com/cmd/foo"
        ModulePath = "example.com"
        Version = "v1.0.0"
        Synopsis = "demo"
        Licenses = ["MIT"]
        CommitTime = None
        NumImportedBy = 0
        SameModule = []
        OtherMajor = {}

    sr = newSearchResult(_R(), False)
    assert sr.ChipText == "command"
    assert sr.Name == "foo"


def test_newSearchResult_marks_stdlib_results_with_chip():
    class _R:
        Name = "fmt"
        PackagePath = "fmt"
        ModulePath = "std"
        Version = "v1.21.0"
        Synopsis = "Package fmt"
        Licenses = []
        CommitTime = None
        NumImportedBy = 0
        SameModule = []
        OtherMajor = {}

    sr = newSearchResult(_R(), False)
    assert sr.ChipText == "standard library"


def test_SearchPage_defaults_to_empty_results_list():
    p = SearchPage()
    assert p.Results == [] and p.PackageTabQuery == ""


# --- DB-backed search (Option A: connect to a real postgres) ----------------


def _open_real_db_or_skip():
    """Open the postgres DB configured via env vars, or skip the test."""
    import os
    import pytest
    if not os.environ.get("GO_DISCOVERY_DATABASE_HOST"):
        pytest.skip("GO_DISCOVERY_DATABASE_HOST not set; skipping live-DB test")
    from cmd.internal.cmdconfig import cmdconfig
    from internal.config.serverconfig import config as serverconfig
    cfg, err = serverconfig.Init(None)
    if err is not None or not cfg or not cfg.DBHost:
        pytest.skip("serverconfig.Init failed; skipping live-DB test")
    ds = cmdconfig.OpenDB(None, cfg, False)
    if ds is None:
        pytest.skip("OpenDB returned None; skipping live-DB test")
    return ds


def test_dbSearch_returns_ranked_results_for_well_known_tool_query():
    from internal.frontend.search import dbSearch
    ds = _open_real_db_or_skip()
    results, total = dbSearch(ds, "tool", "", 10, 0)
    assert total >= len(results) > 0
    paths = [r.PackagePath for r in results]
    # The Go server's "popular" search consistently surfaces these for "tool":
    assert any("tools/cmd" in p for p in paths)
    # All results have non-zero scores from popular_search.
    assert all(r.Score > 0.0 for r in results)


def test_dbSearch_returns_stdlib_match_for_encoding_json_query():
    from internal.frontend.search import dbSearch
    ds = _open_real_db_or_skip()
    results, _ = dbSearch(ds, "encoding json", "", 5, 0)
    paths = [r.PackagePath for r in results]
    assert "encoding/json" in paths


def test_dbSearch_returns_empty_when_query_is_blank():
    from internal.frontend.search import dbSearch
    ds = _open_real_db_or_skip()
    assert dbSearch(ds, "", "", 5, 0) == ([], 0)


def test_serve_search_renders_db_results_inside_real_chrome():
    """End-to-end: /search?q=tool returns popular_search hits in HTML chrome."""
    import os
    import pytest
    if not os.environ.get("GO_DISCOVERY_DATABASE_HOST"):
        pytest.skip("GO_DISCOVERY_DATABASE_HOST not set; skipping live-DB test")
    from cmd.frontend.main import build_app, _build_arg_parser
    from starlette.testclient import TestClient

    args = _build_arg_parser().parse_args([])
    app = build_app(args)
    with TestClient(app) as c:
        r = c.get("/search?q=tool", follow_redirects=False)
    assert r.status_code == 200
    body = r.text
    # Header chrome (real pkg.go.dev template).
    assert "<title>tool - Search Results - Go Packages</title>" in body
    # At least one DB-driven snippet for the "tool" query.
    assert "tools/cmd" in body
