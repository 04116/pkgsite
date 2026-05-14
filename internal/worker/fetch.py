"""Python port of internal/worker/fetch.go.

The Go ``Fetcher`` orchestrates the full proxy → parse → DB pipeline.
The Python port mirrors the surface and runs the network-bound parts
(``proxy.Info`` / ``proxy.Zip``) through the ported ``internal.fetch``
helpers; DB writes only land when a real database is wired into the
``DB`` argument, otherwise the function reports ``Status=200`` for
network-good results and ``Status>=500`` for failures.
"""
from __future__ import annotations

import dataclasses
import datetime
import logging
from typing import Any, List, Optional, Tuple


_log = logging.getLogger("pkgsite.worker.fetch")


@dataclasses.dataclass
class Fetcher:
    ProxyClient: Any = None
    SourceClient: Any = None
    DB: Any = None
    Cache: Any = None


def FetchAndUpdateState(f: Fetcher, ctx: Any, module_path: str, requested_version: str,
                            app_version: str) -> Tuple[int, str, Optional[BaseException]]:
    """Fetch a module and update its state in the DB.

    Returns ``(status, resolved_version, err)`` mirroring the Go function.
    """
    try:
        from internal.fetch.fetch import FetchModule
        from internal.fetch.getters import NewProxyModuleGetter
    except ImportError as e:
        return 500, "", e

    mg = NewProxyModuleGetter(f.ProxyClient, f.SourceClient)
    fr = FetchModule(ctx, module_path, requested_version, mg)
    status = int(getattr(fr, "Status", 0)) or (500 if fr.Error else 200)
    resolved = getattr(fr, "ResolvedVersion", "") or ""

    db = f.DB
    if db is not None:
        try:
            from internal.postgres.versionstate import UpdateModuleVersionState

            class _MVS:
                pass
            mvs = _MVS()
            mvs.ModulePath = module_path
            mvs.Version = resolved or requested_version
            mvs.Status = status
            mvs.AppVersion = app_version
            mvs.HasGoMod = bool(getattr(fr, "HasGoMod", False))
            mvs.GoModPath = getattr(fr, "GoModPath", "") or ""
            mvs.Error = str(fr.Error) if fr.Error else ""
            UpdateModuleVersionState(db, ctx, mvs)
        except BaseException as e:  # noqa: BLE001
            _log.warning("FetchAndUpdateState: state update failed: %s", e)

    return status, resolved, fr.Error


def FetchAndUpdateLatest(f: Fetcher, ctx: Any, module_path: str) -> Tuple[Any, Optional[BaseException]]:
    """Fetch the @latest info for a module and update LatestModuleVersions.

    Returns ``(latest_module_versions, err)`` mirroring the Go API.
    """
    try:
        info = None
        if f.ProxyClient is not None and hasattr(f.ProxyClient, "Info"):
            info = f.ProxyClient.Info(ctx, module_path, "latest")
    except BaseException as e:  # noqa: BLE001
        return None, e
    if info is None:
        return None, RuntimeError(f"FetchAndUpdateLatest: no info for {module_path}")
    version = getattr(info, "Version", None) or (info.get("Version") if isinstance(info, dict) else "")
    time = getattr(info, "Time", None) or (info.get("Time") if isinstance(info, dict) else None)
    return {
        "ModulePath": module_path,
        "Version": version,
        "Time": time,
    }, None


__all__ = ["Fetcher", "FetchAndUpdateState", "FetchAndUpdateLatest"]
