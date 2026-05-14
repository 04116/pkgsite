"""Happy-path tests for newly ported internal/* top-level files."""
from __future__ import annotations

import internal


# ---- domain.py -----------------------------------------------------------


def test_TopLevelDomains_has_well_known_tlds():
    assert internal.TopLevelDomains["com"] is True
    assert internal.TopLevelDomains["org"] is True
    assert "fake-tld" not in internal.TopLevelDomains


def test_IsGoPkgInPathElement_matches_gopkg_in_prefix():
    assert internal.IsGoPkgInPathElement("gopkg.in") is True
    assert internal.IsGoPkgInPathElement("GOPKG.IN") is True


def test_IsGoPkgInPathElement_matches_dotted_major_version_suffix():
    assert internal.IsGoPkgInPathElement("yaml.v2") is True
    assert internal.IsGoPkgInPathElement("yaml.v0") is True


def test_IsGoPkgInPathElement_returns_false_for_unrelated_strings():
    assert internal.IsGoPkgInPathElement("foo") is False
    assert internal.IsGoPkgInPathElement("yaml.go") is False


# ---- paths.py -----------------------------------------------------------


def test_VCSHostWithThreeElementRepoName_recognises_known_hosts():
    assert internal.VCSHostWithThreeElementRepoName("github.com") is True
    assert internal.VCSHostWithThreeElementRepoName("gitlab.com") is True
    assert internal.VCSHostWithThreeElementRepoName("example.com") is False


def test_CandidateModulePaths_truncates_known_vcs_host_to_three_elements():
    assert internal.CandidateModulePaths("github.com/foo/bar/sub") == [
        "github.com/foo/bar/sub",
        "github.com/foo/bar",
    ]


def test_CandidateModulePaths_returns_none_when_vcs_host_path_too_short():
    assert internal.CandidateModulePaths("github.com/foo") is None


def test_CandidateModulePaths_returns_std_for_stdlib_path():
    assert internal.CandidateModulePaths("encoding/json") == ["std"]


# ---- symbol.py ----------------------------------------------------------


def test_NewSymbolHistory_returns_empty_history():
    sh = internal.NewSymbolHistory()
    assert sh.Versions() == []


def test_SymbolHistory_AddSymbol_records_symbol_at_version():
    sh = internal.NewSymbolHistory()
    sm = internal.SymbolMeta(Name="Foo",
                              Section=internal.SymbolSectionFunctions,
                              Kind=internal.SymbolKindFunction)
    sh.AddSymbol(sm, "v1.0.0", internal.BuildContextLinux)
    assert sh.Versions() == ["v1.0.0"]
    versions_map = sh.SymbolsAtVersion("v1.0.0")
    assert "Foo" in versions_map


def test_SymbolHistory_Versions_returns_versions_in_semver_order():
    sh = internal.NewSymbolHistory()
    sm = internal.SymbolMeta(Name="Foo")
    sh.AddSymbol(sm, "v2.0.0", internal.BuildContextLinux)
    sh.AddSymbol(sm, "v1.0.0", internal.BuildContextLinux)
    assert sh.Versions() == ["v1.0.0", "v2.0.0"]


def test_SymbolHistory_GetSymbol_returns_symbol_for_matching_build():
    sh = internal.NewSymbolHistory()
    sm = internal.SymbolMeta(Name="Foo")
    sh.AddSymbol(sm, "v1.0.0", internal.BuildContextLinux)
    got, err = sh.GetSymbol("Foo", "v1.0.0", internal.BuildContextLinux)
    assert err is None and got == sm


def test_SymbolHistory_GetSymbol_returns_error_for_missing_version():
    sh = internal.NewSymbolHistory()
    _, err = sh.GetSymbol("Foo", "v9.9.9", internal.BuildContextLinux)
    assert err is not None


def test_SymbolBuildContexts_AddBuildContext_expands_all_to_all_known_builds():
    sbc = internal.SymbolBuildContexts()
    sbc.AddBuildContext(internal.BuildContextAll)
    assert sbc.InAll() is True


def test_SymbolBuildContexts_SupportsBuild_returns_true_for_recorded_build():
    sbc = internal.SymbolBuildContexts()
    sbc.AddBuildContext(internal.BuildContextLinux)
    assert sbc.SupportsBuild(internal.BuildContextLinux) is True
    assert sbc.SupportsBuild(internal.BuildContextDarwin) is False


# ---- nonredist.py -------------------------------------------------------


def test_Unit_RemoveNonRedistributableData_clears_readme_and_docs_when_non_redist():
    u = internal.Unit(IsRedistributable=False,
                      Readme=internal.Readme(Filepath="README"),
                      Documentation=[internal.Documentation()])
    u.RemoveNonRedistributableData()
    assert u.Readme is None and u.Documentation is None


def test_Unit_RemoveNonRedistributableData_preserves_redist_unit():
    u = internal.Unit(IsRedistributable=True,
                      Readme=internal.Readme(Filepath="README"))
    u.RemoveNonRedistributableData()
    assert u.Readme is not None


def test_PackageMeta_RemoveNonRedistributableData_clears_synopsis_for_non_redist():
    pm = internal.PackageMeta(IsRedistributable=False, Synopsis="hello")
    pm.RemoveNonRedistributableData()
    assert pm.Synopsis == ""


# ---- latest.py ----------------------------------------------------------


def test_NewLatestModuleVersions_parses_deprecation_comment_above_module_line():
    mod = b"""
// Deprecated: use example.com/m/v2
module example.com/m
""".strip()
    li, err = internal.NewLatestModuleVersions(
        "example.com/m", "v1.0.0", "v1.0.0", "v1.0.0", mod,
    )
    assert err is None and li.Deprecated is True
    assert li.deprecationComment == "use example.com/m/v2"


def test_NewLatestModuleVersions_parses_retract_block_with_range():
    mod = b"""
module example.com/m
retract (
    [v1.0.0, v1.0.9] // bad release
)
""".strip()
    li, err = internal.NewLatestModuleVersions(
        "example.com/m", "v1.0.5", "v1.0.5", "v1.0.5", mod,
    )
    assert err is None
    assert li.IsRetracted("v1.0.5") is True
    assert li.IsRetracted("v1.1.0") is False


def test_LatestModuleVersions_PopulateModuleInfo_writes_latest_and_retraction():
    mod = b"""
// Deprecated: bad
module example.com/m
retract v1.0.0 // do not use
""".strip()
    li, err = internal.NewLatestModuleVersions(
        "example.com/m", "v1.0.0", "v1.0.0", "v1.0.0", mod,
    )
    assert err is None
    mi = internal.ModuleInfo(ModulePath="example.com/m", Version="v1.0.0")
    li.PopulateModuleInfo(mi)
    assert mi.LatestVersion == "v1.0.0"
    assert mi.Deprecated is True and mi.DeprecationComment == "bad"
    assert mi.Retracted is True and mi.RetractionRationale == "do not use"
