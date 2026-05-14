"""Python port of internal/unit.go.

``UnitMeta`` / ``Unit`` / ``Documentation`` / ``Readme`` /
``PackageMeta`` dataclasses plus the ``FieldSet`` bit constants.
"""
from __future__ import annotations

import dataclasses
from typing import Any, Dict, List, Optional


@dataclasses.dataclass
class UnitMeta:
    Path: str = ""
    Name: str = ""
    ModulePath: str = ""
    Version: str = ""
    CommitTime: Any = None
    IsRedistributable: bool = False
    HasGoMod: bool = False
    SourceInfo: Any = None
    LatestVersion: str = ""
    Deprecated: bool = False
    DeprecationComment: str = ""
    Retracted: bool = False
    RetractionRationale: str = ""

    def IsPackage(self) -> bool:
        return bool(self.Name)

    def IsCommand(self) -> bool:
        return self.IsPackage() and self.Name == "main"

    def IsModule(self) -> bool:
        return self.ModulePath == self.Path


@dataclasses.dataclass
class Readme:
    Filepath: str = ""
    Contents: str = ""


@dataclasses.dataclass
class Documentation:
    GOOS: str = ""
    GOARCH: str = ""
    Synopsis: str = ""
    Source: bytes = b""
    API: List[Any] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class PackageMeta:
    Path: str = ""
    Name: str = ""
    Synopsis: str = ""
    IsRedistributable: bool = False
    Licenses: List[Any] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Unit:
    Path: str = ""
    Name: str = ""
    ModulePath: str = ""
    Version: str = ""
    CommitTime: Any = None
    IsRedistributable: bool = False
    HasGoMod: bool = False
    SourceInfo: Any = None
    LatestVersion: str = ""
    Deprecated: bool = False
    DeprecationComment: str = ""
    Retracted: bool = False
    RetractionRationale: str = ""

    Readme: Optional[Readme] = None
    BuildContexts: List[Any] = dataclasses.field(default_factory=list)
    Documentation: List[Documentation] = dataclasses.field(default_factory=list)
    Subdirectories: List[PackageMeta] = dataclasses.field(default_factory=list)
    Imports: List[str] = dataclasses.field(default_factory=list)
    LicenseContents: List[Any] = dataclasses.field(default_factory=list)
    NumImports: int = 0
    NumImportedBy: int = 0
    Licenses: List[Any] = dataclasses.field(default_factory=list)
    SymbolHistory: Dict[str, str] = dataclasses.field(default_factory=dict)

    def IsPackage(self) -> bool:
        return bool(self.Name)

    def IsCommand(self) -> bool:
        return self.IsPackage() and self.Name == "main"

    def IsModule(self) -> bool:
        return self.ModulePath == self.Path


# ---- FieldSet ------------------------------------------------------------

FieldSet = int

MinimalFields: FieldSet = 0
AllFields: FieldSet = -1
StringFieldMissing = "!MISSING"

WithMain: FieldSet = 1 << 0
WithImports: FieldSet = 1 << 1
WithLicenses: FieldSet = 1 << 2
WithDocsSource: FieldSet = 1 << 3
