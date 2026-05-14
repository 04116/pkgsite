"""Happy-path tests for the Python port of internal/licenses."""
from __future__ import annotations

import os
import tempfile

from internal import licenses


def test_Redistributable_returns_true_for_single_known_license():
    assert licenses.Redistributable(["MIT"]) is True


def test_Redistributable_returns_true_for_multiple_known_licenses():
    assert licenses.Redistributable(["MIT", "Apache-2.0"]) is True


def test_Redistributable_returns_false_when_any_type_is_unknown():
    assert licenses.Redistributable(["MIT", "Proprietary"]) is False


def test_Redistributable_returns_false_for_empty_list():
    assert licenses.Redistributable([]) is False


def test_Redistributable_skips_ignorable_types_but_requires_one_real_license():
    assert licenses.Redistributable(["CC-Notice"]) is False
    assert licenses.Redistributable(["CC-Notice", "MIT"]) is True


def test_isVendoredFile_returns_true_for_files_inside_vendored_subdir():
    assert licenses.isVendoredFile("vendor/foo/LICENSE") is True
    assert licenses.isVendoredFile("a/b/vendor/x/LICENSE") is True


def test_isVendoredFile_returns_false_for_root_vendor_LICENSE():
    assert licenses.isVendoredFile("vendor/LICENSE") is False
    assert licenses.isVendoredFile("LICENSE") is False


def test_AcceptedLicenses_returns_sorted_unique_entries_with_links():
    out = licenses.AcceptedLicenses()
    names = [x.Name for x in out]
    assert names == sorted(set(names))
    mit = [x for x in out if x.Name == "MIT"][0]
    assert mit.URL == "https://opensource.org/licenses/MIT"


def test_AcceptedLicenses_uses_spdx_link_for_non_OSI_license():
    out = {x.Name: x.URL for x in licenses.AcceptedLicenses()}
    assert out["JSON"].startswith("https://spdx.org/licenses/JSON")


def test_AcceptedLicenses_uses_override_for_HPND():
    out = {x.Name: x.URL for x in licenses.AcceptedLicenses()}
    assert out["HPND"] == "https://opensource.org/license/historical-php"


def test_License_RemoveNonRedistributableData_clears_unknown_license_contents():
    lic = licenses.License(
        Metadata=licenses.Metadata(Types=["Proprietary"], FilePath="LICENSE"),
        Contents=b"some contents",
    )
    lic.RemoveNonRedistributableData()
    assert lic.Contents == b""


def test_License_RemoveNonRedistributableData_keeps_redistributable_contents():
    lic = licenses.License(
        Metadata=licenses.Metadata(Types=["MIT"], FilePath="LICENSE"),
        Contents=b"some contents",
    )
    lic.RemoveNonRedistributableData()
    assert lic.Contents == b"some contents"


def test_NewDetectorFS_collects_root_license_files_in_module_directory():
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "LICENSE"), "wb") as fh:
            fh.write(b"MIT license text")
        with open(os.path.join(d, "README"), "wb") as fh:
            fh.write(b"")
        det = licenses.NewDetectorFS("example.com/m", "v1.0.0", d, None)
        paths = det._paths(licenses.RootFiles)
    assert paths == ["LICENSE"]


def test_NewDetectorFS_skips_files_listed_in_ignoreFiles():
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "COPYING"), "wb") as fh:
            fh.write(b"")
        det = licenses.NewDetectorFS("gioui.org", "v1.0.0", d, None)
        paths = det._paths(licenses.RootFiles)
    assert paths == []
