"""Python port of internal/frontend/tabs.go."""
from __future__ import annotations

import dataclasses
from typing import Any, Dict, List


@dataclasses.dataclass
class TabSettings:
    Name: str = ""
    DisplayName: str = ""
    AlwaysShowDetails: bool = False
    TemplateName: str = ""
    Disabled: bool = False


tabMain = ""
tabVersions = "versions"
tabImports = "imports"
tabImportedBy = "importedby"
tabLicenses = "licenses"


unitTabs: List[TabSettings] = [
    TabSettings(Name=tabMain, TemplateName="unit/main"),
    TabSettings(Name=tabVersions, TemplateName="unit/versions"),
    TabSettings(Name=tabImports, TemplateName="unit/imports"),
    TabSettings(Name=tabImportedBy, TemplateName="unit/importedby"),
    TabSettings(Name=tabLicenses, TemplateName="unit/licenses"),
]


unitTabLookup: Dict[str, TabSettings] = {t.Name: t for t in unitTabs}


def fetchDetailsForUnit(ctx: Any, request: Any, tab: str, ds: Any, um: Any,
                          requestedVersion: str, bc: Any, vc: Any) -> Any:
    """Dispatch to a tab-specific fetcher.

    Most fetchers depend on PostgresDB access and are not yet ported,
    so this function dispatches to module-level helpers and propagates
    NotImplementedError if a given tab has no Python implementation.
    """
    if tab == tabMain:
        from internal.frontend.details import fetchMainDetails  # type: ignore
        expand = False
        try:
            expand = "readme" in (request.query_params or {})
        except BaseException:
            pass
        return fetchMainDetails(ctx, ds, um, requestedVersion, expand, bc)
    if tab == tabVersions:
        from internal.frontend.versions import FetchVersionsDetails
        return FetchVersionsDetails(ctx, ds, um, vc)
    if tab == tabImports:
        from internal.frontend.imports import fetchImportsDetails  # type: ignore
        return fetchImportsDetails(
            ctx, ds, getattr(um, "Path", ""), getattr(um, "ModulePath", ""),
            getattr(um, "Version", ""),
        )
    if tab == tabImportedBy:
        from internal.frontend.imports import fetchImportedByDetails  # type: ignore
        return fetchImportedByDetails(
            ctx, ds, getattr(um, "Path", ""), getattr(um, "ModulePath", ""),
        )
    if tab == tabLicenses:
        from internal.frontend.license import fetchLicensesDetails  # type: ignore
        return fetchLicensesDetails(ctx, ds, um)
    raise RuntimeError(f"BUG: unable to fetch details: unknown tab {tab!r}")


__all__ = [
    "TabSettings",
    "tabMain",
    "tabVersions",
    "tabImports",
    "tabImportedBy",
    "tabLicenses",
    "unitTabs",
    "unitTabLookup",
    "fetchDetailsForUnit",
]
