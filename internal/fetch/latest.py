"""Python port of internal/fetch/latest.go."""
from __future__ import annotations

import logging
from typing import Any, Callable, Optional, Tuple

import internal as _internal
from internal import stdlib as _stdlib
from internal import version as _version


_log = logging.getLogger("pkgsite.fetch.latest")


def hasGoModFile(content_dir: Any) -> bool:
    """Return True if ``content_dir`` contains a ``go.mod`` file.

    ``content_dir`` may be a filesystem path string or a dict-like
    mapping used by tests.
    """
    if hasattr(content_dir, "namelist"):
        return any(name.endswith("/go.mod") or name == "go.mod"
                    for name in content_dir.namelist())
    if isinstance(content_dir, dict):
        return any(k == "go.mod" or k.endswith("/go.mod") for k in content_dir)
    if isinstance(content_dir, str):
        import os.path
        return os.path.isfile(os.path.join(content_dir, "go.mod"))
    return False


def LatestModuleVersions(ctx: Any, modulePath: str, prox: Any,
                            hasGoMod: Optional[Callable[[str], Tuple[bool, Optional[BaseException]]]]
                            ) -> Tuple[Optional[Any], Optional[BaseException]]:
    """Fetch the raw + cooked latest versions for ``modulePath``.

    Mirrors the Go implementation. Requires a :class:`internal.proxy.Client`
    instance for ``prox``. For the stdlib path, falls back to
    :func:`internal.stdlib.Versions` (which raises ``NotImplementedError``
    in the Python port today; the caller should handle that).
    """
    if modulePath == _stdlib.ModulePath:
        try:
            vs = _stdlib.Versions()  # type: ignore[attr-defined]
        except (NotImplementedError, AttributeError):
            return None, RuntimeError("stdlib.Versions not implemented in Python port")
        if not vs:
            return None, RuntimeError("no versions for stdlib")
        latest_of = getattr(_version, "LatestOf", None)
        latest = latest_of(vs) if latest_of else (vs[-1] if vs else "")
        if not latest:
            return None, RuntimeError("no versions for stdlib")
        try:
            return _internal.NewLatestModuleVersions(
                modulePath, latest, latest, "", b"module std",
            )
        except BaseException as e:
            return None, e

    # Non-stdlib path: consult the proxy.
    try:
        versions, err = prox.Versions(ctx, modulePath)
    except BaseException as e:
        return None, e
    if err is not None:
        return None, err
    versions = list(versions or [])
    try:
        info, info_err = prox.Info(ctx, modulePath, getattr(_version, "Latest", "latest"))
    except BaseException as e:
        info, info_err = None, e
    if info_err is None and info is not None:
        versions.append(info.Version)
    if not versions:
        return None, None

    # Sort by semver descending and pick the latest.
    try:
        cmp_fn = getattr(_version, "_semver_compare", None)
        if cmp_fn is not None:
            import functools
            versions.sort(key=functools.cmp_to_key(cmp_fn), reverse=True)
        else:
            versions.sort(reverse=True)
    except BaseException:
        versions.sort(reverse=True)
    raw_latest = versions[0]
    try:
        mod_bytes, mod_err = prox.Mod(ctx, modulePath, raw_latest)
    except BaseException as e:
        mod_bytes, mod_err = None, e
    if mod_err is not None or not mod_bytes:
        _log.warning("proxy.Mod(%s, %s): %s", modulePath, raw_latest, mod_err)
        mod_bytes = f"module {modulePath}".encode("utf-8")
    try:
        lmv, err = _internal.NewLatestModuleVersions(
            modulePath, raw_latest, raw_latest, "", mod_bytes,
        )
    except BaseException as e:
        return None, e
    return lmv, err


__all__ = ["LatestModuleVersions", "hasGoModFile"]
