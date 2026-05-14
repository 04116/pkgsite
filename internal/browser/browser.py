"""Python port of internal/browser/browser.go.

Utilities for interacting with users' browsers. Mirrors the Go file:

- Commands() -> list of candidate command argv lists
- Open(url)  -> True iff one of the candidates appeared to launch successfully
"""
from __future__ import annotations

import os
import platform
import subprocess
import time
from typing import List


def Commands() -> List[List[str]]:
    """Return a list of possible argv lists to use to open a URL."""
    cmds: List[List[str]] = []
    exe = os.environ.get("BROWSER", "")
    if exe:
        cmds.append([exe])

    system = platform.system().lower()
    if system == "darwin":
        cmds.append(["/usr/bin/open"])
    elif system == "windows":
        cmds.append(["cmd", "/c", "start"])
    else:
        if os.environ.get("DISPLAY"):
            cmds.append(["xdg-open"])

    cmds.extend([
        ["chrome"],
        ["google-chrome"],
        ["chromium"],
        ["firefox"],
    ])
    return cmds


def Open(url: str) -> bool:
    """Try to open ``url`` in a browser; return True on apparent success."""
    for args in Commands():
        try:
            proc = subprocess.Popen(args + [url],
                                    stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL)
        except (FileNotFoundError, PermissionError, OSError):
            continue
        if _appears_successful(proc, 3.0):
            return True
    return False


def _appears_successful(proc: subprocess.Popen, timeout: float) -> bool:
    """Mirror appearsSuccessful: timeout means assumed-good, clean exit means good."""
    deadline = time.monotonic() + timeout
    while True:
        rc = proc.poll()
        if rc is not None:
            return rc == 0
        if time.monotonic() >= deadline:
            return True
        time.sleep(0.05)
