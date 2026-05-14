"""Python port of internal/testenv/testenv.go.

``MustHaveExternalNetwork`` skips the current pytest test if the
environment can't (or shouldn't) reach the external network.
"""
from __future__ import annotations

import os
import sys
from typing import Any


def MustHaveExternalNetwork(t: Any = None) -> None:
    """Skip the calling test when external network access is disabled."""
    if sys.platform in ("emscripten", "wasi"):
        _skip(t, f"skipping test: no external network on {sys.platform}")
    if os.environ.get("GO_DISCOVERY_SHORT_TESTS") == "1":
        _skip(t, "skipping test: no external network in -short mode")


def _skip(t: Any, reason: str) -> None:
    if t is not None and hasattr(t, "Skipf"):
        t.Skipf(reason)
        return
    try:
        import pytest

        pytest.skip(reason)
    except ImportError:
        raise RuntimeError(reason)
