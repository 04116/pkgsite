"""Python port of internal/stdlib/stdlib.go.

Pure helpers for translating between Go release tags ("go1.13.4",
"go1.16beta1") and semantic versions ("v1.13.4", "v1.16.0-beta.1"), plus
``Contains``, ``Directory``, ``MajorVersionForVersion``, the
``SupportedBranches`` set, and constants.

The git/zip-walking helpers (``Versions``, ``ZipInfo``,
``ContentDir``, ``ResolveSupportedBranches``, ``SetGoRepoPath``, ...)
require a local clone of the Go repository and therefore raise
``NotImplementedError``.
"""
from __future__ import annotations

import datetime
import re
from typing import Any, Dict, Optional, Set, Tuple

from internal import version as _version


ModulePath = "std"

GoRepoURL = "https://go.googlesource.com/go"
GoSourceRepoURL = "https://cs.opensource.google/go/go"
GitHubRepo = "github.com/golang/go"

EstimatedZipSize = 16 * 1024 * 1024
pseudoHashLen = 12

TestCommitTime = datetime.datetime(2019, 9, 4, 1, 2, 3, tzinfo=datetime.timezone.utc)
TestMasterVersion = "v0.0.0-20190904010203-89fb59e2e920"


SupportedBranches: Dict[str, bool] = {_version.Master: True}


_tag_re = re.compile(r"^go(\d+\.\d+)(\.\d+|)((beta|rc)(\d+))?$")


def Contains(path: str) -> bool:
    if "/" in path:
        path = path.split("/", 1)[0]
    return "." not in path


def Directory(v: str) -> str:
    if (_version_compare(v, "v1.4.0-beta.1") >= 0
            or SupportedBranches.get(v)
            or v.startswith("v0.0.0")):
        return "src"
    return "src/pkg"


def VersionForTag(tag: str) -> str:
    if tag == "go1":
        return "v1.0.0"
    if tag == "go1.0":
        return ""
    if tag == _version.Latest or SupportedBranches.get(tag):
        return tag
    m = _tag_re.match(tag)
    if not m:
        return ""
    v = "v" + m.group(1)
    v += m.group(2) if m.group(2) else ".0"
    if m.group(3):
        v += "-" + m.group(4) + "." + m.group(5)
    return v


def TagForVersion(v: str) -> Tuple[str, Optional[BaseException]]:
    if SupportedBranches.get(v):
        return v, None
    if v.startswith("v0.0.0"):
        return _version.Master, None
    if v == "v1.0.0":
        return "go1", None
    if not _is_valid_semver(v):
        from internal import derrors
        return "", RuntimeError(f"{derrors.InvalidArgument}: requested version is not a valid semantic version: {v!r} ")
    canonical = _canonical_semver(v)
    prerelease = _prerelease_part(canonical)
    without_pre = canonical.removesuffix(prerelease)
    major_minor = _major_minor(canonical)
    patch = without_pre.removeprefix(major_minor + ".")
    if patch == "0" and (_version_compare(v, "v1.21.0") < 0 or prerelease):
        without_pre = without_pre.removesuffix(".0")
    go_tag = "go" + without_pre.removeprefix("v")
    if prerelease:
        i = _final_digits_index(prerelease)
        if i >= 1:
            if prerelease[i - 1] != ".":
                from internal import derrors
                return "", RuntimeError(f"{derrors.InvalidArgument}: final digits in a prerelease must follow a period")
            prerelease = prerelease[:i - 1] + prerelease[i:]
        go_tag += prerelease.removeprefix("-")
    return go_tag, None


def MajorVersionForVersion(version_str: str) -> Tuple[str, Optional[BaseException]]:
    tag, err = TagForVersion(version_str)
    if err is not None:
        return "", err
    if tag in ("go1", "master"):
        return "go1", None
    i = tag.find(".")
    if i < 0:
        return "", RuntimeError(f"no '.' in go tag {tag!r}")
    return tag[:i], None


def VersionMatchesHash(v: str, hash_: str) -> bool:
    if not _version.IsPseudo(v):
        return False
    return v[-pseudoHashLen:] == hash_[:pseudoHashLen]


def newPseudoVersion(version_str: str, commit_time: datetime.datetime, hash_: str) -> str:
    return f"{version_str}-{commit_time.strftime('%Y%m%d%H%M%S')}-{hash_[:pseudoHashLen]}"


def _final_digits_index(s: str) -> int:
    i = len(s) - 1
    while i >= 0 and s[i].isdigit():
        i -= 1
    if i == len(s) - 1:
        return -1
    return i + 1


# ---- "git/zip" path: NotImplementedError ----------------------------------


def Versions() -> Tuple[Any, Optional[BaseException]]:
    return None, NotImplementedError("stdlib.Versions requires a local Go repo clone (not ported)")


def ZipInfo(*_args: Any) -> Tuple[str, Optional[BaseException]]:
    return "", NotImplementedError("stdlib.ZipInfo requires a local Go repo clone (not ported)")


def ContentDir(*_args: Any) -> Tuple[Any, str, datetime.datetime, Optional[BaseException]]:
    return None, "", datetime.datetime.now(datetime.timezone.utc), NotImplementedError(
        "stdlib.ContentDir requires a local Go repo clone (not ported)"
    )


def ResolveSupportedBranches() -> Tuple[Dict[str, str], Optional[BaseException]]:
    return {}, NotImplementedError("stdlib.ResolveSupportedBranches requires git refs (not ported)")


def SetGoRepoPath(_path: str) -> Optional[BaseException]:
    return NotImplementedError("stdlib.SetGoRepoPath: git-backed repo not ported")


def WithTestData() -> Any:
    """No-op restore function for parity with Go's defer-style API."""
    return lambda: None


# ---- helpers (semver subset) ----------------------------------------------


def _version_compare(a: str, b: str) -> int:
    return _version.version._semver_compare(a, b)  # type: ignore[attr-defined]


def _is_valid_semver(v: str) -> bool:
    if not v.startswith("v"):
        return False
    rest = v[1:].split("-", 1)[0].split("+", 1)[0]
    parts = rest.split(".")
    if len(parts) > 3:
        return False
    return all(p.isdigit() for p in parts)


def _canonical_semver(v: str) -> str:
    rest = v[1:]
    pre = ""
    if "-" in rest:
        rest, _, pre = rest.partition("-")
        pre = "-" + pre
    parts = rest.split(".")
    while len(parts) < 3:
        parts.append("0")
    return "v" + ".".join(parts[:3]) + pre


def _prerelease_part(canonical: str) -> str:
    if "-" in canonical:
        return "-" + canonical.split("-", 1)[1]
    return ""


def _major_minor(canonical: str) -> str:
    body = canonical.split("-", 1)[0]
    parts = body[1:].split(".")
    return "v" + parts[0] + "." + (parts[1] if len(parts) > 1 else "0")
