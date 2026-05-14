"""Happy-path tests for the postgres helpers, fakedatasource and fetchdatasource ports."""
from __future__ import annotations


# ---- internal.postgres.search ---------------------------------------------


def test_GeneratePathTokens_splits_path_into_indexable_tokens() -> None:
    from internal.postgres.search import GeneratePathTokens

    tokens = GeneratePathTokens("github.com/foo/bar-baz")
    # The package path always shows up, dash splits add subparts.
    assert "foo" in tokens
    assert "bar-baz" in tokens
    assert "bar" in tokens
    assert "baz" in tokens
    # github.com is a common hostname and should be dropped from the leaf tokens.
    assert "github.com" not in tokens


def test_GeneratePathTokens_keeps_long_subpaths_and_drops_common_hostnames() -> None:
    from internal.postgres.search import GeneratePathTokens

    tokens = GeneratePathTokens("example.com/x/y")
    # example is not a common host part, so it should appear.
    assert "example" in tokens
    assert "x/y" in tokens
    assert "example.com" in tokens


def test_Search_returns_empty_when_db_not_configured() -> None:
    from internal.postgres.search import Search, SearchOptions

    results, err = Search(object(), None, "mux", SearchOptions(MaxResultCount=10))
    assert results == []
    assert err is None


# ---- internal.postgres.search.type & query.gen ----------------------------


def test_search_type_ParseInputType_classifies_query_shape() -> None:
    from internal.postgres.search.type import (
        InputTypeMultiWord,
        InputTypeNoDot,
        InputTypeOneDot,
        InputTypeTwoDots,
        InputTypeNoMatch,
        ParseInputType,
    )

    assert ParseInputType("Begin") == InputTypeNoDot
    assert ParseInputType("sql.DB") == InputTypeOneDot
    assert ParseInputType("sql.DB.Begin") == InputTypeTwoDots
    assert ParseInputType("error handling") == InputTypeMultiWord
    assert ParseInputType("a.b/c.d") == InputTypeNoMatch


def test_search_query_gen_constants_expose_search_sql() -> None:
    import internal.postgres.search as ps  # the subpackage

    assert isinstance(ps.querySearchSymbol, str)
    assert "symbol_search_documents" in ps.querySearchSymbol
    assert "symbol_search_documents" in ps.querySearchMultiWordExact


# ---- internal.postgres.requeue --------------------------------------------


def test_UpdateModuleVersionStatesWithStatus_calls_exec_with_correct_args() -> None:
    from internal.postgres.requeue import UpdateModuleVersionStatesWithStatus

    captured: list = []

    class _DB:
        class _Inner:
            def Exec(self, ctx, query, *args):
                captured.append((query, args))
        db = _Inner()

    err = UpdateModuleVersionStatesWithStatus(_DB(), None, 200, "v1.0.0")
    assert err is None
    assert captured, "Exec should be called"
    query, args = captured[0]
    assert "UPDATE module_version_states" in query
    assert args[0] == "v1.0.0"
    assert args[2] == 200


# ---- internal.testing.fakedatasource --------------------------------------


def test_fakedatasource_InsertModule_and_GetUnitMeta_round_trip() -> None:
    from internal.testing import sample
    from internal.testing.fakedatasource import New

    ds = New()
    m = sample.DefaultModule()
    ok, err = ds.InsertModule(None, m, None)
    assert err is None
    assert ok is True

    um, err = ds.GetUnitMeta(None, sample.PackagePath, sample.ModulePath, sample.VersionString)
    assert err is None
    assert um is not None
    assert um.Path == sample.PackagePath


def test_fakedatasource_Search_returns_empty_when_no_terms_match() -> None:
    from internal.testing import sample
    from internal.testing.fakedatasource import New

    ds = New()
    m = sample.DefaultModule()
    ds.InsertModule(None, m, None)
    results, err = ds.Search(None, "zzz_definitely_not_matching", None)
    assert err is None
    assert results == []


# ---- internal.fetchdatasource ---------------------------------------------


def test_fetchdatasource_Options_New_returns_independent_copy() -> None:
    from internal.fetchdatasource import Options

    opts = Options(Getters=[1, 2], BypassLicenseCheck=True)
    ds = opts.New()
    assert ds.opts.Getters == [1, 2]
    opts.Getters.append(3)
    assert ds.opts.Getters == [1, 2], "FetchDataSource must own a copy"


# ---- internal.postgres.versionstate ---------------------------------------


def test_LatestIndexTimestamp_returns_none_when_db_missing() -> None:
    from internal.postgres.versionstate import LatestIndexTimestamp

    ts, err = LatestIndexTimestamp(object(), None)
    assert ts is None
    assert err is None


# ---- internal.postgres.unit -----------------------------------------------


def test_postgres_GetModulePackages_returns_empty_without_db() -> None:
    from internal.postgres.unit import GetModulePackages

    rows, err = GetModulePackages(object(), None, "example.com/m", "v1.0.0")
    assert rows == []
    assert err is None
