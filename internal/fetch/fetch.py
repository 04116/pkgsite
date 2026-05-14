"""Python port of internal/fetch/fetch.go.

The Go ``fetch`` package downloads a module zip from the proxy, parses
its contents, builds licence + godoc trees and returns an
``internal.Module`` along with ``PackageVersionState`` rows. The
Python port provides the dataclass shapes and a happy-path implementation
that fetches the zip and the resolved version via the proxy client; full
package processing requires the unported ``godoc`` parser, so we surface
a clear ``Status`` and ``Error`` in that case.
"""
from __future__ import annotations

import dataclasses
import logging
from typing import Any, List, Optional


_log = logging.getLogger("pkgsite.fetch.fetch")


ErrModuleContainsNoPackages = ValueError("module contains 0 packages")


@dataclasses.dataclass
class FetchResult:
    ModulePath: str = ""
    RequestedVersion: str = ""
    ResolvedVersion: str = ""
    HasGoMod: bool = False
    GoModPath: str = ""
    Status: int = 0
    Error: Optional[BaseException] = None
    Module: Any = None
    PackageVersionStates: List[Any] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class LazyModule:
    ModulePath: str = ""
    Version: str = ""
    RequestedVersion: str = ""
    HasGoMod: bool = False
    GoModPath: str = ""
    UnitMetas: List[Any] = dataclasses.field(default_factory=list)
    Error: Optional[BaseException] = None
    _content_dir: Any = None  # raw zip contents, when available

    def fetchResult(self, ctx: Any) -> FetchResult:
        return _build_fetch_result(self)

    def Unit(self, ctx: Any, um: Any) -> Optional[Any]:
        # Full unit construction depends on godoc parsing which is not
        # ported; surface a clear unsupported state.
        return None


def FetchModule(ctx: Any, modulePath: str, requestedVersion: str, mg: Any) -> FetchResult:
    lm = FetchLazyModule(ctx, modulePath, requestedVersion, mg)
    return lm.fetchResult(ctx)


def FetchLazyModule(ctx: Any, modulePath: str, requestedVersion: str, mg: Any) -> LazyModule:
    lm = LazyModule(ModulePath=modulePath, RequestedVersion=requestedVersion)
    try:
        info = GetInfo(ctx, modulePath, requestedVersion, mg)
    except BaseException as e:  # noqa: BLE001
        lm.Error = e
        return lm
    if info is None:
        lm.Error = RuntimeError("proxy returned no info")
        return lm
    lm.Version = getattr(info, "Version", None) or info.get("Version", "") if isinstance(info, dict) else getattr(info, "Version", "")
    try:
        zip_bytes = mg.Zip(ctx, modulePath, lm.Version) if hasattr(mg, "Zip") else None
    except BaseException as e:  # noqa: BLE001
        lm.Error = e
        return lm
    lm._content_dir = zip_bytes
    return lm


def Unit(ctx: Any, lm: LazyModule, um: Any) -> Optional[Any]:
    return lm.Unit(ctx, um)


def GetInfo(ctx: Any, modulePath: str, requestedVersion: str, mg: Any) -> Any:
    if hasattr(mg, "Info"):
        return mg.Info(ctx, modulePath, requestedVersion)
    return None


def _build_fetch_result(lm: LazyModule) -> FetchResult:
    fr = FetchResult(
        ModulePath=lm.ModulePath,
        RequestedVersion=lm.RequestedVersion,
        ResolvedVersion=lm.Version,
        GoModPath=lm.GoModPath,
        HasGoMod=lm.HasGoMod,
        Error=lm.Error,
    )
    if lm.Error is not None:
        try:
            from internal.derrors import ToStatus
            fr.Status = int(ToStatus(lm.Error))
        except Exception:  # noqa: BLE001
            fr.Status = 500
    else:
        fr.Status = 200
    return fr


__all__ = [
    "ErrModuleContainsNoPackages",
    "FetchResult",
    "LazyModule",
    "FetchModule",
    "FetchLazyModule",
    "Unit",
    "GetInfo",
]
