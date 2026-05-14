"""Python port of internal/testenv/exec.go.

``MustHaveExecPath`` skips the current test when ``shutil.which(path)``
fails.
"""
from __future__ import annotations

import shutil
import threading
from typing import Any, Dict


_exec_paths: Dict[str, bool] = {}
_exec_paths_lock = threading.Lock()


def MustHaveExecPath(t: Any, path: str) -> None:
    with _exec_paths_lock:
        if path not in _exec_paths:
            _exec_paths[path] = shutil.which(path) is not None
        ok = _exec_paths[path]
    if not ok:
        from internal.testenv.testenv import _skip
        _skip(t, f"skipping test: {path}: not found in PATH")
