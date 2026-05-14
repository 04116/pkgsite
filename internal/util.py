"""Python port of internal/util.go.

Mirrors:
    ReadFileLines(filename) -> (lines, err)
    GOROOT() -> str
"""
from __future__ import annotations

import shutil
import subprocess
from typing import List, Optional, Tuple


def ReadFileLines(filename: str) -> Tuple[List[str], Optional[BaseException]]:
    """Read non-empty, non-comment lines from a file (whitespace stripped)."""
    try:
        with open(filename, "r", encoding="utf-8") as f:
            lines = []
            for raw in f:
                s = raw.strip()
                if not s or s.startswith("#"):
                    continue
                lines.append(s)
            return lines, None
    except OSError as e:
        return [], e


def GOROOT() -> str:
    """Return the value of GOROOT (via ``go env GOROOT``); empty string on failure."""
    go = shutil.which("go")
    if not go:
        return ""
    try:
        out = subprocess.check_output([go, "env", "GOROOT"], stderr=subprocess.DEVNULL)
        return out.decode("utf-8").strip()
    except (subprocess.CalledProcessError, OSError):
        return ""
