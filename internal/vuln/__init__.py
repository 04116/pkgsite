"""Aggregator for the ``internal.vuln`` package."""
from __future__ import annotations

from internal.vuln.client import (
    Client,
    NewClient,
    NewInMemoryClient,
    PackageRequest,
    modifiedStaleDur,
)
from internal.vuln.regexp import CanonicalAlias, CanonicalGoID
from internal.vuln.schema import (
    DBMeta,
    ModuleMeta,
    ModuleVuln,
    VulnMeta,
    dbEndpoint,
    idDir,
    modulesEndpoint,
    vulnsEndpoint,
)
from internal.vuln.source import (
    NewSource,
    httpSource,
    inMemorySource,
    localSource,
    newInMemorySource,
    source,
)
from internal.vuln.url import URLToFilePath
from internal.vuln.vulns import (
    AffectedComponent,
    AffectedComponents,
    Vuln,
    VulnsForPackage,
)


__all__ = [
    "AffectedComponent",
    "AffectedComponents",
    "CanonicalAlias",
    "CanonicalGoID",
    "Client",
    "DBMeta",
    "ModuleMeta",
    "ModuleVuln",
    "NewClient",
    "NewInMemoryClient",
    "NewSource",
    "PackageRequest",
    "URLToFilePath",
    "Vuln",
    "VulnMeta",
    "VulnsForPackage",
    "dbEndpoint",
    "httpSource",
    "idDir",
    "inMemorySource",
    "localSource",
    "modifiedStaleDur",
    "modulesEndpoint",
    "newInMemorySource",
    "source",
    "vulnsEndpoint",
]
