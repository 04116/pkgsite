"""Happy-path tests for the small frontend helper ports."""
from __future__ import annotations

from internal.frontend import breadcrumb as bc
from internal.frontend import links
from internal.frontend.page import BasePage, ErrorPage
from internal.frontend.versions import (
    ConstructUnitURL,
    DisplayVersion,
    LinkVersion,
    VersionList,
    VersionListKey,
    VersionsDetails,
    VersionSummary,
    absoluteTime,
    formatVersion,
    isMinor,
    pseudoVersionBase,
    pseudoVersionRev,
    shortRationale,
    shorten,
)


def test_BasePage_defaults_to_empty_strings_and_false_flags():
    p = BasePage()
    assert p.HTMLTitle == "" and p.Query == "" and p.DevMode is False


def test_ErrorPage_carries_template_name_and_message_data():
    e = ErrorPage(TemplateName="fetch-message", MessageData={"path": "x"})
    assert e.TemplateName == "fetch-message"
    assert e.MessageData == {"path": "x"}


def test_versions_dataclasses_initialise_with_default_empty_collections():
    d = VersionsDetails()
    assert d.ThisModule == [] and d.IncompatibleModules == []
    vl = VersionList(VersionListKey("example.com/m", "v1", False))
    assert vl.ModulePath == "example.com/m" and vl.Major == "v1"
    s = VersionSummary(Version="v1.0.0", Link="/example.com/m@v1.0.0")
    assert s.Symbols == [] and s.Vulns == []


def test_shorten_truncates_string_to_maximum_length():
    assert shorten("abcdef", 3) == "abc"
    assert shorten("abc", 10) == "abc"


def test_shortRationale_returns_first_line_only_when_multiline():
    assert shortRationale("first\nsecond") == "first"
    assert shortRationale("") == ""


def test_shortRationale_replaces_long_text_with_canonical_message():
    long_rationale = "x" * 600
    assert shortRationale(long_rationale) == "(rationale omitted: too long)"


def test_shortRationale_replaces_non_printable_input_with_canonical_message():
    assert shortRationale("ok\x00bad") == (
        "(rationale omitted: contains non-printable characters)"
    )


def test_formatVersion_returns_input_unchanged_when_below_max_length():
    assert formatVersion("v1.2.3") == "v1.2.3"


def test_formatVersion_truncates_long_release_versions_with_ellipsis():
    out = formatVersion("v1.2.3-prerelease.alpha.beta.gamma")
    assert out.endswith("...") and len(out) == 25


def test_pseudoVersionRev_extracts_commit_segment():
    assert pseudoVersionRev("v0.0.0-20191109021931-daa7c04131f5") == "daa7c04131f5"


def test_pseudoVersionBase_strips_timestamp_segment():
    assert pseudoVersionBase("v0.0.0-20191109021931-daa7c04131f5").startswith("v0.0.0-")


def test_isMinor_returns_true_only_for_release_versions_with_zero_patch():
    assert isMinor("v1.2.0") is True
    assert isMinor("v1.2.3") is False


def test_LinkVersion_returns_resolved_version_for_non_stdlib_modules():
    assert LinkVersion("example.com/m", "v1.0.0", "v1.0.0") == "v1.0.0"


def test_DisplayVersion_returns_resolved_version_for_non_stdlib_modules():
    assert DisplayVersion("example.com/m", "v1.0.0", "v1.0.0") == "v1.0.0"


def test_ConstructUnitURL_returns_versionless_path_for_latest():
    assert ConstructUnitURL("a/b", "a/b", "latest") == "/a/b"


def test_ConstructUnitURL_appends_version_for_pinned_request():
    assert ConstructUnitURL("a/b", "a/b", "v1.0.0") == "/a/b@v1.0.0"


def test_ConstructUnitURL_strips_module_prefix_for_subpackages():
    assert ConstructUnitURL("a/b/sub", "a/b", "v1.0.0") == "/a/b@v1.0.0/sub"


def test_breadcrumbPath_builds_links_from_module_to_pkg_path():
    b = bc.breadcrumbPath("example.com/m/foo/bar", "example.com/m", "v1.0.0")
    assert b.Current == "bar"
    assert b.CopyData == "example.com/m/foo/bar"
    assert [(l.Href, l.Body) for l in b.Links] == [
        ("/example.com/m@v1.0.0", "example.com/m"),
        ("/example.com/m/foo@v1.0.0", "foo"),
    ]


def test_breadcrumbPath_returns_standard_library_label_for_std_root():
    b = bc.breadcrumbPath("std", "std", "latest")
    assert b.Current == "Standard library"


def test_displayBreadcrumb_prepends_discover_packages_link():
    class _UM:
        Path = "example.com/m/foo"
        ModulePath = "example.com/m"
    b = bc.displayBreadcrumb(_UM(), "v1.0.0")
    assert b.Links[0].Body == "Discover Packages"


def test_isPrivateModulePath_matches_explicit_prefix_pattern():
    assert links.isPrivateModulePath(
        "corp.example.com/x", "corp.example.com/...", "",
    ) is True
    assert links.isPrivateModulePath(
        "github.com/foo/bar", "corp.example.com/...", "",
    ) is False


def test_externalLinkGenerators_returns_empty_strings_when_godoc_mode():
    empty1, empty2 = links.externalLinkGenerators(None, None, object(), True, False)
    assert empty1() == "" and empty2() == ""
