"""Happy-path tests for the testing.sample and testing.pagecheck ports."""
from __future__ import annotations

import pytest


# --- internal.testing.sample -----------------------------------------------


def test_sample_DefaultModule_returns_module_with_root_and_package_units() -> None:
    from internal.testing.sample import DefaultModule, ModulePath, PackagePath

    m = DefaultModule()
    paths = [u.Path for u in m.Units]
    assert ModulePath in paths
    assert PackagePath in paths


def test_sample_DefaultVersionMap_pins_module_path_and_status() -> None:
    from internal.testing.sample import DefaultVersionMap, ModulePath, VersionString

    vm = DefaultVersionMap()
    assert vm.ModulePath == ModulePath
    assert vm.ResolvedVersion == VersionString
    assert vm.Status == 200


def test_sample_LicenseMetadata_and_Licenses_carry_MIT_with_filepath() -> None:
    from internal.testing.sample import (
        LicenseFilePath, LicenseMetadata, LicenseType, Licenses,
    )

    meta_list = LicenseMetadata()
    assert meta_list[0].Types == [LicenseType]
    assert meta_list[0].FilePath == LicenseFilePath
    lic_list = Licenses()
    assert lic_list[0].Contents == b"Lorem Ipsum"


def test_sample_Module_with_explicit_suffix_includes_subpackage_unit() -> None:
    from internal.testing.sample import Module

    m = Module("github.com/foo/bar", "v1.0.0", "baz")
    paths = sorted(u.Path for u in m.Units)
    assert "github.com/foo/bar" in paths
    assert "github.com/foo/bar/baz" in paths


# --- internal.testing.pagecheck --------------------------------------------


def test_pagecheck_UnitReadme_checker_succeeds_on_matching_html() -> None:
    from internal.testing.htmlcheck import Run
    from internal.testing.pagecheck import UnitReadme

    html = (
        '<div class="UnitReadme">'
        '<div data-test-id="Unit-readmeContent">readme content here</div>'
        "</div>"
    )
    assert Run(html, UnitReadme()) is None


def test_pagecheck_UnitDoc_checker_finds_Overview_text_in_documentation_block() -> None:
    from internal.testing.htmlcheck import Run
    from internal.testing.pagecheck import UnitDoc

    html = '<div class="Documentation"><h2>Overview</h2></div>'
    assert Run(html, UnitDoc()) is None


def test_pagecheck_CanonicalURLPath_checker_matches_data_attribute() -> None:
    from internal.testing.htmlcheck import Run
    from internal.testing.pagecheck import CanonicalURLPath

    html = '<span class="js-canonicalURLPath" data-canonical-url-path="/example.com/m"></span>'
    assert Run(html, CanonicalURLPath("/example.com/m")) is None


# --- internal.postgres.version (read paths) --------------------------------


def test_GetVersionsForPath_returns_empty_when_db_has_no_units() -> None:
    from internal.postgres.version import GetVersionsForPath

    class _NoRowsDB:
        def RunQuery(self, ctx, query, fn, *args):  # pragma: no cover
            return None

    out = GetVersionsForPath(_NoRowsDB(), None, "example.com/m/pkg")
    assert out == []


def test_GetImportedByCount_returns_zero_when_query_raises() -> None:
    from internal.postgres.details import GetImportedByCount

    class _NoRowDB:
        def QueryRow(self, ctx, query, *args):
            raise RuntimeError("boom")

    n = GetImportedByCount(_NoRowDB(), None, "example.com/m/pkg", "example.com/m")
    assert n == 0


def test_GetStdlibPathsWithSuffix_returns_collected_rows() -> None:
    from internal.postgres.stdlib import GetStdlibPathsWithSuffix

    rows = ["encoding/json", "net/http/json"]

    class _Row:
        def __init__(self, p: str) -> None:
            self.path = p

        def scan(self, *_types):
            return (self.path,)

    class _DB:
        def RunQuery(self, ctx, query, fn, *args):
            for p in rows:
                fn(_Row(p))

    out = GetStdlibPathsWithSuffix(_DB(), None, "json")
    assert out == rows
