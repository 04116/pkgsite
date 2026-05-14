"""Python port of internal/datasource.go.

``SearchOptions``, ``SearchResult``, ``DataSource`` protocol,
``TestingDataSource`` protocol, ``SearchSupport`` constants, ``LatestInfo``.
"""
from __future__ import annotations

import dataclasses
import datetime
from typing import Any, Dict, List, Optional, Protocol, Tuple


@dataclasses.dataclass
class SearchOptions:
    MaxResults: int = 0
    Offset: int = 0
    MaxResultCount: int = 0
    SearchSymbols: bool = False
    SymbolFilter: str = ""


@dataclasses.dataclass
class SearchResult:
    Name: str = ""
    PackagePath: str = ""
    ModulePath: str = ""
    Version: str = ""
    Synopsis: str = ""
    Licenses: List[str] = dataclasses.field(default_factory=list)
    CommitTime: Optional[datetime.datetime] = None
    Score: float = 0.0
    NumImportedBy: int = 0
    SameModule: List["SearchResult"] = dataclasses.field(default_factory=list)
    OtherMajor: Dict[str, int] = dataclasses.field(default_factory=dict)
    NumResults: int = 0
    SymbolName: str = ""
    SymbolKind: str = ""
    SymbolSynopsis: str = ""
    SymbolGOOS: str = ""
    SymbolGOARCH: str = ""
    Offset: int = 0


SearchSupport = int
NoSearch: SearchSupport = 0
BasicSearch: SearchSupport = 1
FullSearch: SearchSupport = 2


@dataclasses.dataclass
class LatestInfo:
    MinorVersion: str = ""
    MinorModulePath: str = ""
    UnitExistsAtMinor: bool = False
    MajorModulePath: str = ""
    MajorUnitPath: str = ""


class DataSource(Protocol):
    def GetNestedModules(self, ctx: Any, modulePath: str) -> Tuple[List, Optional[BaseException]]: ...
    def GetUnit(self, ctx: Any, pathInfo, fields, bc) -> Tuple[Any, Optional[BaseException]]: ...
    def GetUnitMeta(self, ctx: Any, path: str, requestedModulePath: str,
                     requestedVersion: str) -> Tuple[Any, Optional[BaseException]]: ...
    def GetModuleReadme(self, ctx: Any, modulePath: str,
                         resolvedVersion: str) -> Tuple[Any, Optional[BaseException]]: ...
    def GetLatestInfo(self, ctx: Any, unitPath: str, modulePath: str,
                       latestUnitMeta) -> Tuple[LatestInfo, Optional[BaseException]]: ...
    def GetVersionsForPath(self, ctx: Any, path: str) -> Tuple[List, Optional[BaseException]]: ...
    def GetModulePackages(self, ctx: Any, modulePath: str,
                           version: str) -> Tuple[List, Optional[BaseException]]: ...
    def GetSymbols(self, ctx: Any, pkgPath: str, modulePath: str, version: str,
                    bc) -> Tuple[List, Optional[BaseException]]: ...
    def GetImportedBy(self, ctx: Any, pkgPath: str, modulePath: str,
                       start: str, limit: int) -> Tuple[List[str], Optional[BaseException]]: ...
    def GetImportedByCount(self, ctx: Any, pkgPath: str,
                            modulePath: str) -> Tuple[int, Optional[BaseException]]: ...
    def SearchSupport(self) -> SearchSupport: ...
    def Search(self, ctx: Any, q: str,
                opts: SearchOptions) -> Tuple[List[SearchResult], Optional[BaseException]]: ...


class TestingDataSource(DataSource, Protocol):
    def MustInsertModule(self, t: Any, m) -> None: ...
    def MustInsertModuleGoMod(self, ctx: Any, t: Any, m, goMod: str) -> None: ...
