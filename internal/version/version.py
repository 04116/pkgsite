"""Python port of internal/version/version.go.

Mirrors the Go API: Type constants, IsPseudo, IsIncompatible, ParseType,
ForSorting, Later, LatestVersion, LatestOf, RemoveIf, plus the Latest /
Main / Master version-name constants.

Depends on a small in-package implementation of the subset of Go's
``golang.org/x/mod/semver`` used here (IsValid, Prerelease, Compare).
"""
from __future__ import annotations

import re
from typing import Callable, List, Optional, Tuple


# Type constants — strings to mirror Go's `type Type string`.
TypeRelease = "release"
TypePrerelease = "prerelease"
TypePseudo = "pseudo"

Latest = "latest"
Main = "main"
Master = "master"


_PSEUDO_VERSION_RE = re.compile(
    r"^v[0-9]+\.(0\.0-|\d+\.\d+-([^+]*\.)?0\.)\d{14}-[A-Za-z0-9]+(\+incompatible)?$"
)


def IsPseudo(v: str) -> bool:
    return v.count("-") >= 2 and bool(_PSEUDO_VERSION_RE.match(v))


def IsIncompatible(v: str) -> bool:
    return v.endswith("+incompatible")


# --- Minimal Go-semver subset -----------------------------------------------

# Go semver: must start with 'v', then SemVer 2.0.0-ish, optional +build.
_GO_SEMVER_RE = re.compile(
    r"^v(?P<major>0|[1-9]\d*)"
    r"(?:\.(?P<minor>0|[1-9]\d*))?"
    r"(?:\.(?P<patch>0|[1-9]\d*))?"
    r"(?:-(?P<pre>[0-9A-Za-z.-]+))?"
    r"(?:\+(?P<build>[0-9A-Za-z.-]+))?$"
)


def _semver_parse(v: str) -> Optional[Tuple[int, int, int, str]]:
    m = _GO_SEMVER_RE.match(v)
    if m is None:
        return None
    major = int(m.group("major"))
    minor = int(m.group("minor")) if m.group("minor") else 0
    patch = int(m.group("patch")) if m.group("patch") else 0
    return major, minor, patch, m.group("pre") or ""


def _semver_is_valid(v: str) -> bool:
    return _semver_parse(v) is not None


def _semver_prerelease(v: str) -> str:
    p = _semver_parse(v)
    if p is None or not p[3]:
        return ""
    return "-" + p[3]


def _compare_pre_ids(a: str, b: str) -> int:
    """Compare two SemVer prerelease identifiers per spec clause 11."""
    a_num = a.isdigit()
    b_num = b.isdigit()
    if a_num and b_num:
        ai, bi = int(a), int(b)
        return (ai > bi) - (ai < bi)
    if a_num:
        return -1
    if b_num:
        return 1
    return (a > b) - (a < b)


def _semver_compare(a: str, b: str) -> int:
    pa, pb = _semver_parse(a), _semver_parse(b)
    if pa is None and pb is None:
        return 0
    if pa is None:
        return -1
    if pb is None:
        return 1
    for x, y in zip(pa[:3], pb[:3]):
        if x != y:
            return (x > y) - (x < y)
    pre_a, pre_b = pa[3], pb[3]
    # No prerelease > prerelease.
    if not pre_a and pre_b:
        return 1
    if pre_a and not pre_b:
        return -1
    if not pre_a and not pre_b:
        return 0
    a_ids = pre_a.split(".")
    b_ids = pre_b.split(".")
    for ai, bi in zip(a_ids, b_ids):
        c = _compare_pre_ids(ai, bi)
        if c != 0:
            return c
    return (len(a_ids) > len(b_ids)) - (len(a_ids) < len(b_ids))


# --- Public API --------------------------------------------------------------


def ParseType(version: str) -> Tuple[str, Optional[BaseException]]:
    if not _semver_is_valid(version):
        return "", ValueError(f"ParseType({version!r}): invalid semver")
    if IsPseudo(version):
        return TypePseudo, None
    if _semver_prerelease(version) != "":
        return TypePrerelease, None
    return TypeRelease, None


def _append_numeric_prefix(dst: bytearray, n: int) -> None:
    n -= 1
    for _ in range(n // 26):
        dst.append(ord("z"))
    rem = n % 26
    if rem > 0:
        dst.append(ord("a") + rem - 1)


def ForSorting(version: str) -> str:
    """Encode ``version`` so byte-string ordering matches SemVer precedence."""
    bts = bytearray()
    prerelease = False
    nondigit = False
    start = 1  # skip 'v'
    last = len(version)

    def add_part(end: int) -> None:
        nonlocal start, nondigit
        if len(bts) > 0:
            bts.append(ord(","))
        if nondigit:
            bts.append(ord("~"))
        else:
            _append_numeric_prefix(bts, end - start)
        bts.extend(version[start:end].encode("ascii"))
        start = end + 1
        nondigit = False

    i = start
    while i < len(version):
        c = version[i]
        if c == ".":
            add_part(i)
        elif c == "-":
            if not prerelease:
                prerelease = True
                add_part(i)
            else:
                nondigit = True
        elif c == "+":
            last = i
            break
        elif not ("0" <= c <= "9"):
            nondigit = True
        i += 1

    if start < last:
        add_part(last)
    if not prerelease:
        bts.append(ord("~"))
    return bts.decode("ascii")


def Later(v1: str, v2: str) -> bool:
    rel1 = _semver_prerelease(v1) == ""
    rel2 = _semver_prerelease(v2) == ""
    if rel1 and rel2:
        return _semver_compare(v1, v2) > 0
    if rel1 != rel2:
        return rel1
    pseudo1 = IsPseudo(v1)
    pseudo2 = IsPseudo(v2)
    if pseudo1 == pseudo2:
        return _semver_compare(v1, v2) > 0
    return not pseudo1


HasGoModFunc = Callable[[str], Tuple[bool, Optional[BaseException]]]


def RemoveIf(s: List[str], f: Callable[[str], bool]) -> List[str]:
    return [x for x in s if not f(x)]


def LatestOf(versions: List[str]) -> str:
    if not versions:
        return ""
    latest = versions[0]
    for v in versions[1:]:
        if Later(v, latest):
            latest = v
    return latest


def LatestVersion(versions: List[str], has_go_mod: HasGoModFunc) -> Tuple[str, Optional[BaseException]]:
    latest = LatestOf(versions)
    if latest == "":
        return "", None
    if not IsIncompatible(latest):
        return latest, None
    latest_compat = LatestOf(RemoveIf(versions, lambda v: IsIncompatible(v) or IsPseudo(v)))
    if latest_compat == "":
        return latest, None
    has, err = has_go_mod(latest_compat)
    if err is not None:
        return "", err
    if has:
        return latest_compat, None
    return latest, None
