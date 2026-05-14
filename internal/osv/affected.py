"""Python port of internal/osv/affected.go.

Adds ``AffectedModulesAndPackages``, ``AffectsStandardLibrary``,
``IsUnreviewed``, and ``HasCustomVersions`` as bound methods on ``Entry``.
"""
from __future__ import annotations

from typing import List

from internal.osv.osv import Entry, GoCmdModulePath, GoStdModulePath
from internal.osv.review_status import ReviewStatusUnreviewed


def AffectedModulesAndPackages(self: Entry) -> List[str]:
    affected: List[str] = []
    for a in self.Affected:
        if a.Module.Path in (GoStdModulePath, GoCmdModulePath):
            for p in a.EcosystemSpecific.Packages:
                affected.append(p.Path)
        else:
            affected.append(a.Module.Path)
    return affected


def AffectsStandardLibrary(self: Entry) -> bool:
    return any(a.Module.Path in (GoStdModulePath, GoCmdModulePath) for a in self.Affected)


def IsUnreviewed(self: Entry) -> bool:
    return self.DatabaseSpecific is not None and self.DatabaseSpecific.ReviewStatus == ReviewStatusUnreviewed


def HasCustomVersions(self: Entry) -> bool:
    return any(a.EcosystemSpecific.CustomRanges for a in self.Affected)


# Attach as bound methods on Entry so callers can use `entry.AffectedModulesAndPackages()`.
Entry.AffectedModulesAndPackages = AffectedModulesAndPackages  # type: ignore[attr-defined]
Entry.AffectsStandardLibrary = AffectsStandardLibrary  # type: ignore[attr-defined]
Entry.IsUnreviewed = IsUnreviewed  # type: ignore[attr-defined]
Entry.HasCustomVersions = HasCustomVersions  # type: ignore[attr-defined]
