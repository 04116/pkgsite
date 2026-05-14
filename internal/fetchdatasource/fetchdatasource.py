"""Python port of internal/fetchdatasource/fetchdatasource.go.

Provides an in-memory ``DataSource`` that fetches modules through the
``fetch`` package and caches the results. Search, importers and other
DB-backed tabs are not supported and return ``derrors.Unsupported``.
"""
from __future__ import annotations

import dataclasses
import logging
from typing import Any, List, Optional, Tuple


_log = logging.getLogger("pkgsite.fetchdatasource")

maxCachedModules = 100


@dataclasses.dataclass
class Options:
    Getters: List[Any] = dataclasses.field(default_factory=list)
    ProxyClientForLatest: Any = None
    BypassLicenseCheck: bool = False

    def New(self) -> "FetchDataSource":
        return FetchDataSource(opts=Options(
            Getters=list(self.Getters),
            ProxyClientForLatest=self.ProxyClientForLatest,
            BypassLicenseCheck=self.BypassLicenseCheck,
        ))


@dataclasses.dataclass
class _CacheEntry:
    g: Any
    module: Any
    err: Optional[BaseException]


def _modver_key(path: str, version: str) -> Tuple[str, str]:
    return (path, version)


class _LRU:
    def __init__(self, max_entries: int) -> None:
        self._max = max_entries
        self._data: "dict[Tuple[str, str], _CacheEntry]" = {}

    def Get(self, key: Tuple[str, str]) -> Tuple[Optional[_CacheEntry], bool]:
        if key in self._data:
            v = self._data[key]
            return v, True
        return None, False

    def Put(self, key: Tuple[str, str], value: _CacheEntry) -> None:
        if len(self._data) >= self._max and key not in self._data:
            try:
                old_key = next(iter(self._data))
                del self._data[old_key]
            except StopIteration:
                pass
        self._data[key] = value


@dataclasses.dataclass
class FetchDataSource:
    opts: Options = dataclasses.field(default_factory=Options)
    _cache: _LRU = dataclasses.field(default_factory=lambda: _LRU(maxCachedModules))

    def _cache_get(self, path: str, version: str) -> Tuple[Any, Any, Optional[BaseException]]:
        try:
            from internal.fetch.getters import LocalVersion
        except ImportError:
            LocalVersion = "v0.0.0"
        for v in (version, LocalVersion):
            entry, ok = self._cache.Get(_modver_key(path, v))
            if ok and entry is not None:
                return entry.g, entry.module, entry.err
        return None, None, None

    def _cache_put(self, g: Any, path: str, version: str, mod: Any,
                       err: Optional[BaseException]) -> None:
        self._cache.Put(_modver_key(path, version), _CacheEntry(g=g, module=mod, err=err))

    def getModule(self, ctx: Any, module_path: str, vers: str):
        g, mod, err = self._cache_get(module_path, vers)
        if err is not None:
            return None, err
        if mod is not None:
            return mod, None
        mod, g, err = self._fetch(ctx, module_path, vers)
        if mod is not None:
            self._cache_put(g, module_path, vers, mod, err)
        return mod, err

    def _fetch(self, ctx: Any, module_path: str, vers: str):
        from internal.fetch.fetch import FetchLazyModule
        for g in self.opts.Getters:
            try:
                lm = FetchLazyModule(ctx, module_path, vers, g)
            except BaseException as e:  # noqa: BLE001
                _log.warning("FetchLazyModule(%s, %s): %s", module_path, vers, e)
                continue
            if lm.Error is None:
                return lm, g, None
        return None, None, RuntimeError(f"module {module_path}@{vers} not found")

    def GetUnitMeta(self, ctx: Any, path: str, requested_module_path: str,
                        requested_version: str):
        mod, err = self.getModule(ctx, requested_module_path, requested_version)
        if err is not None or mod is None:
            return None, err or RuntimeError("module not found")
        for um in getattr(mod, "UnitMetas", []) or []:
            if getattr(um, "Path", None) == path:
                return um, None
        return None, RuntimeError(f"unit {path} not found in {requested_module_path}@{requested_version}")

    def GetUnit(self, ctx: Any, um: Any, fields: int, bc: Any = None):
        mod, err = self.getModule(ctx, getattr(um, "ModulePath", ""), getattr(um, "Version", ""))
        if err is not None or mod is None:
            return None, err or RuntimeError("unit not available")
        try:
            unit = mod.Unit(ctx, um)
        except BaseException as e:  # noqa: BLE001
            return None, e
        if unit is None:
            return None, RuntimeError("unit content not yet available in Python port")
        return unit, None

    def GetLatestInfo(self, ctx: Any, unit_path: str, module_path: str, latest_unit_meta: Any):
        from internal.derrors import Unsupported
        return None, Unsupported

    def GetNestedModules(self, ctx: Any, module_path: str) -> List[Any]:
        return []

    def GetVersionsForPath(self, ctx: Any, path: str) -> List[Any]:
        return []

    def SearchSupport(self) -> int:
        return 0

    def Search(self, ctx: Any, q: str, opts: Any) -> List[Any]:
        from internal.derrors import Unsupported
        raise Unsupported

    def GetModulePackages(self, ctx: Any, module_path: str, version: str) -> List[Any]:
        mod, err = self.getModule(ctx, module_path, version)
        if err is not None or mod is None:
            return []
        return list(getattr(mod, "UnitMetas", []) or [])

    def GetSymbols(self, *args, **kwargs):
        return None

    def GetImportedBy(self, ctx: Any, unit: Any, limit: int) -> List[str]:
        from internal.derrors import Unsupported
        raise Unsupported

    def GetImportedByCount(self, ctx: Any, unit: Any) -> int:
        return 0


def New(opts: Options) -> FetchDataSource:
    return opts.New()


# Module-level helpers operating on a default-constructed datasource
# so that callers can dispatch by package name as in Go.
def GetUnitMeta(ds: FetchDataSource, *args, **kwargs):
    return ds.GetUnitMeta(*args, **kwargs)


def GetUnit(ds: FetchDataSource, *args, **kwargs):
    return ds.GetUnit(*args, **kwargs)


def GetLatestInfo(ds: FetchDataSource, *args, **kwargs):
    return ds.GetLatestInfo(*args, **kwargs)


def GetNestedModules(ds: FetchDataSource, *args, **kwargs):
    return ds.GetNestedModules(*args, **kwargs)


def GetVersionsForPath(ds: FetchDataSource, *args, **kwargs):
    return ds.GetVersionsForPath(*args, **kwargs)


def SearchSupport(ds: FetchDataSource):
    return ds.SearchSupport()


def Search(ds: FetchDataSource, *args, **kwargs):
    return ds.Search(*args, **kwargs)


def GetModulePackages(ds: FetchDataSource, *args, **kwargs):
    return ds.GetModulePackages(*args, **kwargs)


def GetSymbols(ds: FetchDataSource, *args, **kwargs):
    return ds.GetSymbols(*args, **kwargs)


def GetImportedBy(ds: FetchDataSource, *args, **kwargs):
    return ds.GetImportedBy(*args, **kwargs)


def GetImportedByCount(ds: FetchDataSource, *args, **kwargs):
    return ds.GetImportedByCount(*args, **kwargs)


__all__ = [
    "FetchDataSource",
    "Options",
    "New",
    "GetUnitMeta",
    "GetUnit",
    "GetLatestInfo",
    "GetNestedModules",
    "GetVersionsForPath",
    "SearchSupport",
    "Search",
    "GetModulePackages",
    "GetSymbols",
    "GetImportedBy",
    "GetImportedByCount",
    "maxCachedModules",
]
