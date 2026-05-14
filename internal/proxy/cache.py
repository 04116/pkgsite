"""Python port of internal/proxy/cache.go.

In-memory cache for ``info``, ``mod``, and ``zip`` proxy responses keyed
by ``(modulePath, version)``. Mirrors Go's ``cache`` (one-element zip
cache + maps for the rest). Thread-safe.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple


_Key = Tuple[str, str]


@dataclass
class _Cache:
    _lock: threading.Lock = field(default_factory=threading.Lock)
    _info: Dict[_Key, Any] = field(default_factory=dict)
    _mod: Dict[_Key, bytes] = field(default_factory=dict)
    _zip_key: Optional[_Key] = None
    _zip_reader: Any = None

    def getInfo(self, modulePath: str, version: str) -> Any:
        with self._lock:
            return self._info.get((modulePath, version))

    def putInfo(self, modulePath: str, version: str, v: Any) -> None:
        with self._lock:
            self._info[(modulePath, version)] = v

    def getMod(self, modulePath: str, version: str) -> Optional[bytes]:
        with self._lock:
            return self._mod.get((modulePath, version))

    def putMod(self, modulePath: str, version: str, b: bytes) -> None:
        with self._lock:
            self._mod[(modulePath, version)] = b

    def getZip(self, modulePath: str, version: str) -> Any:
        with self._lock:
            if self._zip_key == (modulePath, version):
                return self._zip_reader
            return None

    def putZip(self, modulePath: str, version: str, reader: Any) -> None:
        with self._lock:
            self._zip_key = (modulePath, version)
            self._zip_reader = reader
