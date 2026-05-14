"""Happy-path tests for the Python port of internal/vuln."""
from __future__ import annotations

import datetime

import pytest

from internal import osv, vuln


def _entry(id_: str, module_path: str, fixed: str = "", aliases=None,
           pkg_path: str = "") -> osv.Entry:
    aff_pkgs = [osv.Package(Path=pkg_path)] if pkg_path else []
    return osv.Entry(
        ID=id_,
        Modified=datetime.datetime(2024, 1, 1, tzinfo=datetime.timezone.utc),
        Aliases=list(aliases or []),
        Summary=f"summary for {id_}",
        Affected=[osv.Affected(
            Module=osv.Module(Path=module_path),
            Ranges=[osv.Range(Type=osv.RangeTypeSemver,
                              Events=[osv.RangeEvent(Introduced="0", Fixed=fixed or "")])],
            EcosystemSpecific=osv.EcosystemSpecific(Packages=aff_pkgs),
        )],
    )


def test_CanonicalGoID_normalizes_GO_prefixed_id_to_uppercase():
    out, ok = vuln.CanonicalGoID("go-2024-0001")
    assert ok and out == "GO-2024-0001"


def test_CanonicalGoID_returns_false_for_non_matching_id():
    out, ok = vuln.CanonicalGoID("CVE-2024-0001")
    assert not ok and out == ""


def test_CanonicalAlias_uppercases_CVE_and_lowercases_GHSA_suffix():
    out, ok = vuln.CanonicalAlias("cve-2024-9999")
    assert ok and out == "CVE-2024-9999"
    out, ok = vuln.CanonicalAlias("GHSA-cfgh-jmpq-rvwx")
    assert ok and out == "GHSA-cfgh-jmpq-rvwx"


def test_NewInMemoryClient_ByID_returns_known_entry():
    e = _entry("GO-2024-0001", "example.com/m", fixed="1.2.0")
    client, err = vuln.NewInMemoryClient([e])
    assert err is None
    got, err = client.ByID(None, "GO-2024-0001")
    assert err is None and got is not None and got.ID == "GO-2024-0001"


def test_NewInMemoryClient_ByID_returns_none_for_missing():
    client, err = vuln.NewInMemoryClient([])
    assert err is None
    got, err = client.ByID(None, "GO-MISSING")
    assert err is None and got is None


def test_NewInMemoryClient_ByAlias_finds_matching_alias():
    e = _entry("GO-2024-0001", "example.com/m", aliases=["CVE-2024-1234"])
    client, err = vuln.NewInMemoryClient([e])
    assert err is None
    got, err = client.ByAlias(None, "CVE-2024-1234")
    assert err is None and got == "GO-2024-0001"


def test_NewInMemoryClient_ByPackage_filters_by_module_and_version():
    e = _entry("GO-2024-0001", "example.com/m", fixed="1.2.0",
               pkg_path="example.com/m/pkg")
    client, err = vuln.NewInMemoryClient([e])
    assert err is None
    entries, err = client.ByPackage(None, vuln.PackageRequest(
        Module="example.com/m", Package="example.com/m/pkg", Version="1.0.0",
    ))
    assert err is None
    assert [x.ID for x in entries] == ["GO-2024-0001"]


def test_NewInMemoryClient_ByPackage_skips_when_version_above_fix():
    e = _entry("GO-2024-0001", "example.com/m", fixed="1.2.0")
    client, err = vuln.NewInMemoryClient([e])
    assert err is None
    entries, err = client.ByPackage(None, vuln.PackageRequest(
        Module="example.com/m", Version="2.0.0",
    ))
    assert err is None and entries == []


def test_AffectedComponents_splits_packages_and_module_only_entries():
    e_pkg = _entry("GO-2024-0001", "example.com/m", fixed="1.2.0",
                   pkg_path="example.com/m/pkg")
    e_mod = _entry("GO-2024-0002", "example.com/n", fixed="2.0.0")
    pkgs, mods = vuln.AffectedComponents(e_pkg)
    assert [p.Path for p in pkgs] == ["example.com/m/pkg"]
    assert mods == []
    pkgs, mods = vuln.AffectedComponents(e_mod)
    assert pkgs == []
    assert [m.Path for m in mods] == ["example.com/n"]


def test_VulnsForPackage_returns_empty_when_client_is_none():
    assert vuln.VulnsForPackage(None, "example.com/m", "1.0.0", "", None) == []


def test_VulnsForPackage_returns_vulns_for_matching_package():
    e = _entry("GO-2024-0001", "example.com/m", fixed="1.2.0",
               pkg_path="example.com/m/pkg")
    client, err = vuln.NewInMemoryClient([e])
    assert err is None
    vs = vuln.VulnsForPackage(None, "example.com/m", "1.0.0",
                               "example.com/m/pkg", client)
    assert [v.ID for v in vs] == ["GO-2024-0001"]
