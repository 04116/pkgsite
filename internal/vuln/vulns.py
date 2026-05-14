"""Python port of internal/vuln/vulns.go.

Provides ``Vuln``, ``VulnsForPackage``, ``AffectedComponent`` and
``AffectedComponents``.
"""
from __future__ import annotations

import dataclasses
from typing import Any, List, Tuple

from internal import stdlib as _stdlib
from internal import version as _vers
from internal.osv.osv import (
    Entry,
    GoCmdModulePath,
    GoStdModulePath,
    Range,
    RangeTypeSemver,
)
from internal.vuln.client import Client, PackageRequest


@dataclasses.dataclass
class Vuln:
    ID: str = ""
    Details: str = ""


@dataclasses.dataclass
class AffectedComponent:
    Path: str = ""
    Versions: str = ""
    CustomVersions: str = ""
    ExportedSymbols: List[str] = dataclasses.field(default_factory=list)
    UnexportedSymbols: List[str] = dataclasses.field(default_factory=list)


def VulnsForPackage(ctx: Any, module_path: str, version: str,
                    package_path: str, vc: Client) -> List[Vuln]:
    if vc is None:
        return []
    if module_path == _stdlib.ModulePath:
        if _vers.IsPseudo(version):
            return []
        if package_path.startswith("cmd/"):
            module_path = GoCmdModulePath
        else:
            module_path = GoStdModulePath
    entries, err = vc.ByPackage(ctx, PackageRequest(
        Module=module_path, Package=package_path, Version=version,
    ))
    if err is not None:
        return [Vuln(Details=f"could not get vulnerability data: {err}")]
    return _to_vulns(entries)


def _to_vulns(entries: List[Entry]) -> List[Vuln]:
    return [Vuln(ID=e.ID, Details=e.Summary) for e in entries]


def AffectedComponents(e: Entry) -> Tuple[List[AffectedComponent], List[AffectedComponent]]:
    pkgs: List[AffectedComponent] = []
    mods_no_pkgs: List[AffectedComponent] = []
    for a in e.Affected:
        vs = _version_string(a.Module.Path, a.Ranges)
        cvs = _version_string(a.Module.Path, a.EcosystemSpecific.CustomRanges)
        if not a.EcosystemSpecific.Packages:
            mods_no_pkgs.append(AffectedComponent(
                Path=a.Module.Path, Versions=vs, CustomVersions=cvs,
            ))
        for p in a.EcosystemSpecific.Packages:
            exported, unexported = _affected_symbols(p.Symbols)
            pkgs.append(AffectedComponent(
                Path=p.Path, Versions=vs, CustomVersions=cvs,
                ExportedSymbols=exported, UnexportedSymbols=unexported,
            ))
    return pkgs, mods_no_pkgs


def _version_string(module_path: str, rs: List[Range]) -> str:
    pairs = _collect_range_pairs(module_path, rs)
    parts: List[str] = []
    for intro, fixed in pairs:
        if intro == "" and fixed == "":
            parts.append("")
        elif intro == "":
            parts.append(f"before {fixed}")
        elif fixed == "":
            parts.append(f"{intro} and later")
        else:
            parts.append(f"from {intro} before {fixed}")
    return ", ".join(parts)


def _collect_range_pairs(module_path: str, rs: List[Range]) -> List[Tuple[str, str]]:
    prefix = "go" if _stdlib.Contains(module_path) else "v"
    out: List[Tuple[str, str]] = []
    intro = ""
    for r in rs:
        is_semver = r.Type == RangeTypeSemver
        for ev in r.Events:
            if ev.Introduced:
                intro = "" if ev.Introduced == "0" else ev.Introduced
                if is_semver and intro:
                    intro = prefix + intro
            if ev.Fixed:
                fixed = ev.Fixed
                if is_semver and fixed:
                    fixed = prefix + fixed
                out.append((intro, fixed))
                intro = ""
    return out


def _affected_symbols(symbols: List[str]) -> Tuple[List[str], List[str]]:
    exported: List[str] = []
    unexported: List[str] = []
    for s in symbols:
        is_exp = all(part and part[0].isupper() for part in s.split(".") if part)
        (exported if is_exp else unexported).append(s)
    return exported, unexported
