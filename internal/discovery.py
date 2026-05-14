"""Python port of internal/discovery.go.

Constants, ``SeriesPathForModule``, ``MajorVersionForModule``,
``SeriesPathAndMajorVersion``, ``Suffix``, ``V1Path``, ``ParseModver``,
and the dataclasses (``ModuleInfo``, ``VersionMap``, ``Module``,
``IndexVersion``, ``ModuleVersionState``, ``PackageVersionState``,
``Modver``).
"""
from __future__ import annotations

import dataclasses
import datetime
import re
from typing import List, Optional, Tuple


LatestVersion = "latest"
MainVersion = "main"
MasterVersion = "master"
UnknownModulePath = "unknownModulePath"


DefaultBranches = {
    MainVersion: True,
    MasterVersion: True,
}


# Adapted from golang.org/x/mod/module.SplitPathVersion: returns
# ``(prefix, pathMajor, ok)``.  Special-cases ``gopkg.in/...``.
_GOPKG_IN_PATTERN = re.compile(r"^(gopkg\.in/.+)(\.v\d+)$")
_SLASH_V_PATTERN = re.compile(r"^(.+)(/v\d+)$")


def _split_path_version(module_path: str) -> Tuple[str, str, bool]:
    if not module_path:
        return "", "", False
    if module_path.startswith("gopkg.in/"):
        m = _GOPKG_IN_PATTERN.match(module_path)
        if not m:
            return "", "", False
        return m.group(1), m.group(2), True
    m = _SLASH_V_PATTERN.match(module_path)
    if m:
        suffix = m.group(2)
        n = suffix[2:]  # strip "/v"
        if not n.isdigit() or n == "0" or n == "1" or n.startswith("0"):
            return module_path, "", True
        return m.group(1), suffix, True
    return module_path, "", True


def SeriesPathForModule(module_path: str) -> str:
    series_path, _v, _ok = _split_path_version(module_path)
    return series_path


def MajorVersionForModule(module_path: str) -> str:
    _series, v, _ok = _split_path_version(module_path)
    return v.lstrip("/.")


def SeriesPathAndMajorVersion(module_path: str) -> Tuple[str, int]:
    series_path, v, ok = _split_path_version(module_path)
    if not ok:
        return "", 0
    if v == "":
        return series_path, 1
    try:
        return series_path, int(v[2:])
    except ValueError:
        return "", 0


def Suffix(full_path: str, base_path: str) -> str:
    if full_path.startswith(base_path):
        full_path = full_path[len(base_path):]
    if full_path.startswith("/"):
        full_path = full_path[1:]
    return full_path


def V1Path(full_path: str, module_path: str) -> str:
    from internal import stdlib as _stdlib
    if module_path == _stdlib.ModulePath:
        return full_path
    series = SeriesPathForModule(module_path)
    suffix = Suffix(full_path, module_path)
    if not suffix:
        return series
    if not series:
        return suffix
    return series.rstrip("/") + "/" + suffix


# ---- dataclasses ----------------------------------------------------------


@dataclasses.dataclass
class ModuleInfo:
    ModulePath: str = ""
    Version: str = ""
    CommitTime: Optional[datetime.datetime] = None
    IsRedistributable: bool = False
    HasGoMod: bool = False
    SourceInfo: object = None
    LatestVersion: str = ""
    Deprecated: bool = False
    DeprecationComment: str = ""
    Retracted: bool = False
    RetractionRationale: str = ""

    def SeriesPath(self) -> str:
        return SeriesPathForModule(self.ModulePath)


@dataclasses.dataclass
class VersionMap:
    ModulePath: str = ""
    RequestedVersion: str = ""
    ResolvedVersion: str = ""
    GoModPath: str = ""
    Status: int = 0
    Error: str = ""
    UpdatedAt: Optional[datetime.datetime] = None


@dataclasses.dataclass
class Module:
    ModulePath: str = ""
    Version: str = ""
    CommitTime: Optional[datetime.datetime] = None
    IsRedistributable: bool = False
    HasGoMod: bool = False
    SourceInfo: object = None
    LatestVersion: str = ""
    Deprecated: bool = False
    DeprecationComment: str = ""
    Retracted: bool = False
    RetractionRationale: str = ""
    Licenses: List = dataclasses.field(default_factory=list)
    Units: List = dataclasses.field(default_factory=list)

    def Packages(self) -> List:
        return [u for u in self.Units if hasattr(u, "IsPackage") and u.IsPackage()]

    def SeriesPath(self) -> str:
        return SeriesPathForModule(self.ModulePath)


@dataclasses.dataclass
class IndexVersion:
    Path: str = ""
    Version: str = ""
    Timestamp: Optional[datetime.datetime] = None


@dataclasses.dataclass
class ModuleVersionState:
    ModulePath: str = ""
    Version: str = ""
    IndexTimestamp: Optional[datetime.datetime] = None
    CreatedAt: Optional[datetime.datetime] = None
    Status: int = 0
    Error: str = ""
    TryCount: int = 0
    LastProcessedAt: Optional[datetime.datetime] = None
    NextProcessedAfter: Optional[datetime.datetime] = None
    AppVersion: str = ""
    HasGoMod: bool = False
    GoModPath: str = ""
    NumPackages: Optional[int] = None


@dataclasses.dataclass
class PackageVersionState:
    PackagePath: str = ""
    ModulePath: str = ""
    Version: str = ""
    Status: int = 0
    Error: str = ""


@dataclasses.dataclass
class Modver:
    Path: str = ""
    Version: str = ""

    def String(self) -> str:
        return f"{self.Path}@{self.Version}"


def String(mv: Modver) -> str:
    return mv.String()


def ParseModver(s: str) -> Tuple[Modver, Optional[BaseException]]:
    parts = s.split("@")
    if len(parts) != 2:
        return Modver(), RuntimeError("should be module@version")
    return Modver(Path=parts[0], Version=parts[1]), None


def Packages(m: Module) -> List:
    return m.Packages()


def SeriesPath(m: ModuleInfo) -> str:
    return m.SeriesPath()
