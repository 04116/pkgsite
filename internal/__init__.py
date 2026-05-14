"""Top-level ``internal`` package.

In the Go source, ``internal/*.go`` files (``experiment.go``, ``util.go``,
``request_info.go``, ``paths.go``, ``nonredist.go``, ``discovery.go``,
``unit.go``, ``symbol.go``, ``domain.go``, ``build_context.go``,
``datasource.go``, ``interfaces.go``, ``latest.go``) all belong to the
``package internal`` namespace. Their consumers write
``import "golang.org/x/pkgsite/internal"`` and then ``internal.Experiment``,
``internal.RequestInfo``, etc.

In Python, those file names collide with sibling subpackages of the same
name (e.g. ``internal/experiment.py`` is shadowed by
``internal/experiment/``). We work around the collision by loading the
top-level Go-package files directly with :mod:`importlib` and re-exporting
their public symbols here.
"""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
from typing import Any


_TOP_LEVEL_FILES = (
    "experiment.py",
    "util.py",
    "request_info.py",
    "discovery.py",
    "unit.py",
    "build_context.py",
    "latest.py",
    "domain.py",
    "paths.py",
    "symbol.py",
    "datasource.py",
    "interfaces.py",
    "nonredist.py",
    # Add more 1:1-mirrored top-level files as they get hand-translated.
)


def _load_module(path: Path, mod_name: str) -> Any:
    import sys
    spec = importlib.util.spec_from_file_location(mod_name, path)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod  # required for @dataclass to find module
    try:
        spec.loader.exec_module(mod)
    except Exception as e:
        sys.modules.pop(mod_name, None)
        return None
    return mod


_pkg_dir = Path(__file__).parent
for _filename in _TOP_LEVEL_FILES:
    _p = _pkg_dir / _filename
    if not _p.is_file():
        continue
    _mod_name = f"internal._toplevel_{_filename[:-3]}"
    _mod = _load_module(_p, _mod_name)
    if _mod is None:
        continue
    for _name in dir(_mod):
        if _name.startswith("_"):
            continue
        if _name in globals():
            continue  # don't override anything already provided
        globals()[_name] = getattr(_mod, _name)

del importlib, os, _pkg_dir, _TOP_LEVEL_FILES, _load_module, Path
for _n in ("_filename", "_p", "_mod_name", "_mod", "_name"):
    globals().pop(_n, None)
del _n
