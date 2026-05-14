"""Python port of internal/frontend/directory.go."""
from __future__ import annotations

import dataclasses
from typing import Any, List, Optional

import internal as _internal
from internal import stdlib as _stdlib
from internal import version as _version
from internal.frontend.versions import ConstructUnitURL, LinkVersion


@dataclasses.dataclass
class DirectoryInfo:
    Suffix: str = ""
    URL: str = ""
    Synopsis: str = ""
    IsModule: bool = False
    IsInternal: bool = False
    IsCommand: bool = False


@dataclasses.dataclass
class Directory:
    Prefix: str = ""
    Root: Optional[DirectoryInfo] = None
    Subdirectories: List[DirectoryInfo] = dataclasses.field(default_factory=list)


def unitDirectories(directories: List[DirectoryInfo]) -> List[Directory]:
    if not directories:
        return []
    mapped: dict = {}
    for d in directories:
        prefix = d.Suffix.split("/", 1)[0]
        if (d.Suffix.startswith("internal/") or d.Suffix.endswith("/internal")
                or "/internal/" in d.Suffix):
            d.IsInternal = True
        if prefix not in mapped:
            mapped[prefix] = Directory(Prefix=prefix)
        if d.Suffix.startswith(prefix + "/"):
            d.Suffix = d.Suffix[len(prefix) + 1:]
        if prefix == d.Suffix:
            mapped[prefix].Root = d
        else:
            mapped[prefix].Subdirectories.append(d)
    return sorted(mapped.values(), key=lambda x: x.Prefix)


def getNestedModules(ctx: Any, ds: Any, um: Any,
                        sds: List[DirectoryInfo]) -> List[DirectoryInfo]:
    if not hasattr(ds, "GetNestedModules"):
        return []
    nested = list(ds.GetNestedModules(ctx, getattr(um, "ModulePath", "")) or [])
    excluded = {d.Suffix for d in sds}
    series_path_for_module = getattr(_internal, "SeriesPathForModule", None)
    suffix_fn = getattr(_internal, "Suffix", None)
    mods: List[DirectoryInfo] = []
    for m in nested:
        try:
            m_series = m.SeriesPath() if hasattr(m, "SeriesPath") else getattr(m, "ModulePath", "")
        except BaseException:
            m_series = getattr(m, "ModulePath", "")
        um_series = (
            series_path_for_module(getattr(um, "ModulePath", ""))
            if series_path_for_module else getattr(um, "ModulePath", "")
        )
        if m_series == um_series:
            continue
        if not getattr(m, "ModulePath", "").startswith(getattr(um, "Path", "") + "/"):
            continue
        suffix = suffix_fn(m_series, getattr(um, "Path", "")) if suffix_fn else m_series
        if suffix in excluded:
            continue
        mods.append(DirectoryInfo(
            URL=ConstructUnitURL(m.ModulePath, m.ModulePath,
                                  getattr(_version, "Latest", "latest")),
            Suffix=suffix,
            IsModule=True,
        ))
    return mods


def getSubdirectories(um: Any, pkgs: List[Any], requestedVersion: str
                         ) -> List[DirectoryInfo]:
    suffix_fn = getattr(_internal, "Suffix", lambda p, root: p)
    out: List[DirectoryInfo] = []
    for pm in pkgs or []:
        path_ = getattr(pm, "Path", "")
        if getattr(um, "Path", "") == path_:
            continue
        if (getattr(um, "Path", "") == _stdlib.ModulePath
                and path_.startswith("cmd/")):
            continue
        out.append(DirectoryInfo(
            URL=ConstructUnitURL(
                path_, getattr(um, "ModulePath", ""),
                LinkVersion(getattr(um, "ModulePath", ""),
                              requestedVersion, getattr(um, "Version", "")),
            ),
            Suffix=suffix_fn(path_, getattr(um, "Path", "")),
            Synopsis=getattr(pm, "Synopsis", ""),
            IsCommand=getattr(pm, "Name", "") == "main",
        ))
    out.sort(key=lambda d: d.Suffix)
    return out


__all__ = [
    "Directory",
    "DirectoryInfo",
    "unitDirectories",
    "getNestedModules",
    "getSubdirectories",
]
