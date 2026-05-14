"""Python port of internal/vuln/schema.go."""
from __future__ import annotations

import dataclasses
import datetime
from typing import List, Optional


idDir = "ID"
dbEndpoint = "index/db"
modulesEndpoint = "index/modules"
vulnsEndpoint = "index/vulns"


@dataclasses.dataclass
class DBMeta:
    Modified: Optional[datetime.datetime] = None


@dataclasses.dataclass
class ModuleVuln:
    ID: str = ""
    Modified: Optional[datetime.datetime] = None
    Fixed: str = ""


@dataclasses.dataclass
class ModuleMeta:
    Path: str = ""
    Vulns: List[ModuleVuln] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class VulnMeta:
    ID: str = ""
    Modified: Optional[datetime.datetime] = None
    Aliases: List[str] = dataclasses.field(default_factory=list)
