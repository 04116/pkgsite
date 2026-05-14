"""Python port of internal/api/types.go.

Defines the JSON response shapes for the v1beta API and the ``Error`` type
used to return structured HTTP errors with fixes/candidates.
"""
from __future__ import annotations

import dataclasses
import datetime
import http
from typing import Any, Generic, List, Optional, TypeVar

T = TypeVar("T")


# ---- response payload dataclasses ------------------------------------------


@dataclasses.dataclass
class PackageInfo:
    Path: str = ""
    Name: str = ""
    Synopsis: str = ""
    IsRedistributable: bool = False


@dataclasses.dataclass
class License:
    Types: List[str] = dataclasses.field(default_factory=list)
    FilePath: str = ""
    Contents: str = ""


@dataclasses.dataclass
class Package:
    ModulePath: str = ""
    Version: str = ""
    IsLatest: bool = False
    IsStandardLibrary: bool = False
    GOOS: str = ""
    GOARCH: str = ""
    Docs: str = ""
    Imports: List[str] = dataclasses.field(default_factory=list)
    Licenses: List[License] = dataclasses.field(default_factory=list)
    PackageInfo: PackageInfo = dataclasses.field(default_factory=PackageInfo)


@dataclasses.dataclass
class PaginatedResponse(Generic[T]):
    Items: List[T] = dataclasses.field(default_factory=list)
    Total: int = 0
    NextPageToken: str = ""


@dataclasses.dataclass
class PackagesResponse:
    ModulePath: str = ""
    Version: str = ""
    IsStandardLibrary: bool = False
    Packages: PaginatedResponse[PackageInfo] = dataclasses.field(default_factory=PaginatedResponse)


@dataclasses.dataclass
class PackageImportedBy:
    ModulePath: str = ""
    Version: str = ""
    ImportedBy: PaginatedResponse[str] = dataclasses.field(default_factory=PaginatedResponse)


@dataclasses.dataclass
class ModuleVersion:
    ModulePath: str = ""
    Version: str = ""
    CommitTime: Optional[datetime.datetime] = None
    IsRedistributable: bool = False
    HasGoMod: bool = False
    LatestVersion: str = ""
    Deprecated: bool = False
    DeprecationReason: str = ""
    Retracted: bool = False
    RetractionReason: str = ""


@dataclasses.dataclass
class Readme:
    Filepath: str = ""
    Contents: str = ""


@dataclasses.dataclass
class Module:
    Path: str = ""
    Version: str = ""
    CommitTime: Optional[datetime.datetime] = None
    IsLatest: bool = False
    IsRedistributable: bool = False
    IsStandardLibrary: bool = False
    HasGoMod: bool = False
    RepoURL: str = ""
    GoModContents: str = ""
    Readme: Optional[Readme] = None
    Licenses: List[License] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Symbol:
    Name: str = ""
    Kind: str = ""
    Synopsis: str = ""
    Parent: str = ""


@dataclasses.dataclass
class PackageSymbols:
    ModulePath: str = ""
    Version: str = ""
    Symbols: PaginatedResponse[Symbol] = dataclasses.field(default_factory=PaginatedResponse)


@dataclasses.dataclass
class SearchResult:
    PackagePath: str = ""
    ModulePath: str = ""
    Version: str = ""
    Synopsis: str = ""


@dataclasses.dataclass
class Vulnerability:
    ID: str = ""
    Summary: str = ""
    Details: str = ""
    FixedVersion: str = ""


@dataclasses.dataclass
class Candidate:
    ModulePath: str = ""
    PackagePath: str = ""


# ---- structured Error / constructors ---------------------------------------


class Error(Exception):
    """Mirror of Go ``api.Error``: HTTP status + message + fixes + candidates."""

    def __init__(self, code: int, message: str,
                 fixes: Optional[List[str]] = None,
                 candidates: Optional[List[Candidate]] = None,
                 wrapped: Optional[BaseException] = None) -> None:
        self.Code = code
        self.Message = message
        self.Fixes: List[str] = list(fixes or [])
        self.Candidates: List[Candidate] = list(candidates or [])
        self._wrapped = wrapped
        super().__init__(self.__str__())

    def __str__(self) -> str:
        return str(self._wrapped) if self._wrapped is not None else self.Message

    def Unwrap(self) -> Optional[BaseException]:
        return self._wrapped


def BadRequest(msg: str, *fixes: str) -> Error:
    return Error(code=http.HTTPStatus.BAD_REQUEST, message=msg, fixes=list(fixes))


def InternalServerError(fmt: str, *args: Any) -> Error:
    msg = fmt % args if args else fmt
    return Error(
        code=http.HTTPStatus.INTERNAL_SERVER_ERROR,
        message=http.HTTPStatus.INTERNAL_SERVER_ERROR.phrase.lower(),
        fixes=["File a bug at go.dev/issues"],
        wrapped=RuntimeError(msg),
    )
