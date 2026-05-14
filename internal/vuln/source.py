"""Python port of internal/vuln/source.go.

Defines ``source`` (Protocol), ``NewSource``, ``httpSource``,
``localSource``, ``inMemorySource``, and the in-memory factory used by
``NewInMemoryClient``.
"""
from __future__ import annotations

import gzip
import json
import os
import os.path
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Protocol, Tuple
from urllib.parse import urlparse

import httpx

from internal.osv.osv import Entry as _OsvEntry
from internal.osv.semver import LatestFixedVersion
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
from internal.vuln.url import URLToFilePath


class source(Protocol):
    def get(self, ctx: Any, endpoint: str) -> Tuple[bytes, Optional[BaseException]]:
        ...


@dataclass
class httpSource:
    url: str = ""
    c: Optional[httpx.Client] = None

    def get(self, ctx: Any, endpoint: str) -> Tuple[bytes, Optional[BaseException]]:
        client = self.c or httpx.Client()
        try:
            r = client.get(f"{self.url}/{endpoint}.json.gz")
        except BaseException as e:
            return b"", RuntimeError(f"GET {self.url}/{endpoint}.json.gz: {e}")
        if r.status_code != 200:
            return b"", RuntimeError(f"GET {r.url}: unexpected status code: {r.status_code}")
        try:
            return gzip.decompress(r.content), None
        except BaseException as e:
            return b"", e


@dataclass
class localSource:
    dir: str = ""

    def get(self, ctx: Any, endpoint: str) -> Tuple[bytes, Optional[BaseException]]:
        try:
            with open(os.path.join(self.dir, endpoint + ".json"), "rb") as fh:
                return fh.read(), None
        except BaseException as e:
            return b"", e


@dataclass
class inMemorySource:
    data: Dict[str, bytes] = field(default_factory=dict)

    def get(self, ctx: Any, endpoint: str) -> Tuple[bytes, Optional[BaseException]]:
        if endpoint not in self.data:
            return b"", RuntimeError(f"no data found at endpoint {endpoint!r}")
        return self.data[endpoint], None


def NewSource(src: str) -> Tuple[Optional[source], Optional[BaseException]]:
    try:
        uri = urlparse(src)
    except BaseException as e:
        return None, e
    if uri.scheme in ("http", "https"):
        return httpSource(url=src, c=httpx.Client()), None
    if uri.scheme == "file":
        directory, err = URLToFilePath(uri)
        if err is not None:
            return None, err
        if not os.path.isdir(directory):
            return None, RuntimeError(f"{directory} is not a directory")
        return localSource(dir=directory), None
    return None, RuntimeError(f"src {src!r} has unsupported scheme")


def newInMemorySource(entries: List[_OsvEntry]) -> Tuple[Optional[inMemorySource], Optional[BaseException]]:
    data: Dict[str, bytes] = {}
    db = DBMeta()
    modules_map: Dict[str, ModuleMeta] = {}
    vulns_map: Dict[str, VulnMeta] = {}
    for entry in entries:
        if not entry.ID:
            return None, RuntimeError(f"entry {entry!r} has no ID")
        if entry.ID in vulns_map:
            return None, RuntimeError(f"id {entry.ID!r} appears twice")
        if entry.Modified is not None and (db.Modified is None or entry.Modified > db.Modified):
            db.Modified = entry.Modified
        for affected in entry.Affected:
            module_path = affected.Module.Path
            module = modules_map.setdefault(module_path, ModuleMeta(Path=module_path, Vulns=[]))
            module.Vulns.append(ModuleVuln(
                ID=entry.ID,
                Modified=entry.Modified,
                Fixed=LatestFixedVersion(affected.Ranges),
            ))
        vulns_map[entry.ID] = VulnMeta(
            ID=entry.ID,
            Modified=entry.Modified,
            Aliases=list(entry.Aliases),
        )
        try:
            data[f"{idDir}/{entry.ID}"] = json.dumps(asdict(entry), default=_default).encode()
        except BaseException as e:
            return None, e

    try:
        data[dbEndpoint] = json.dumps(asdict(db), default=_default).encode()
        modules = sorted(modules_map.values(), key=lambda m: m.Path)
        for m in modules:
            m.Vulns.sort(key=lambda v: v.ID)
        data[modulesEndpoint] = json.dumps([asdict(m) for m in modules], default=_default).encode()
        vulns = sorted(vulns_map.values(), key=lambda v: v.ID)
        data[vulnsEndpoint] = json.dumps([asdict(v) for v in vulns], default=_default).encode()
    except BaseException as e:
        return None, e

    return inMemorySource(data=data), None


def _default(obj: Any) -> Any:
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    raise TypeError(f"not JSON serializable: {type(obj).__name__}")
