"""Aggregator for the ``internal.postgres`` package."""
from __future__ import annotations

from internal.postgres.postgres import DB, New, NewBypassingLicenseCheck, UserInfo, startPoller
from internal.postgres import excluded  # noqa: F401 — installs methods on DB
from internal.postgres.excluded import excludes, getExcludedPatterns


__all__ = [
    "DB",
    "New",
    "NewBypassingLicenseCheck",
    "UserInfo",
    "excludes",
    "getExcludedPatterns",
    "startPoller",
]
