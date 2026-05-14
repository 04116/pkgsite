"""Python port of internal/frontend/header.go."""
from __future__ import annotations

import datetime
import os.path
import re
from typing import Any, List, Optional

from internal import stdlib as _stdlib


pageTypeModule = "module"
pageTypeDirectory = "directory"
pageTypePackage = "package"
pageTypeCommand = "command"
pageTypeModuleStd = "std"
pageTypeStdlib = "standard library"


_VER_SUFFIX = re.compile(r"/v(\d+)$")


def _split_path_version(p: str) -> str:
    """Strip a trailing major-version suffix from ``p``.

    Mirrors ``golang.org/x/mod/module.SplitPathVersion``: returns the
    path without the trailing ``/vN`` segment.
    """
    m = _VER_SUFFIX.search(p)
    if m:
        return p[: m.start()]
    return p


def pageTitle(um: Any) -> str:
    path_ = getattr(um, "Path", "")
    if path_ == _stdlib.ModulePath:
        return "Standard library"
    if _is_command(um):
        return effectiveName(path_, getattr(um, "Name", ""))
    if _is_package(um):
        return getattr(um, "Name", "")
    if _is_module(um):
        prefix = _split_path_version(path_)
        return os.path.basename(prefix)
    return os.path.basename(path_) + "/"


def pageType(um: Any) -> str:
    path_ = getattr(um, "Path", "")
    if path_ == _stdlib.ModulePath:
        return pageTypeModuleStd
    if _is_command(um):
        return pageTypeCommand
    if _is_package(um):
        return pageTypePackage
    if _is_module(um):
        return pageTypeModule
    return pageTypeDirectory


def pageLabels(um: Any) -> Optional[List[str]]:
    path_ = getattr(um, "Path", "")
    if path_ == _stdlib.ModulePath:
        return None
    types: List[str] = []
    if _is_command(um):
        types.append(pageTypeCommand)
    elif _is_package(um):
        types.append(pageTypePackage)
    if _is_module(um):
        types.append(pageTypeModule)
    if not _is_package(um) and not _is_module(um):
        types.append(pageTypeDirectory)
    try:
        if _stdlib.Contains(path_):
            types.append(pageTypeStdlib)
    except BaseException:
        pass
    return types


def effectiveName(pkgPath: str, pkgName: str) -> str:
    if pkgName != "main":
        return pkgName
    if pkgPath.endswith("/v1"):
        prefix = pkgPath[: -len("/v1")]
    else:
        prefix = _split_path_version(pkgPath)
    return os.path.basename(prefix)


def absoluteTime(date: Optional[datetime.datetime]) -> str:
    if date is None:
        return "unknown"
    try:
        d = date.astimezone(datetime.timezone.utc) if date.tzinfo else date
    except (OSError, OverflowError, ValueError):
        return "unknown"
    return d.strftime("%b %e, %Y").replace("  ", " ")


def _is_package(um: Any) -> bool:
    fn = getattr(um, "IsPackage", None)
    if callable(fn):
        return bool(fn())
    return False


def _is_command(um: Any) -> bool:
    fn = getattr(um, "IsCommand", None)
    if callable(fn):
        return bool(fn())
    return False


def _is_module(um: Any) -> bool:
    fn = getattr(um, "IsModule", None)
    if callable(fn):
        return bool(fn())
    return False


__all__ = [
    "pageTypeModule",
    "pageTypeDirectory",
    "pageTypePackage",
    "pageTypeCommand",
    "pageTypeModuleStd",
    "pageTypeStdlib",
    "pageTitle",
    "pageType",
    "pageLabels",
    "effectiveName",
    "absoluteTime",
]
