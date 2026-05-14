"""Python port of internal/testing/fakedatasource/fakedatasource.go.

In-memory ``DataSource`` for tests. Mirrors the Go ``FakeDataSource``
API: callers insert modules via ``InsertModule`` / ``MustInsertModule``
and then exercise ``GetUnitMeta`` / ``GetUnit`` / ``Search`` / etc.
"""
from __future__ import annotations

import dataclasses
import logging
from typing import Any, Dict, List, Optional, Tuple


_log = logging.getLogger("pkgsite.fakedatasource")


def _err_not_implemented() -> Exception:
    try:
        from internal.derrors import Unsupported
        return RuntimeError("not implemented: %s" % Unsupported)
    except ImportError:
        return RuntimeError("not implemented")


def _not_found() -> Exception:
    try:
        from internal.derrors import NotFound
        return NotFound
    except ImportError:
        return KeyError("not found")


def _compare_licenses_key(meta: Any) -> Tuple[int, str]:
    fp = getattr(meta, "FilePath", "")
    return (-len(fp.split("/")), fp)


def _same_license(a: Any, b: Any) -> bool:
    return getattr(a, "FilePath", None) == getattr(b, "FilePath", None)


def _v1_path(path: str, module_path: str) -> str:
    try:
        from internal import V1Path
        return V1Path(path, module_path)
    except (ImportError, AttributeError):
        if module_path == "std":
            return path
        # Strip /vN suffix from module path
        import re
        m = re.match(r"^(.*)/v\d+$", module_path)
        prefix = m.group(1) if m else module_path
        if path == module_path:
            return prefix
        if path.startswith(module_path + "/"):
            return prefix + path[len(module_path):]
        return path


def _semver_compare(a: str, b: str) -> int:
    try:
        from internal.version import ForSorting
        ka, kb = ForSorting(a), ForSorting(b)
        return (ka > kb) - (ka < kb)
    except (ImportError, AttributeError):
        return (a > b) - (a < b)


def _is_pseudo(v: str) -> bool:
    try:
        from internal.version import IsPseudo
        return IsPseudo(v)
    except (ImportError, AttributeError):
        return False


def _later(a: str, b: str) -> bool:
    return _semver_compare(a, b) > 0


class FakeDataSource:
    def __init__(self) -> None:
        self.modules: Dict[Tuple[str, str], Any] = {}
        self.importedBy: Dict[str, List[str]] = {}

    # --- inserts ---

    def MustInsertModule(self, t: Any, m: Any) -> None:
        _is_latest, err = self.InsertModule(None, m, None)
        if err is not None and t is not None:
            t.fatal(f"error returned by InsertModule: {err}")

    def MustInsertModuleGoMod(self, ctx: Any, t: Any, m: Any, _gomod: str) -> None:
        self.MustInsertModule(t, m)

    def InsertModule(self, ctx: Any, m: Any, lmv: Any) -> Tuple[bool, Optional[BaseException]]:
        if lmv is not None:
            return False, _err_not_implemented()
        if m is None:
            return False, ValueError("nil module")

        for u in getattr(m, "Units", []) or []:
            self._populate_unit_subdirectories(u, m)
            licenses = getattr(u, "Licenses", None)
            if licenses:
                licenses.sort(key=_compare_licenses_key)
                u.LicenseContents = []
                for ul in licenses:
                    for ml in getattr(m, "Licenses", []) or []:
                        if _same_license(ul, getattr(ml, "Metadata", ml)):
                            u.LicenseContents.append(ml)
            for pkg in getattr(u, "Imports", []) or []:
                self.importedBy.setdefault(pkg, []).append(u.Path)

        self.modules[(m.ModulePath, m.Version)] = m
        latest = self._get_latest_module(m.ModulePath)
        return (m is latest), None

    def UpsertVersionMap(self, ctx: Any, vm: Any) -> Optional[BaseException]:
        return _err_not_implemented()

    # --- read API ---

    def GetNestedModules(self, ctx: Any, module_path: str) -> Tuple[List[Any], Optional[BaseException]]:
        latest: Dict[str, Any] = {}
        for mod in self.modules.values():
            mp = mod.ModulePath
            if mp != module_path and not mp.startswith(module_path + "/"):
                continue
            prefix = mp
            cur = latest.get(prefix)
            if cur is None or _later(mod.Version, cur.Version):
                latest[prefix] = mod.ModuleInfo if hasattr(mod, "ModuleInfo") else mod
        infos = sorted(latest.values(), key=lambda x: getattr(x, "ModulePath", ""))
        return infos, None

    def GetUnit(self, ctx: Any, um: Any, fields: int = 0, bc: Any = None) -> Tuple[Optional[Any], Optional[BaseException]]:
        m = self._get_module(um.ModulePath, um.Version)
        if m is None:
            return None, _not_found()
        u = self._find_unit(m, um.Path)
        if u is None:
            return None, _not_found()
        return u, None

    def GetUnitMeta(self, ctx: Any, path: str, requested_module_path: str,
                        requested_version: str) -> Tuple[Optional[Any], Optional[BaseException]]:
        mod = self._find_module(path, requested_module_path, requested_version)
        if mod is None:
            return None, _not_found()
        unit = self._find_unit(mod, path)
        if unit is None:
            return None, _not_found()
        # Build a minimal UnitMeta from the module info.
        try:
            from internal import UnitMeta
            um = UnitMeta(Path=path, ModuleInfo=mod.ModuleInfo, Name=unit.Name)
        except (ImportError, AttributeError, TypeError):
            class _UM:
                pass
            um = _UM()
            um.Path = path
            um.ModulePath = mod.ModulePath
            um.Version = mod.Version
            um.Name = getattr(unit, "Name", "")
        return um, None

    def GetModuleReadme(self, ctx: Any, module_path: str,
                            resolved_version: str) -> Tuple[Optional[Any], Optional[BaseException]]:
        mod = self._get_module(module_path, resolved_version)
        if mod is None:
            return None, _not_found()
        u = self._find_unit(mod, module_path)
        if u is None:
            return None, None
        return getattr(u, "Readme", None), None

    def GetLatestInfo(self, ctx: Any, unit_path: str, module_path: str,
                          latest_unit_meta: Any) -> Tuple[Any, Optional[BaseException]]:
        latest = self._get_latest_module(module_path)
        if latest is None:
            return None, _not_found()
        try:
            from internal import LatestInfo
            info = LatestInfo(
                MinorVersion=latest.Version,
                MinorModulePath=latest.ModulePath,
                UnitExistsAtMinor=any(u.Path == unit_path for u in getattr(latest, "Units", []) or []),
                MajorModulePath=latest.ModulePath,
                MajorUnitPath=latest.ModulePath,
            )
        except (ImportError, AttributeError, TypeError):
            info = {
                "MinorVersion": latest.Version,
                "MinorModulePath": latest.ModulePath,
                "MajorModulePath": latest.ModulePath,
                "MajorUnitPath": latest.ModulePath,
                "UnitExistsAtMinor": any(u.Path == unit_path for u in getattr(latest, "Units", []) or []),
            }
        return info, None

    def GetModulePackages(self, ctx: Any, module_path: str, version: str) -> Tuple[List[Any], Optional[BaseException]]:
        m = self._get_module(module_path, version)
        if m is None:
            return [], _not_found()
        pkgs: List[Any] = []
        for u in getattr(m, "Units", []) or []:
            if not callable(getattr(u, "IsPackage", None)) or u.IsPackage():
                synopsis = ""
                docs = getattr(u, "Documentation", None) or []
                if docs:
                    synopsis = getattr(docs[0], "Synopsis", "") or ""
                try:
                    from internal import PackageMeta
                    pkgs.append(PackageMeta(
                        Path=u.Path, Name=u.Name, Synopsis=synopsis,
                        IsRedistributable=getattr(u, "IsRedistributable", False),
                        Licenses=getattr(u, "Licenses", None) or [],
                    ))
                except (ImportError, AttributeError, TypeError):
                    pkgs.append({
                        "Path": u.Path,
                        "Name": getattr(u, "Name", ""),
                        "Synopsis": synopsis,
                        "IsRedistributable": getattr(u, "IsRedistributable", False),
                        "Licenses": getattr(u, "Licenses", None) or [],
                    })
        pkgs.sort(key=lambda p: getattr(p, "Path", p.get("Path") if isinstance(p, dict) else ""))
        return pkgs, None

    def GetSymbols(self, ctx: Any, pkg_path: str, module_path: str, version: str,
                       bc: Any = None) -> Tuple[Optional[List[Any]], Optional[BaseException]]:
        m = self._get_module(module_path, version)
        if m is None:
            return None, _not_found()
        u = self._find_unit(m, pkg_path)
        if u is None:
            return None, _not_found()
        docs = getattr(u, "Documentation", None) or []
        if not docs:
            return [], None
        return getattr(docs[0], "API", None) or [], None

    def SearchSupport(self) -> int:
        try:
            from internal import FullSearch
            return FullSearch
        except (ImportError, AttributeError):
            return 1

    def Search(self, ctx: Any, q: str, opts: Any = None) -> Tuple[List[Any], Optional[BaseException]]:
        terms = q.split()
        results: List[Any] = []
        for m in self.modules.values():
            for u in getattr(m, "Units", []) or []:
                synopsis = "".join(getattr(d, "Synopsis", "") or "" for d in (getattr(u, "Documentation", None) or []))
                if terms and not all(t in synopsis for t in terms):
                    continue
                results.append({
                    "Name": getattr(u, "Name", ""),
                    "PackagePath": u.Path,
                    "ModulePath": m.ModulePath,
                    "Version": m.Version,
                    "Synopsis": synopsis,
                    "CommitTime": getattr(m, "CommitTime", None),
                    "Licenses": [t for lic in (getattr(u, "Licenses", None) or [])
                                 for t in (getattr(lic, "Types", None) or [])],
                })
        max_count = getattr(opts, "MaxResultCount", 0) if opts is not None else 0
        total = len(results)
        if max_count and total > max_count:
            total = max_count
        for r in results:
            r["NumResults"] = total
        return results, None

    def IsExcluded(self, ctx: Any, path: str, version: str) -> bool:
        return False

    def GetImportedBy(self, ctx: Any, pkg_path: str, module_path: str, start: str,
                          limit: int) -> Tuple[List[str], Optional[BaseException]]:
        paths = sorted(self.importedBy.get(pkg_path, []))
        out: List[str] = []
        for p in paths:
            if p < start:
                continue
            if out and out[-1] == p:
                continue
            out.append(p)
            if len(out) == limit:
                break
        return out, None

    def GetImportedByCount(self, ctx: Any, pkg_path: str, module_path: str) -> Tuple[int, Optional[BaseException]]:
        return len(self.importedBy.get(pkg_path, [])), None

    def GetLatestMajorPathForV1Path(self, ctx: Any, v1path: str) -> Tuple[str, int, Optional[BaseException]]:
        return "", 0, _err_not_implemented()

    def GetStdlibPathsWithSuffix(self, ctx: Any, suffix: str) -> Tuple[Optional[List[str]], Optional[BaseException]]:
        return None, _err_not_implemented()

    def GetSymbolHistory(self, ctx: Any, package_path: str, module_path: str) -> Tuple[Any, Optional[BaseException]]:
        try:
            from internal import SymbolHistory
            return SymbolHistory(), None
        except (ImportError, AttributeError):
            return {"Symbols": {}}, None

    def GetVersionMap(self, ctx: Any, module_path: str, requested_version: str) -> Tuple[Optional[Any], Optional[BaseException]]:
        return None, _err_not_implemented()

    def GetVersionMaps(self, ctx: Any, paths: List[str], requested_version: str) -> Tuple[Optional[List[Any]], Optional[BaseException]]:
        return None, _err_not_implemented()

    def GetVersionsForPath(self, ctx: Any, path: str) -> Tuple[List[Any], Optional[BaseException]]:
        target_v1: Optional[str] = None
        for m in self.modules.values():
            if self._find_unit(m, path) is not None:
                target_v1 = _v1_path(path, m.ModulePath)
                break
        if not target_v1:
            return [], None
        infos: List[Any] = []
        for m in self.modules.values():
            for u in getattr(m, "Units", []) or []:
                if _v1_path(u.Path, m.ModulePath) == target_v1:
                    infos.append(m.ModuleInfo if hasattr(m, "ModuleInfo") else m)
                    break

        non_pseudo = [info for info in infos if not _is_pseudo(info.Version)]
        chosen = non_pseudo or infos
        chosen.sort(key=lambda mi: mi.Version, reverse=True)
        if not non_pseudo and len(chosen) > 10:
            chosen = chosen[:10]
        return chosen, None

    # --- helpers ---

    def _find_module(self, pkg_path: str, module_path: str, version: str):
        if module_path and module_path != "<unknown>":
            return self._get_module(module_path, version)
        pkg_path = pkg_path.lstrip("/")
        candidates = [pkg_path]
        if "/" in pkg_path:
            candidates += [pkg_path.rsplit("/", i)[0] for i in range(1, pkg_path.count("/") + 1)]
        for cm in candidates:
            mod = self._get_module(cm, version)
            if mod is not None:
                return mod
        return None

    def _get_module(self, module_path: str, vers: str):
        if vers == "latest":
            return self._get_latest_module(module_path)
        return self.modules.get((module_path, vers))

    def _get_latest_module(self, module_path: str):
        latest_version: str = ""
        latest_module: Any = None
        for (mp, v), mod in self.modules.items():
            if mp != module_path:
                continue
            if not latest_version or _later(v, latest_version):
                latest_version = v
                latest_module = mod
        return latest_module

    def _find_unit(self, m: Any, path: str):
        for u in getattr(m, "Units", []) or []:
            if u.Path == path:
                return u
        return None

    def _populate_unit_subdirectories(self, u: Any, m: Any) -> None:
        prefix = u.Path + "/"
        subs = []
        for u2 in getattr(m, "Units", []) or []:
            if not (u2.Path.startswith(prefix) or u.Path == "std"):
                continue
            synopsis = ""
            docs = getattr(u2, "Documentation", None) or []
            if docs:
                synopsis = getattr(docs[0], "Synopsis", "") or ""
            try:
                from internal import PackageMeta
                subs.append(PackageMeta(
                    Path=u2.Path, Name=getattr(u2, "Name", ""), Synopsis=synopsis,
                    IsRedistributable=getattr(u2, "IsRedistributable", False),
                    Licenses=getattr(u2, "Licenses", None) or [],
                ))
            except (ImportError, AttributeError, TypeError):
                subs.append({"Path": u2.Path, "Name": getattr(u2, "Name", ""), "Synopsis": synopsis})
        if subs:
            u.Subdirectories = subs


def New() -> FakeDataSource:
    return FakeDataSource()


# Module-level shims so callers can mimic Go's package-function dispatch.
def MustInsertModule(t: Any, m: Any) -> None:
    """Convenience wrapper: requires a FakeDataSource instance via attribute access."""
    raise TypeError("call ds.MustInsertModule(t, m) on a FakeDataSource instance")


def InsertModule(ds: FakeDataSource, *args, **kwargs):
    return ds.InsertModule(*args, **kwargs)


def GetNestedModules(ds: FakeDataSource, *args, **kwargs):
    return ds.GetNestedModules(*args, **kwargs)


def GetUnit(ds: FakeDataSource, *args, **kwargs):
    return ds.GetUnit(*args, **kwargs)


def GetUnitMeta(ds: FakeDataSource, *args, **kwargs):
    return ds.GetUnitMeta(*args, **kwargs)


def GetModuleReadme(ds: FakeDataSource, *args, **kwargs):
    return ds.GetModuleReadme(*args, **kwargs)


def GetLatestInfo(ds: FakeDataSource, *args, **kwargs):
    return ds.GetLatestInfo(*args, **kwargs)


def GetModulePackages(ds: FakeDataSource, *args, **kwargs):
    return ds.GetModulePackages(*args, **kwargs)


def GetSymbols(ds: FakeDataSource, *args, **kwargs):
    return ds.GetSymbols(*args, **kwargs)


def SearchSupport(ds: FakeDataSource):
    return ds.SearchSupport()


def Search(ds: FakeDataSource, *args, **kwargs):
    return ds.Search(*args, **kwargs)


def IsExcluded(ds: FakeDataSource, *args, **kwargs):
    return ds.IsExcluded(*args, **kwargs)


def GetImportedBy(ds: FakeDataSource, *args, **kwargs):
    return ds.GetImportedBy(*args, **kwargs)


def GetImportedByCount(ds: FakeDataSource, *args, **kwargs):
    return ds.GetImportedByCount(*args, **kwargs)


def GetLatestMajorPathForV1Path(ds: FakeDataSource, *args, **kwargs):
    return ds.GetLatestMajorPathForV1Path(*args, **kwargs)


def GetStdlibPathsWithSuffix(ds: FakeDataSource, *args, **kwargs):
    return ds.GetStdlibPathsWithSuffix(*args, **kwargs)


def GetSymbolHistory(ds: FakeDataSource, *args, **kwargs):
    return ds.GetSymbolHistory(*args, **kwargs)


def GetVersionMap(ds: FakeDataSource, *args, **kwargs):
    return ds.GetVersionMap(*args, **kwargs)


def GetVersionMaps(ds: FakeDataSource, *args, **kwargs):
    return ds.GetVersionMaps(*args, **kwargs)


def GetVersionsForPath(ds: FakeDataSource, *args, **kwargs):
    return ds.GetVersionsForPath(*args, **kwargs)


def UpsertVersionMap(ds: FakeDataSource, *args, **kwargs):
    return ds.UpsertVersionMap(*args, **kwargs)


__all__ = [
    "FakeDataSource",
    "New",
    "InsertModule",
    "MustInsertModule",
    "GetNestedModules",
    "GetUnit",
    "GetUnitMeta",
    "GetModuleReadme",
    "GetLatestInfo",
    "GetModulePackages",
    "GetSymbols",
    "SearchSupport",
    "Search",
    "IsExcluded",
    "GetImportedBy",
    "GetImportedByCount",
    "GetLatestMajorPathForV1Path",
    "GetStdlibPathsWithSuffix",
    "GetSymbolHistory",
    "GetVersionMap",
    "GetVersionMaps",
    "GetVersionsForPath",
    "UpsertVersionMap",
]
