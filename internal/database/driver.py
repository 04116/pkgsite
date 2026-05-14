"""Python port of internal/database/driver.go.

The Go file registers a ``database/sql`` driver wrapped with the
OpenCensus ``ocsql`` shim. Python's ``psycopg`` does not use the
``database/sql`` driver registry, and there is no direct OpenCensus port
for psycopg. ``RegisterOCWrapper`` is therefore a no-op that returns the
original driver name unchanged so callers can continue to plumb a "wrapped"
name through the rest of the system.
"""
from __future__ import annotations

from typing import Any, Optional, Tuple


def RegisterOCWrapper(driver_name: str, *opts: Any) -> Tuple[str, Optional[BaseException]]:
    """Pretend to register an OpenCensus-wrapped driver and return its name."""
    return driver_name, None


class wrapOCDriver:  # pragma: no cover - structural placeholder
    """Placeholder mirroring Go ``wrapOCDriver`` (no-op in Python)."""

    def __init__(self, underlying: Any = None, opts: Any = None) -> None:
        self.underlying = underlying
        self.opts = opts


class wrapConn:  # pragma: no cover - structural placeholder
    """Placeholder mirroring Go ``wrapConn`` (no-op in Python)."""

    def __init__(self, underlying: Any = None, oc: Any = None) -> None:
        self.underlying = underlying
        self.oc = oc
