"""Python port of internal/frontend/imports.go."""
from __future__ import annotations

import dataclasses
import logging
from typing import Any, List, Optional, Tuple

from internal import stdlib as _stdlib
from internal.frontend.section import Section, Sections, nextPrefixAccount


_log = logging.getLogger("pkgsite.frontend.imports")
importedByLimit = 20001


@dataclasses.dataclass
class ImportsDetails:
    ModulePath: str = ""
    ExternalImports: List[str] = dataclasses.field(default_factory=list)
    InternalImports: List[str] = dataclasses.field(default_factory=list)
    StdLib: List[str] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class ImportedByDetails:
    ModulePath: str = ""
    ImportedBy: List[Section] = dataclasses.field(default_factory=list)
    NumImportedByDisplay: str = ""
    Total: int = 0


def classify_imports(imports: List[str], modulePath: str
                       ) -> Tuple[List[str], List[str], List[str]]:
    """Split ``imports`` into (external, internal, stdlib).

    Pure helper extracted from ``fetchImportsDetails`` so it can be unit
    tested without a DataSource.
    """
    external: List[str] = []
    internal_imps: List[str] = []
    std: List[str] = []
    for p in imports:
        try:
            in_std = _stdlib.Contains(p)
        except BaseException:
            in_std = False
        if in_std:
            std.append(p)
        elif (p + "/").startswith(modulePath + "/"):
            internal_imps.append(p)
        else:
            external.append(p)
    return external, internal_imps, std


def fetchImportsDetails(ctx: Any, ds: Any, pkgPath: str, modulePath: str,
                           resolvedVersion: str) -> ImportsDetails:
    """Fetch imports for the given unit and bucket them by destination.

    Requires a ``GetUnit``-capable DataSource. When ``ds`` lacks that
    capability we return an empty :class:`ImportsDetails` so callers
    can still render the imports tab without crashing.
    """
    if not hasattr(ds, "GetUnit"):
        return ImportsDetails(ModulePath=modulePath)
    import internal as _internal
    meta = _internal.UnitMeta(Path=pkgPath)
    if hasattr(meta, "ModulePath"):
        try:
            meta.ModulePath = modulePath
        except (AttributeError, dataclasses.FrozenInstanceError):
            pass
    if hasattr(meta, "Version"):
        try:
            meta.Version = resolvedVersion
        except (AttributeError, dataclasses.FrozenInstanceError):
            pass
    unit = ds.GetUnit(ctx, meta, _internal.WithImports, _internal.BuildContext())
    imports = list(getattr(unit, "Imports", []) or [])
    external, internal_imps, std = classify_imports(imports, modulePath)
    return ImportsDetails(
        ModulePath=modulePath,
        ExternalImports=external,
        InternalImports=internal_imps,
        StdLib=std,
    )


def fetchImportedByDetails(ctx: Any, ds: Any, pkgPath: str, modulePath: str
                              ) -> ImportedByDetails:
    """Fetch importers for a package.

    Requires a ``GetImportedBy``-capable PostgresDB. When ``ds`` cannot
    fulfil it we return an empty :class:`ImportedByDetails` rather than
    crashing, mirroring the Go behaviour for a non-Postgres
    DataSource.
    """
    if not (hasattr(ds, "GetImportedBy") and hasattr(ds, "GetImportedByCount")):
        return ImportedByDetails(ModulePath=modulePath)
    importedBy = list(ds.GetImportedBy(ctx, pkgPath, modulePath, "", importedByLimit))
    numImportedBy = len(importedBy)
    numSearch = int(ds.GetImportedByCount(ctx, pkgPath, modulePath))
    if numImportedBy < importedByLimit and numSearch > numImportedBy:
        _log.error(
            "pkg %r, module %r: search_documents.num_imported_by %d > numImportedBy %d",
            pkgPath, modulePath, numSearch, numImportedBy,
        )
    if numImportedBy >= importedByLimit:
        importedBy = importedBy[: importedByLimit - 1]
    sections = Sections(importedBy, nextPrefixAccount)
    display = _format_display(numImportedBy, numSearch)
    return ImportedByDetails(
        ModulePath=modulePath,
        ImportedBy=sections,
        NumImportedByDisplay=display,
        Total=numImportedBy,
    )


def _format_display(numImportedBy: int, numSearch: int) -> str:
    pkgword = "packages" if numImportedBy > 1 else "package"
    limit = importedByLimit
    if numImportedBy >= limit and numSearch > numImportedBy:
        return f"{numSearch:,} (displaying {limit - 1:,} {pkgword})"
    if numImportedBy >= limit:
        return (
            f"{numSearch:,} (displaying more than {limit - 1:,} {pkgword},"
            f" including internal and invalid packages)"
        )
    if numImportedBy > numSearch:
        return (
            f"{numSearch:,} (displaying {numImportedBy:,} {pkgword},"
            f" including internal and invalid packages)"
        )
    return f"{numImportedBy:,}"


__all__ = [
    "ImportsDetails",
    "ImportedByDetails",
    "importedByLimit",
    "classify_imports",
    "fetchImportsDetails",
    "fetchImportedByDetails",
]
