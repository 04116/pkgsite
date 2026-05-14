"""Python port of internal/frontend/latest_version.go."""
from __future__ import annotations

import logging
from typing import Any

import internal as _internal
from internal.frontend.versions import LinkVersion


_log = logging.getLogger("pkgsite.frontend.latest_version")


def GetLatestInfo(server: Any, ctx: Any, unitPath: str, modulePath: str,
                    latestUnitMeta: Any) -> Any:
    """Look up the latest version info for ``unitPath``.

    Mirrors ``(*Server).GetLatestInfo`` from the Go source. The
    underlying DataSource may not implement this method in the current
    Python port — in which case a default :class:`internal.LatestInfo`
    value is returned.
    """
    LatestInfo = getattr(_internal, "LatestInfo", None)
    empty = LatestInfo() if LatestInfo is not None else None

    ds = None
    try:
        ds = server.getDataSource(ctx)
    except BaseException as e:  # pragma: no cover — defensive
        _log.error("Server.GetLatestInfo: data source unavailable: %s", e)
        return empty
    if ds is None:
        return empty
    if not hasattr(ds, "GetLatestInfo"):
        return empty
    try:
        latest = ds.GetLatestInfo(ctx, unitPath, modulePath, latestUnitMeta)
    except BaseException as e:
        _log.error("Server.GetLatestInfo: %s", e)
        return empty
    if latest is not None and getattr(latest, "MinorModulePath", "") and getattr(latest, "MinorVersion", ""):
        latest.MinorVersion = LinkVersion(
            latest.MinorModulePath, latest.MinorVersion, latest.MinorVersion,
        )
    return latest


def install(server_cls):
    """Attach GetLatestInfo to the Server class."""
    server_cls.GetLatestInfo = lambda self, ctx, unitPath, modulePath, latestUnitMeta: GetLatestInfo(
        self, ctx, unitPath, modulePath, latestUnitMeta
    )


__all__ = ["GetLatestInfo", "install"]
