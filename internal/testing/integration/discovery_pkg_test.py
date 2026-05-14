"""Happy-path tests for the Python port of internal/discovery.go."""
from __future__ import annotations

import internal


def test_SeriesPathForModule_strips_slash_v_suffix():
    assert internal.SeriesPathForModule("example.com/m/v3") == "example.com/m"


def test_SeriesPathForModule_preserves_unversioned_modules():
    assert internal.SeriesPathForModule("example.com/m") == "example.com/m"


def test_SeriesPathForModule_handles_gopkg_in_form():
    assert internal.SeriesPathForModule("gopkg.in/yaml.v2") == "gopkg.in/yaml"


def test_SeriesPathAndMajorVersion_returns_path_and_int_for_versioned_module():
    series, major = internal.SeriesPathAndMajorVersion("example.com/m/v3")
    assert series == "example.com/m" and major == 3


def test_SeriesPathAndMajorVersion_returns_one_for_unversioned_module():
    series, major = internal.SeriesPathAndMajorVersion("example.com/m")
    assert series == "example.com/m" and major == 1


def test_MajorVersionForModule_returns_vN_or_empty():
    assert internal.MajorVersionForModule("example.com/m/v3") == "v3"
    assert internal.MajorVersionForModule("example.com/m") == ""
    assert internal.MajorVersionForModule("gopkg.in/yaml.v2") == "v2"


def test_Suffix_strips_basepath_prefix_and_leading_slash():
    assert internal.Suffix("foo/bar/baz", "foo/bar") == "baz"
    assert internal.Suffix("foo/bar", "foo/bar") == ""
    assert internal.Suffix("foo/bar/baz", "foo") == "bar/baz"


def test_V1Path_uses_series_path_for_non_stdlib_module():
    assert internal.V1Path("example.com/m/v3/pkg", "example.com/m/v3") == "example.com/m/pkg"


def test_V1Path_returns_fullpath_for_stdlib_module():
    assert internal.V1Path("encoding/json", "std") == "encoding/json"


def test_ParseModver_parses_module_at_version_string():
    mv, err = internal.ParseModver("example.com/m@v1.2.3")
    assert err is None
    assert mv.Path == "example.com/m" and mv.Version == "v1.2.3"
    assert mv.String() == "example.com/m@v1.2.3"


def test_ParseModver_rejects_strings_missing_at_separator():
    _mv, err = internal.ParseModver("example.com/m")
    assert err is not None


def test_DefaultBranches_contains_main_and_master():
    assert internal.DefaultBranches["main"] is True
    assert internal.DefaultBranches["master"] is True


def test_ModuleInfo_SeriesPath_uses_SeriesPathForModule():
    mi = internal.ModuleInfo(ModulePath="example.com/m/v2")
    assert mi.SeriesPath() == "example.com/m"


def test_Module_Packages_filters_to_units_that_are_packages():
    class _Unit:
        def __init__(self, is_pkg):
            self._p = is_pkg

        def IsPackage(self):
            return self._p

    mod = internal.Module(Units=[_Unit(True), _Unit(False), _Unit(True)])
    assert len(mod.Packages()) == 2
