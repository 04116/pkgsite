"""Happy-path tests for the second batch of ported frontend helpers."""
from __future__ import annotations

import dataclasses

from internal.frontend import header as h
from internal.frontend.imports import (
    ImportsDetails,
    ImportedByDetails,
    classify_imports,
)
from internal.frontend.license import (
    License,
    LicensesDetails,
    LicenseMetadata,
    licenseAnchors,
    transformLicenseMetadata,
    transformLicenses,
)
from internal.frontend.section import Section, Sections, nextPrefixAccount


@dataclasses.dataclass
class _UM:
    Path: str = ""
    ModulePath: str = ""
    Name: str = ""
    Version: str = ""
    Kind: str = ""
    _is_package: bool = False
    _is_command: bool = False
    _is_module: bool = False

    def IsPackage(self) -> bool:
        return self._is_package

    def IsCommand(self) -> bool:
        return self._is_command

    def IsModule(self) -> bool:
        return self._is_module


def test_pageTitle_returns_standard_library_for_std_path():
    um = _UM(Path="std", ModulePath="std")
    assert h.pageTitle(um) == "Standard library"


def test_pageTitle_uses_effective_name_for_command_units():
    um = _UM(Path="example.com/foo", Name="main", _is_command=True)
    assert h.pageTitle(um) == "foo"


def test_pageTitle_uses_package_name_for_package_units():
    um = _UM(Path="example.com/foo/bar", Name="bar", _is_package=True)
    assert h.pageTitle(um) == "bar"


def test_pageTitle_uses_basename_for_module_units():
    um = _UM(Path="example.com/foo", _is_module=True)
    assert h.pageTitle(um) == "foo"


def test_pageType_returns_module_std_for_stdlib():
    assert h.pageType(_UM(Path="std")) == h.pageTypeModuleStd


def test_pageType_returns_package_for_package_units():
    um = _UM(Path="example.com/foo", _is_package=True)
    assert h.pageType(um) == h.pageTypePackage


def test_pageLabels_returns_none_for_std_root():
    assert h.pageLabels(_UM(Path="std")) is None


def test_pageLabels_marks_package_and_module_combo():
    um = _UM(Path="example.com/foo", _is_package=True, _is_module=True)
    assert h.pageTypePackage in h.pageLabels(um)
    assert h.pageTypeModule in h.pageLabels(um)


def test_effectiveName_returns_name_when_not_main():
    assert h.effectiveName("example.com/foo", "foo") == "foo"


def test_effectiveName_extracts_directory_name_for_main_packages():
    assert h.effectiveName("example.com/cmd/tool", "main") == "tool"


def test_effectiveName_strips_v1_suffix_for_main_packages():
    assert h.effectiveName("example.com/cmd/tool/v1", "main") == "tool"


def test_nextPrefixAccount_returns_account_then_repo_then_empty():
    p = nextPrefixAccount("github.com/google/go-cmp/cmp", "")
    assert p == "github.com/google/"
    p2 = nextPrefixAccount("github.com/google/go-cmp/cmp", "github.com/google/")
    assert p2 == "github.com/google/go-cmp/"
    assert nextPrefixAccount("example.com/foo", "example.com/foo") == ""


def test_Sections_groups_lines_by_account_prefix():
    lines = sorted([
        "github.com/google/go-cmp/cmp",
        "github.com/google/go-cmp",
        "github.com/google/go-yaml/yaml",
    ])
    sections = Sections(lines, nextPrefixAccount)
    assert isinstance(sections, list) and sections
    assert sections[0].Prefix == "github.com/google/"


def test_classify_imports_buckets_imports_by_destination():
    ext, internal_imps, std = classify_imports(
        ["fmt", "example.com/m/sub", "github.com/x/y"],
        "example.com/m",
    )
    assert std == ["fmt"]
    assert internal_imps == ["example.com/m/sub"]
    assert ext == ["github.com/x/y"]


def test_ImportsDetails_defaults_to_empty_lists():
    d = ImportsDetails()
    assert d.ExternalImports == [] and d.InternalImports == [] and d.StdLib == []


def test_ImportedByDetails_initialises_with_zero_total():
    d = ImportedByDetails()
    assert d.Total == 0 and d.ImportedBy == []


def test_licenseAnchors_returns_lic_prefixed_identifiers_in_original_order():
    anchors = licenseAnchors(["B", "A", "C"])
    # Sorted order is A, B, C → indices 1, 0, 2 → "lic-1", "lic-0", "lic-2".
    assert anchors == ["lic-1", "lic-0", "lic-2"]


@dataclasses.dataclass
class _LicenseStub:
    FilePath: str = ""
    Contents: bytes = b""
    Types: list = dataclasses.field(default_factory=list)


def test_transformLicenses_assigns_anchors_and_strips_carriage_returns():
    raw = [_LicenseStub(FilePath="LICENSE", Contents=b"line1\r\nline2")]
    out = transformLicenses("example.com/m", "v1.0.0", raw)
    assert len(out) == 1
    assert out[0].Anchor == "lic-0"
    assert b"\r" not in out[0].License.Contents


def test_transformLicenseMetadata_emits_one_record_per_license_type():
    raw = [_LicenseStub(FilePath="LICENSE", Types=["MIT", "Apache-2.0"])]
    out = transformLicenseMetadata(raw)
    assert [m.Type for m in out] == ["MIT", "Apache-2.0"]
    assert all(m.Anchor == "lic-0" for m in out)
