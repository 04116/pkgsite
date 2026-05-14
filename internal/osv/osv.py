"""Python port of internal/osv/osv.go.

Mirrors the Go OSV vulnerability format types: ``Module``, ``Range``,
``RangeEvent``, ``Reference``, ``Affected``, ``Package``,
``EcosystemSpecific``, ``Entry``, ``Credit``, ``DatabaseSpecific``, plus
the constant string aliases (``RangeTypeSemver``, ``GoEcosystem``,
``GoStdModulePath``, ``GoCmdModulePath`` and the ``ReferenceType*``
flavours).
"""
from __future__ import annotations

import dataclasses
import datetime
from typing import List, Optional

from internal.osv.review_status import ReviewStatus


# ---- enums-as-strings -----------------------------------------------------

RangeType = str
RangeTypeSemver = "SEMVER"

Ecosystem = str
GoEcosystem = "Go"

GoStdModulePath = "stdlib"
GoCmdModulePath = "toolchain"

ReferenceType = str
ReferenceTypeAdvisory = "ADVISORY"
ReferenceTypeArticle = "ARTICLE"
ReferenceTypeReport = "REPORT"
ReferenceTypeFix = "FIX"
ReferenceTypePackage = "PACKAGE"
ReferenceTypeEvidence = "EVIDENCE"
ReferenceTypeWeb = "WEB"


# ---- dataclasses ----------------------------------------------------------


@dataclasses.dataclass
class Module:
    Path: str = ""
    Ecosystem: str = GoEcosystem


@dataclasses.dataclass
class RangeEvent:
    Introduced: str = ""
    Fixed: str = ""


@dataclasses.dataclass
class Range:
    Type: str = RangeTypeSemver
    Events: List[RangeEvent] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Reference:
    Type: str = ReferenceTypeWeb
    URL: str = ""


@dataclasses.dataclass
class Package:
    Path: str = ""
    GOOS: List[str] = dataclasses.field(default_factory=list)
    GOARCH: List[str] = dataclasses.field(default_factory=list)
    Symbols: List[str] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class EcosystemSpecific:
    Packages: List[Package] = dataclasses.field(default_factory=list)
    CustomRanges: List[Range] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Affected:
    Module: Module = dataclasses.field(default_factory=Module)
    Ranges: List[Range] = dataclasses.field(default_factory=list)
    EcosystemSpecific: EcosystemSpecific = dataclasses.field(default_factory=EcosystemSpecific)


@dataclasses.dataclass
class Credit:
    Name: str = ""


@dataclasses.dataclass
class DatabaseSpecific:
    URL: str = ""
    ReviewStatus: ReviewStatus = ReviewStatus.Unknown


@dataclasses.dataclass
class Entry:
    SchemaVersion: str = ""
    ID: str = ""
    Modified: Optional[datetime.datetime] = None
    Published: Optional[datetime.datetime] = None
    Withdrawn: Optional[datetime.datetime] = None
    Aliases: List[str] = dataclasses.field(default_factory=list)
    Summary: str = ""
    Details: str = ""
    Affected: List[Affected] = dataclasses.field(default_factory=list)
    References: List[Reference] = dataclasses.field(default_factory=list)
    Credits: List[Credit] = dataclasses.field(default_factory=list)
    DatabaseSpecific: Optional[DatabaseSpecific] = None
