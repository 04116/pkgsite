"""Top-level ``cmd/`` package.

The Python port keeps the same folder layout as the Go source, which means
this directory is named ``cmd/``. Python's standard library, however, also
ships a top-level module called ``cmd`` (the line-oriented command
interpreter framework used by ``pdb``).

Without intervention, our package would shadow the stdlib module and any
unrelated code that does ``import cmd`` (notably ``pdb``, which is imported
by ``pytest`` during configuration) would break with ``AttributeError:
module 'cmd' has no attribute 'Cmd'``.

To stay compatible we load the stdlib ``cmd.py`` under a private name and
re-export its public symbols into this package namespace. Subpackages such
as ``cmd.frontend`` and ``cmd.internal`` continue to work unchanged.
"""
from __future__ import annotations

import importlib.util
import os
import sys
import sysconfig

_stdlib_dir = sysconfig.get_path("stdlib")
_stdlib_cmd_path = os.path.join(_stdlib_dir, "cmd.py")

if os.path.isfile(_stdlib_cmd_path):
    _spec = importlib.util.spec_from_file_location("_pkgsite_stdlib_cmd", _stdlib_cmd_path)
    if _spec is not None and _spec.loader is not None:
        _stdlib_cmd = importlib.util.module_from_spec(_spec)
        sys.modules.setdefault("_pkgsite_stdlib_cmd", _stdlib_cmd)
        _spec.loader.exec_module(_stdlib_cmd)
        for _name in dir(_stdlib_cmd):
            if not _name.startswith("_") and _name not in globals():
                globals()[_name] = getattr(_stdlib_cmd, _name)

del importlib, os, sys, sysconfig
