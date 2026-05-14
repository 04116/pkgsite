"""Python port of internal/osv/semver.go.

Provides ``AffectsSemver``, ``CanonicalizeSemver``, ``LatestFixedVersion``
and ``LessSemver`` using the Go-flavoured semver helpers from
``internal.version``.
"""
from __future__ import annotations

from typing import List

from internal.osv.osv import Range, RangeTypeSemver
from internal.version.version import _semver_compare


def AffectsSemver(ranges: List[Range], v: str) -> bool:
    if not ranges:
        return True
    semver_present = False
    for r in ranges:
        if r.Type != RangeTypeSemver:
            continue
        semver_present = True
        if _contains_semver(r, v):
            return True
    return not semver_present


def _contains_semver(ar: Range, v: str) -> bool:
    if ar.Type != RangeTypeSemver:
        return False
    if not ar.Events:
        return True

    cv = CanonicalizeSemver(v)

    def event_key(e):
        v1 = e.Introduced
        if v1 == "0":
            return (0, "")
        if e.Fixed:
            v1 = e.Fixed
        return (1, CanonicalizeSemver(v1))

    sorted_events = sorted(ar.Events, key=event_key)

    affected = False
    for e in sorted_events:
        if not affected and e.Introduced:
            affected = e.Introduced == "0" or _semver_compare(cv, CanonicalizeSemver(e.Introduced)) >= 0
        elif affected and e.Fixed:
            affected = _semver_compare(cv, CanonicalizeSemver(e.Fixed)) < 0
    return affected


def CanonicalizeSemver(s: str) -> str:
    if s.startswith("go"):
        s = s[len("go"):]
    if not s.startswith("v"):
        s = "v" + s
    return s


def LatestFixedVersion(ranges: List[Range]) -> str:
    latest_fixed = ""
    for r in ranges:
        if r.Type != "SEMVER":
            continue
        for e in r.Events:
            if e.Fixed and LessSemver(latest_fixed, e.Fixed):
                latest_fixed = e.Fixed
        for e in r.Events:
            if e.Introduced and e.Introduced != "0" and LessSemver(latest_fixed, e.Introduced):
                latest_fixed = ""
                break
    return latest_fixed


def LessSemver(v1: str, v2: str) -> bool:
    return _semver_compare(CanonicalizeSemver(v1), CanonicalizeSemver(v2)) < 0
