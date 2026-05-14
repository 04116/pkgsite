"""Python port of internal/frontend/versions/versions.go.

Pure-logic helpers for the versions tab: rendering, link construction,
and pseudo-version formatting.
"""
from __future__ import annotations

import dataclasses
import datetime
import logging
import re
import unicodedata
from typing import Any, List, Optional

from internal import version as _version
from internal import stdlib as _stdlib

try:
    # Optional, may not exist if the fetch package is partially ported.
    from internal import fetch as _fetch  # type: ignore
    _LocalVersion = getattr(_fetch, "LocalVersion", "v0.0.0-local")
except ImportError:  # pragma: no cover
    _LocalVersion = "v0.0.0-local"


_log = logging.getLogger("pkgsite.frontend.versions")


@dataclasses.dataclass
class Symbol:
    """Placeholder Symbol record used for versions-tab rendering."""
    Name: str = ""
    Synopsis: str = ""
    Link: str = ""
    New: bool = False
    Section: str = ""
    Kind: str = ""
    Children: Optional[List["Symbol"]] = None


@dataclasses.dataclass
class VersionListKey:
    ModulePath: str = ""
    Major: str = ""
    Incompatible: bool = False

    def __hash__(self) -> int:
        return hash((self.ModulePath, self.Major, self.Incompatible))


@dataclasses.dataclass
class VersionSummary:
    CommitTime: str = ""
    Link: str = ""
    Version: str = ""
    Retracted: bool = False
    RetractionRationale: str = ""
    IsMinor: bool = False
    Symbols: List[List[Symbol]] = dataclasses.field(default_factory=list)
    Vulns: List[Any] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class VersionList:
    VersionListKey: VersionListKey = dataclasses.field(default_factory=VersionListKey)
    Deprecated: bool = False
    DeprecationComment: str = ""
    Versions: List[VersionSummary] = dataclasses.field(default_factory=list)

    @property
    def ModulePath(self) -> str:
        return self.VersionListKey.ModulePath

    @property
    def Major(self) -> str:
        return self.VersionListKey.Major

    @property
    def Incompatible(self) -> bool:
        return self.VersionListKey.Incompatible


@dataclasses.dataclass
class VersionsDetails:
    ThisModule: List[VersionList] = dataclasses.field(default_factory=list)
    IncompatibleModules: List[VersionList] = dataclasses.field(default_factory=list)
    OtherModules: List[str] = dataclasses.field(default_factory=list)


def FetchVersionsDetails(ctx: Any, ds: Any, um: Any, vc: Any = None) -> VersionsDetails:
    """Build a :class:`VersionsDetails` for the versions tab.

    Mirrors the Go ``FetchVersionsDetails``. When ``ds`` is a real
    PostgresDB-style backend we call ``GetVersionsForPath``; otherwise we
    fall back to listing module versions from the proxy
    (``ds.proxy_client``), which is enough to populate the versions tab
    for the live Python frontend.
    """
    versions: List[Any] = []
    if hasattr(ds, "GetVersionsForPath"):
        try:
            versions = list(ds.GetVersionsForPath(ctx, um.Path) or [])
        except BaseException as e:
            _log.warning("FetchVersionsDetails: GetVersionsForPath: %s", e)
    if not versions:
        proxy = getattr(ds, "proxy_client", None) or getattr(ds, "ProxyClient", None)
        if proxy is not None and hasattr(proxy, "Versions"):
            try:
                vs, err = proxy.Versions(ctx, um.ModulePath)
            except BaseException as e:
                _log.warning("FetchVersionsDetails: proxy.Versions: %s", e)
                vs, err = [], e
            if err is None:
                for v in vs:
                    versions.append(_ModuleInfoLite(
                        ModulePath=um.ModulePath, Version=v, CommitTime=None,
                    ))
    # Reverse-sort by semver.
    versions.sort(key=lambda mi: _sort_key(getattr(mi, "Version", "")), reverse=True)

    def linkify(mi: Any) -> str:
        return ConstructUnitURL(
            getattr(mi, "Path", None) or um.Path,
            getattr(mi, "ModulePath", um.ModulePath),
            LinkVersion(getattr(mi, "ModulePath", um.ModulePath),
                        getattr(mi, "Version", ""),
                        getattr(mi, "Version", "")),
        )

    same: List[VersionSummary] = []
    incompat: List[VersionSummary] = []
    other: List[str] = []
    for mi in versions:
        v = getattr(mi, "Version", "")
        summary = VersionSummary(
            CommitTime=absoluteTime(getattr(mi, "CommitTime", None)),
            Link=linkify(mi),
            Version=v,
            IsMinor=isMinor(v),
        )
        if getattr(mi, "ModulePath", "") == um.ModulePath:
            if _version.IsIncompatible(v) if hasattr(_version, "IsIncompatible") else "+incompatible" in v:
                incompat.append(summary)
            else:
                same.append(summary)
        else:
            other.append(getattr(mi, "ModulePath", ""))

    if not same:
        return VersionsDetails()

    key = VersionListKey(ModulePath=um.ModulePath, Major="v1")
    vl = VersionList(VersionListKey=key, Versions=same)
    vd = VersionsDetails(ThisModule=[vl])
    if incompat:
        incomp_key = VersionListKey(ModulePath=um.ModulePath, Major="v0", Incompatible=True)
        vd.IncompatibleModules = [VersionList(VersionListKey=incomp_key, Versions=incompat)]
    if other:
        vd.OtherModules = sorted(set(other))
    return vd


@dataclasses.dataclass
class _ModuleInfoLite:
    ModulePath: str = ""
    Version: str = ""
    CommitTime: Any = None
    Path: str = ""


def _sort_key(v: str) -> tuple:
    """Best-effort semver-like sort key for the proxy version list."""
    # strip leading "v"
    s = v.lstrip("v")
    parts = re.split(r"[.\-+]", s)
    out = []
    for p in parts:
        if p.isdigit():
            out.append((0, int(p)))
        else:
            out.append((1, p))
    return tuple(out)


def isMinor(v: str) -> bool:
    if _version.IsIncompatible(v):
        return False
    try:
        t = _version.ParseType(v)
    except BaseException:
        return False
    if t in (getattr(_version, "TypePrerelease", "prerelease"),
              getattr(_version, "TypePseudo", "pseudo")):
        return False
    mm = _major_minor(v)
    return v[len(mm):].endswith(".0")


def _major_minor(v: str) -> str:
    # Lightweight implementation of semver.MajorMinor used here.
    s = v
    if s.startswith("v"):
        rest = s[1:]
    else:
        rest = s
    m = re.match(r"^(\d+)\.(\d+)", rest)
    if not m:
        return s
    return "v" + m.group(1) + "." + m.group(2)


def formatVersion(v: str) -> str:
    maxLen = 25
    if len(v) <= maxLen:
        return v
    try:
        vType = _version.ParseType(v)
    except BaseException as e:
        _log.error("formatVersion(%r): error parsing version: %s", v, e)
        return v
    if vType != getattr(_version, "TypePseudo", "pseudo"):
        return v[: maxLen - 3] + "..."
    commit = shorten(pseudoVersionRev(v), 7)
    base = shorten(pseudoVersionBase(v), 15)
    return f"{base}...-{commit}"


def shorten(s: str, maxLen: int) -> str:
    if len(s) > maxLen:
        return s[:maxLen]
    return s


def shortRationale(rationale: str) -> str:
    maxRationaleBytes = 500
    if "\n" in rationale:
        rationale = rationale.split("\n", 1)[0]
    rationale = rationale.strip()
    if rationale == "":
        return ""
    if len(rationale) > maxRationaleBytes:
        return "(rationale omitted: too long)"
    for r in rationale:
        cat = unicodedata.category(r)
        # IsGraphic: letters, marks, numbers, punctuation, symbols, plus space.
        is_graphic = cat[0] in ("L", "M", "N", "P", "S")
        is_space = cat[0] == "Z" or r in (" ", "\t")
        if not is_graphic and not is_space:
            return "(rationale omitted: contains non-printable characters)"
    return rationale


def pseudoVersionBase(v: str) -> str:
    parts = v.split("-")
    if len(parts) != 3:
        mid = "-".join(parts[1:-1])
        parts = [parts[0], mid, parts[-1]]
    p = parts[1].split(".")
    suffix = ".".join(p[:-1]) if p else ""
    return f"{parts[0]}-{suffix}"


def pseudoVersionRev(v: str) -> str:
    if v.endswith("+incompatible"):
        v = v[: -len("+incompatible")]
    j = v.rfind("-")
    return v[j + 1:]


def DisplayVersion(modulePath: str, requestedVersion: str,
                     resolvedVersion: str) -> str:
    if modulePath == _stdlib.ModulePath and resolvedVersion != _LocalVersion:
        supported = getattr(_stdlib, "SupportedBranches", {}).get(requestedVersion, False)
        if supported or (
            resolvedVersion.startswith("v0.0.0") and resolvedVersion != "v0.0.0"
        ):
            commit_parts = resolvedVersion.split("-")
            if len(commit_parts) >= 3:
                commit = commit_parts[2]
                return f"{getattr(_version, 'Master', 'master')} ({commit[:7]})"
        return _goTagForVersion(resolvedVersion)
    return formatVersion(resolvedVersion)


def LinkVersion(modulePath: str, requestedVersion: str,
                  resolvedVersion: str) -> str:
    if modulePath == _stdlib.ModulePath and resolvedVersion != _LocalVersion:
        if resolvedVersion.startswith("go"):
            return resolvedVersion
        if getattr(_stdlib, "SupportedBranches", {}).get(requestedVersion, False):
            return requestedVersion
        return _goTagForVersion(resolvedVersion)
    return resolvedVersion


def _goTagForVersion(v: str) -> str:
    try:
        return _stdlib.TagForVersion(v)
    except BaseException as e:
        _log.error("goTagForVersion(%r): %s", v, e)
        return "unknown"


def absoluteTime(date: Optional[datetime.datetime]) -> str:
    if date is None:
        return "unknown"
    try:
        date_utc = date.astimezone(datetime.timezone.utc) if date.tzinfo else date
    except (OSError, OverflowError, ValueError):
        return "unknown"
    return date_utc.strftime("%b %e, %Y").replace("  ", " ")


def ConstructUnitURL(fullPath: str, modulePath: str,
                       requestedVersion: str) -> str:
    if requestedVersion == getattr(_version, "Latest", "latest"):
        return "/" + fullPath
    v = LinkVersion(modulePath, requestedVersion, requestedVersion)
    if fullPath == modulePath or modulePath == _stdlib.ModulePath:
        return f"/{fullPath}@{v}"
    suffix = fullPath
    prefix = modulePath + "/"
    if suffix.startswith(prefix):
        suffix = suffix[len(prefix):]
    return f"/{modulePath}@{v}/{suffix}"


__all__ = [
    "Symbol",
    "VersionListKey",
    "VersionSummary",
    "VersionList",
    "VersionsDetails",
    "FetchVersionsDetails",
    "isMinor",
    "formatVersion",
    "shorten",
    "shortRationale",
    "pseudoVersionBase",
    "pseudoVersionRev",
    "DisplayVersion",
    "LinkVersion",
    "absoluteTime",
    "ConstructUnitURL",
]
