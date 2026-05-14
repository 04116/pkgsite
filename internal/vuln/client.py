"""Python port of internal/vuln/client.go.

``Client``, ``NewClient``, ``NewInMemoryClient``, ``ByID``, ``ByPackage``,
``ByPackagePrefix``, ``ByAlias``, ``IDs``, ``Entries`` and the
``PackageRequest`` dataclass.
"""
from __future__ import annotations

import dataclasses
import datetime
import json
import threading
from typing import Any, Callable, List, Optional, Tuple

from internal import derrors as _derrors
from internal.osv.osv import (
    Affected,
    Entry,
    GoCmdModulePath,
    GoStdModulePath,
)
from internal.osv.semver import AffectsSemver, LessSemver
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
    inMemorySource,
    newInMemorySource,
    source,
)


modifiedStaleDur = datetime.timedelta(minutes=5)


@dataclasses.dataclass
class PackageRequest:
    Module: str = ""
    Package: str = ""
    Version: str = ""


class Client:
    def __init__(self, src: source) -> None:
        self.src = src
        self._mu = threading.Lock()
        self._cache: dict = {}
        self._modified: Optional[datetime.datetime] = None
        self._modified_fetched: Optional[datetime.datetime] = None

    # ---- top-level lookups ------------------------------------------------

    def ByID(self, ctx: Any, id_: str) -> Tuple[Optional[Entry], Optional[BaseException]]:
        data, _, err = self._get(ctx, f"{idDir}/{id_}")
        if err is not None:
            return None, None  # mirror Go: missing entry -> (nil, nil)
        try:
            payload = json.loads(data)
        except BaseException as e:
            return None, e
        return _entry_from_dict(payload), None

    def ByAlias(self, ctx: Any, alias: str) -> Tuple[str, Optional[BaseException]]:
        vs, err = self._vulns(ctx)
        if err is not None:
            return "", err
        for v in vs:
            if alias in v.Aliases:
                return v.ID, None
        return "", _derrors.NotFound

    def IDs(self, ctx: Any) -> Tuple[List[str], Optional[BaseException]]:
        vs, err = self._vulns(ctx)
        if err is not None:
            return [], err
        return [v.ID for v in vs], None

    def Entries(self, ctx: Any, n: int) -> Tuple[List[Entry], Optional[BaseException]]:
        if n == 0:
            return [], None
        ids, err = self.IDs(ctx)
        if err is not None:
            return [], err
        ids.sort(reverse=True)
        if n > 0 and len(ids) > n:
            ids = ids[:n]
        return self._by_ids(ctx, ids)

    def ByPackage(self, ctx: Any, req: PackageRequest) -> Tuple[List[Entry], Optional[BaseException]]:
        ms, err = self._modules_filter(ctx, lambda m: m.Path == req.Module, 1)
        if err is not None:
            return [], err
        if not ms:
            return [], None
        ids: List[str] = []
        for v in ms[0].Vulns:
            if not v.Fixed or LessSemver(req.Version, v.Fixed):
                ids.append(v.ID)
        if not ids:
            return [], None
        return self._by_ids_filter(ctx, ids, lambda e: _is_affected(e, req))

    def ByPackagePrefix(self, ctx: Any, prefix: str) -> Tuple[List[Entry], Optional[BaseException]]:
        prefix = prefix.removesuffix("/")
        prefix_path = prefix + "/"

        def prefix_match(s: str) -> bool:
            return s == prefix or s.startswith(prefix_path)

        from internal import stdlib as _stdlib

        def module_match(m: ModuleMeta) -> bool:
            if _stdlib.Contains(prefix) and m.Path in (GoStdModulePath, GoCmdModulePath):
                return True
            return prefix_match(m.Path) or prefix.startswith(m.Path)

        def entry_match(e: Entry) -> bool:
            for aff in e.Affected:
                if prefix_match(aff.Module.Path):
                    return True
                for pkg in aff.EcosystemSpecific.Packages:
                    if prefix_match(pkg.Path):
                        return True
            return False

        ms, err = self._modules_filter(ctx, module_match, -1)
        if err is not None:
            return [], err
        if not ms:
            return [], None
        ids: List[str] = []
        seen: set = set()
        for m in ms:
            for v in m.Vulns:
                if v.ID not in seen:
                    seen.add(v.ID)
                    ids.append(v.ID)
        ids.sort(reverse=True)
        return self._by_ids_filter(ctx, ids, entry_match)

    # ---- internal helpers -------------------------------------------------

    def _modules_filter(self, ctx: Any, filter_fn: Callable[[ModuleMeta], bool],
                         n: int) -> Tuple[List[ModuleMeta], Optional[BaseException]]:
        if n == 0:
            return [], None
        data, _, err = self._get(ctx, modulesEndpoint)
        if err is not None:
            return [], err
        try:
            raw = json.loads(data)
        except BaseException as e:
            return [], e
        out: List[ModuleMeta] = []
        for d in raw:
            m = _module_from_dict(d)
            if filter_fn(m):
                out.append(m)
                if 0 < n <= len(out):
                    break
        return out, None

    def _vulns(self, ctx: Any) -> Tuple[List[VulnMeta], Optional[BaseException]]:
        data, _, err = self._get(ctx, vulnsEndpoint)
        if err is not None:
            return [], err
        try:
            raw = json.loads(data)
        except BaseException as e:
            return [], e
        return [_vuln_from_dict(d) for d in raw], None

    def _by_ids(self, ctx: Any, ids: List[str]) -> Tuple[List[Entry], Optional[BaseException]]:
        out: List[Entry] = []
        for id_ in ids:
            e, err = self.ByID(ctx, id_)
            if err is not None:
                return [], err
            if e is not None:
                out.append(e)
        return out, None

    def _by_ids_filter(self, ctx: Any, ids: List[str],
                        filter_fn: Callable[[Entry], bool]) -> Tuple[List[Entry], Optional[BaseException]]:
        entries, err = self._by_ids(ctx, ids)
        if err is not None:
            return [], err
        return [e for e in entries if filter_fn(e)], None

    def _get(self, ctx: Any, endpoint: str) -> Tuple[bytes, bool, Optional[BaseException]]:
        with self._mu:
            now = datetime.datetime.now(datetime.timezone.utc)
            if (self._modified_fetched is None
                    or (now - self._modified_fetched) > modifiedStaleDur):
                data, err = self.src.get(ctx, dbEndpoint)
                if err is not None:
                    return b"", False, err
                try:
                    m = _dbmeta_from_dict(json.loads(data))
                except BaseException as e:
                    return b"", False, RuntimeError(f"unmarshaling DBMeta: {e}")
                self._modified_fetched = now
                if self._modified != m.Modified:
                    self._cache.clear()
                    self._modified = m.Modified
            if endpoint in self._cache:
                return self._cache[endpoint], True, None
        data, err = self.src.get(ctx, endpoint)
        if err is not None:
            return b"", False, err
        with self._mu:
            self._cache[endpoint] = data
        return data, False, None


def NewClient(src: str) -> Tuple[Optional[Client], Optional[BaseException]]:
    s, err = NewSource(src)
    if err is not None:
        return None, err
    return Client(s), None


def NewInMemoryClient(entries: List[Entry]) -> Tuple[Optional[Client], Optional[BaseException]]:
    in_mem, err = newInMemorySource(entries)
    if err is not None:
        return None, err
    return Client(in_mem), None


# ---- helpers --------------------------------------------------------------


def _is_affected(e: Entry, req: PackageRequest) -> bool:
    for a in e.Affected:
        if a.Module.Path != req.Module or not AffectsSemver(a.Ranges, req.Version):
            continue
        if req.Package == "":
            return True
        if not a.EcosystemSpecific.Packages:
            return True
        for p in a.EcosystemSpecific.Packages:
            if req.Package == p.Path:
                return True
    return False


def _parse_time(s: Any) -> Optional[datetime.datetime]:
    if not s or not isinstance(s, str):
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        return datetime.datetime.fromisoformat(s)
    except ValueError:
        return None


def _dbmeta_from_dict(d: dict) -> DBMeta:
    return DBMeta(Modified=_parse_time(d.get("Modified") or d.get("modified")))


def _vuln_from_dict(d: dict) -> VulnMeta:
    return VulnMeta(
        ID=d.get("ID", d.get("id", "")),
        Modified=_parse_time(d.get("Modified") or d.get("modified")),
        Aliases=list(d.get("Aliases", d.get("aliases", []))),
    )


def _module_from_dict(d: dict) -> ModuleMeta:
    vulns = [
        ModuleVuln(
            ID=v.get("ID", v.get("id", "")),
            Modified=_parse_time(v.get("Modified") or v.get("modified")),
            Fixed=v.get("Fixed", v.get("fixed", "")),
        )
        for v in d.get("Vulns", d.get("vulns", []))
    ]
    return ModuleMeta(Path=d.get("Path", d.get("path", "")), Vulns=vulns)


def _entry_from_dict(d: dict) -> Entry:
    e = Entry(
        SchemaVersion=d.get("SchemaVersion", ""),
        ID=d.get("ID", ""),
        Modified=_parse_time(d.get("Modified")),
        Published=_parse_time(d.get("Published")),
        Withdrawn=_parse_time(d.get("Withdrawn")),
        Aliases=list(d.get("Aliases", [])),
        Summary=d.get("Summary", ""),
        Details=d.get("Details", ""),
    )
    affected_list = d.get("Affected") or []
    e.Affected = []
    for ad in affected_list:
        from internal.osv.osv import (
            EcosystemSpecific,
            Module,
            Package,
            Range,
            RangeEvent,
        )
        ranges = [
            Range(
                Type=rd.get("Type", "SEMVER"),
                Events=[RangeEvent(Introduced=ev.get("Introduced", ""),
                                    Fixed=ev.get("Fixed", "")) for ev in rd.get("Events", [])],
            )
            for rd in ad.get("Ranges", [])
        ]
        ecosystem = ad.get("EcosystemSpecific") or {}
        packages = [
            Package(
                Path=pd.get("Path", ""),
                GOOS=list(pd.get("GOOS", [])),
                GOARCH=list(pd.get("GOARCH", [])),
                Symbols=list(pd.get("Symbols", [])),
            )
            for pd in ecosystem.get("Packages", [])
        ]
        custom_ranges = [
            Range(Type=rd.get("Type", "SEMVER"),
                  Events=[RangeEvent(Introduced=ev.get("Introduced", ""),
                                      Fixed=ev.get("Fixed", "")) for ev in rd.get("Events", [])])
            for rd in ecosystem.get("CustomRanges", [])
        ]
        e.Affected.append(Affected(
            Module=Module(
                Path=ad.get("Module", {}).get("Path", "")
                if isinstance(ad.get("Module"), dict)
                else ad.get("Module", {}).get("Path", ""),
                Ecosystem=ad.get("Module", {}).get("Ecosystem", "Go"),
            ) if isinstance(ad.get("Module"), dict) else Module(),
            Ranges=ranges,
            EcosystemSpecific=EcosystemSpecific(Packages=packages, CustomRanges=custom_ranges),
        ))
    return e
