"""Python port of internal/frontend/urlinfo/urlinfo.go."""
from __future__ import annotations

import dataclasses
import re
from typing import Optional, Tuple

import internal as _internal
from internal import stdlib as _stdlib
from internal import version as _version


@dataclasses.dataclass
class URLPathInfo:
    FullPath: str = ""
    ModulePath: str = ""
    RequestedVersion: str = ""


class UserError(Exception):
    def __init__(self, user_message: str, err: Optional[BaseException] = None) -> None:
        super().__init__(str(err) if err else user_message)
        self.UserMessage = user_message
        self.err = err

    def Unwrap(self) -> Optional[BaseException]:
        return self.err


def _cut(s: str, sep: str) -> Tuple[str, str, bool]:
    idx = s.find(sep)
    if idx < 0:
        return s, "", False
    return s[:idx], s[idx + len(sep):], True


def ExtractURLPathInfo(urlPath: str) -> URLPathInfo:
    trimmed = urlPath.lstrip("/")
    head, _, _ = _cut(trimmed, "@")
    if _stdlib.Contains(head):
        return _parseStdlibURLPath(urlPath)
    return ParseDetailsURLPath(urlPath)


def ParseDetailsURLPath(urlPath: str) -> URLPathInfo:
    modulePath, rest, found = _cut(urlPath, "@")
    info = URLPathInfo(
        FullPath=modulePath.strip("/"),
        ModulePath=getattr(_internal, "UnknownModulePath", "unknownModulePath"),
        RequestedVersion=getattr(_version, "Latest", "latest"),
    )
    if found:
        endParts = rest.split("/")
        latest_label = getattr(_version, "Latest", "latest")
        if endParts[0] == latest_label:
            raise UserError(
                f"{endParts[0]!r} is not a valid version",
                err=ValueError(f"invalid version: {info.RequestedVersion!r}"),
            )
        info.RequestedVersion = endParts[0]
        suffix = "/".join(endParts[1:])
        if suffix:
            info.ModulePath = info.FullPath
            info.FullPath = info.FullPath + "/" + suffix
    if not IsValidPath(info.FullPath):
        raise UserError(
            f"{info.FullPath!r} is not a valid import path",
            err=ValueError(f"IsValidPath({info.FullPath!r}) is false"),
        )
    return info


def _parseStdlibURLPath(urlPath: str) -> URLPathInfo:
    fullPath, tag, found = _cut(urlPath, "@")
    fullPath = fullPath.strip("/")
    if not IsValidPath(fullPath):
        raise UserError(
            f"{fullPath!r} is not a valid import path",
            err=ValueError(f"IsValidPath({fullPath!r}) is false"),
        )
    info = URLPathInfo(FullPath=fullPath, ModulePath=_stdlib.ModulePath)
    if not found:
        info.RequestedVersion = getattr(_version, "Latest", "latest")
        return info
    tag = tag.rstrip("/")
    try:
        info.RequestedVersion = _stdlib.VersionForTag(tag) or ""
    except BaseException:
        info.RequestedVersion = ""
    if not info.RequestedVersion:
        try:
            from internal import fetch as _fetch
            local = getattr(_fetch, "LocalVersion", "v0.0.0-local")
        except ImportError:
            local = "v0.0.0-local"
        if tag == local:
            info.RequestedVersion = local
            return info
        raise UserError(
            f"{tag!r} is not a valid tag for the standard library",
            err=ValueError(f"invalid Go tag for url: {urlPath!r}"),
        )
    return info


_VALID_IMPORT_ELEMENT = re.compile(
    r"^[A-Za-z0-9~_.\-]+$",
)


def IsValidPath(fullPath: str) -> bool:
    if not fullPath:
        return False
    if not _check_import_path(fullPath):
        return False
    parts = fullPath.split("/")
    if parts[0] == "golang.org":
        if len(parts) < 2:
            return False
        if parts[1] == "dl":
            return True
        if parts[1] == "x":
            return len(parts) >= 3
        return False
    try:
        if _internal.VCSHostWithThreeElementRepoName(parts[0]) and len(parts) < 3:
            return False
    except BaseException:
        pass
    return True


def _check_import_path(path: str) -> bool:
    """Approximation of ``golang.org/x/mod/module.CheckImportPath``."""
    if not path or path.startswith("/") or path.endswith("/"):
        return False
    if "//" in path:
        return False
    for part in path.split("/"):
        if not part:
            return False
        if not _VALID_IMPORT_ELEMENT.match(part):
            return False
        if part.startswith(".") or part.endswith("."):
            return False
    return True


def IsSupportedVersion(fullPath: str, requestedVersion: str) -> bool:
    try:
        in_std = _stdlib.Contains(fullPath)
    except BaseException:
        in_std = False
    supported_branches = getattr(_stdlib, "SupportedBranches", {})
    if in_std and supported_branches.get(requestedVersion):
        return True
    default_branches = getattr(_internal, "DefaultBranches", {})
    if requestedVersion in default_branches:
        return (not in_std) or requestedVersion == "master"
    if requestedVersion == getattr(_version, "Latest", "latest"):
        return True
    return _is_valid_semver(requestedVersion)


_SEMVER_RE = re.compile(r"^v\d+\.\d+\.\d+([-+].+)?$")


def _is_valid_semver(v: str) -> bool:
    return bool(_SEMVER_RE.match(v))


__all__ = [
    "URLPathInfo",
    "UserError",
    "ExtractURLPathInfo",
    "ParseDetailsURLPath",
    "IsValidPath",
    "IsSupportedVersion",
]
