"""Python port of internal/frontend/breadcrumb.go."""
from __future__ import annotations

import dataclasses
import os.path
from typing import Any, List

from internal import stdlib as _stdlib
from internal import version as _version
from internal.frontend.versions import LinkVersion


@dataclasses.dataclass
class link:
    Href: str = ""
    Body: str = ""


@dataclasses.dataclass
class breadcrumb:
    Links: List[link] = dataclasses.field(default_factory=list)
    Current: str = ""
    CopyData: str = ""


def displayBreadcrumb(um: Any, requestedVersion: str) -> breadcrumb:
    bc = breadcrumbPath(
        getattr(um, "Path", ""),
        getattr(um, "ModulePath", ""),
        requestedVersion,
    )
    if (
        getattr(um, "ModulePath", "") == _stdlib.ModulePath
        and getattr(um, "Path", "") != _stdlib.ModulePath
    ):
        bc.Links = [link("/std", "Standard library")] + bc.Links
    bc.Links = [link("/", "Discover Packages")] + bc.Links
    return bc


def breadcrumbPath(pkgPath: str, modPath: str, requestedVersion: str) -> breadcrumb:
    if pkgPath == _stdlib.ModulePath:
        return breadcrumb(Current="Standard library")
    minLen = len(modPath) - 1
    if modPath == _stdlib.ModulePath:
        minLen = 1
    dirs: List[str] = []
    cur = pkgPath
    while len(cur) > minLen:
        parent = os.path.dirname(cur)
        if len(parent) >= len(cur):
            break
        dirs.append(cur)
        cur = parent
    if not dirs:
        return breadcrumb(Current=pkgPath, CopyData=pkgPath)
    d = dirs[0]
    if len(dirs) > 1:
        d = os.path.basename(d)
    b = breadcrumb(Current=d, CopyData=pkgPath)
    b.Links = [link() for _ in range(len(dirs) - 1)]
    for i in range(1, len(dirs)):
        href = "/" + dirs[i]
        if requestedVersion != getattr(_version, "Latest", "latest"):
            href += "@" + LinkVersion(modPath, requestedVersion, requestedVersion)
        el = dirs[i]
        if i != len(dirs) - 1:
            el = os.path.basename(el)
        b.Links[len(b.Links) - i] = link(href, el)
    return b


__all__ = ["link", "breadcrumb", "displayBreadcrumb", "breadcrumbPath"]
