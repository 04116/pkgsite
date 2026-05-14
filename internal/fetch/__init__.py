"""Aggregator for the ``internal.fetch`` package."""
from __future__ import annotations

from internal.fetch.largefork import FSSignature, forkedFrom
from internal.fetch.latest import LatestModuleVersions, hasGoModFile
from internal.fetch.readme import extractReadme, isReadme


LocalVersion = "v0.0.0-local"


__all__ = [
    "FSSignature",
    "LatestModuleVersions",
    "LocalVersion",
    "extractReadme",
    "forkedFrom",
    "hasGoModFile",
    "isReadme",
]
