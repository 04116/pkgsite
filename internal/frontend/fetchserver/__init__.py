"""Aggregator for the ``internal.frontend.fetchserver`` package."""
from __future__ import annotations

import importlib.util
import os.path
import sys


_pkg_dir = os.path.dirname(__file__)


def _load_module(name: str, filename: str):
    """Load ``filename`` as a submodule under this package.

    The Go file ``404.go`` corresponds to a Python file whose name
    begins with a digit, which is not a valid identifier. We load it
    via :mod:`importlib.util` and expose it as ``not_found``.
    """
    full_name = f"{__name__}.{name}"
    if full_name in sys.modules:
        return sys.modules[full_name]
    spec = importlib.util.spec_from_file_location(
        full_name, os.path.join(_pkg_dir, filename),
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {filename!r}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[full_name] = mod
    spec.loader.exec_module(mod)
    return mod


_not_found = _load_module("not_found", "404.py")
ServePathNotFoundPage = _not_found.ServePathNotFoundPage
githubPathRedirect = _not_found.githubPathRedirect
pathNotFoundError = _not_found.pathNotFoundError
stdlibPathForShortcut = _not_found.stdlibPathForShortcut


from internal.frontend.fetchserver.fetch import (  # noqa: E402
    FetchServer,
    errModuleDoesNotExist,
    errPathDoesNotExistInModule,
    fetchAndPoll,
    fetchResult,
    fetchTimeout,
    pollEvery,
    statusNotFoundInVersionMap,
)


__all__ = [
    "FetchServer",
    "ServePathNotFoundPage",
    "errModuleDoesNotExist",
    "errPathDoesNotExistInModule",
    "fetchAndPoll",
    "fetchResult",
    "fetchTimeout",
    "githubPathRedirect",
    "pathNotFoundError",
    "pollEvery",
    "statusNotFoundInVersionMap",
    "stdlibPathForShortcut",
]
