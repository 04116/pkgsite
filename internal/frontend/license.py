"""Python port of internal/frontend/license.go."""
from __future__ import annotations

import dataclasses
from typing import Any, List, Optional


@dataclasses.dataclass
class License:
    License: Any = None
    Anchor: str = ""
    Source: str = ""

    @property
    def Types(self) -> List[str]:
        if self.License is None:
            return []
        return list(getattr(self.License, "Types", []) or [])

    @property
    def FilePath(self) -> str:
        return getattr(self.License, "FilePath", "") if self.License else ""

    @property
    def Contents(self) -> bytes:
        return getattr(self.License, "Contents", b"") if self.License else b""


@dataclasses.dataclass
class LicensesDetails:
    IsRedistributable: bool = False
    Licenses: List[License] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class LicenseMetadata:
    Type: str = ""
    Anchor: str = ""


def fetchLicensesDetails(ctx: Any, ds: Any, um: Any) -> LicensesDetails:
    """Return the licenses tab payload for the unit at ``um``.

    The full Go implementation requires a ``GetUnit``-capable DataSource.
    When ``ds`` cannot fulfil it we degrade to an empty
    :class:`LicensesDetails` so the Python frontend can still render the
    page without crashing.
    """
    if not hasattr(ds, "GetUnit"):
        return LicensesDetails()
    import internal as _internal
    fieldset = getattr(_internal, "WithMain", 0) | getattr(_internal, "WithLicenses", 0)
    unit = ds.GetUnit(ctx, um, fieldset, _internal.BuildContext())
    return LicensesDetails(
        IsRedistributable=bool(getattr(unit, "IsRedistributable", False)),
        Licenses=transformLicenses(
            getattr(um, "ModulePath", ""),
            getattr(um, "Version", ""),
            list(getattr(unit, "LicenseContents", []) or []),
        ),
    )


def transformLicenses(modulePath: str, requestedVersion: str,
                         dbLicenses: List[Any]) -> List[License]:
    file_paths = [getattr(l, "FilePath", "") for l in dbLicenses]
    anchors = licenseAnchors(list(file_paths))
    out: List[License] = []
    for i, l in enumerate(dbLicenses):
        # Strip \r from contents to mirror the Go normalization step.
        contents = getattr(l, "Contents", None)
        if isinstance(contents, (bytes, bytearray)):
            try:
                l.Contents = bytes(contents).replace(b"\r", b"")
            except (AttributeError, dataclasses.FrozenInstanceError):
                pass
        out.append(License(
            License=l,
            Anchor=anchors[i],
            Source=_file_source(modulePath, requestedVersion, file_paths[i]),
        ))
    return out


def transformLicenseMetadata(dbLicenses: List[Any]) -> List[LicenseMetadata]:
    file_paths = [getattr(l, "FilePath", "") for l in dbLicenses]
    anchors = licenseAnchors(list(file_paths))
    out: List[LicenseMetadata] = []
    for i, l in enumerate(dbLicenses):
        for typ in getattr(l, "Types", []) or []:
            out.append(LicenseMetadata(Type=typ, Anchor=anchors[i]))
    return out


def licenseAnchors(paths: List[str]) -> List[str]:
    index = {p: i for i, p in enumerate(paths)}
    sorted_paths = sorted(paths)
    ids: List[str] = [""] * len(paths)
    for i, p in enumerate(sorted_paths):
        ids[index[p]] = f"lic-{i}"
    return ids


def _file_source(modulePath: str, requestedVersion: str, filePath: str) -> str:
    """Approximation of internal/frontend.fileSource.

    The real ``fileSource`` produces a URL pointing back at the source
    repo. The Python port returns an empty string when source info is
    unknown; the unit page does not yet rely on this.
    """
    return ""


__all__ = [
    "License",
    "LicensesDetails",
    "LicenseMetadata",
    "fetchLicensesDetails",
    "transformLicenses",
    "transformLicenseMetadata",
    "licenseAnchors",
]
