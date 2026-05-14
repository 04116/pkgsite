"""Aggregator for the ``internal.frontend.urlinfo`` package."""
from __future__ import annotations

from internal.frontend.urlinfo.urlinfo import (
    ExtractURLPathInfo,
    IsSupportedVersion,
    IsValidPath,
    ParseDetailsURLPath,
    URLPathInfo,
    UserError,
)


__all__ = [
    "ExtractURLPathInfo",
    "IsSupportedVersion",
    "IsValidPath",
    "ParseDetailsURLPath",
    "URLPathInfo",
    "UserError",
]
