"""Python port of internal/lru/lru.go.

LRU cache. The Go version is generic over key/value types; Python uses
duck typing, so this port simply accepts any hashable key and any value.
"""
from __future__ import annotations

import threading
from typing import Any, Generic, Hashable, Optional, Tuple, TypeVar


K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class _Entry(Generic[V]):
    __slots__ = ("lastUsed", "v")

    def __init__(self, last_used: int, v: V) -> None:
        self.lastUsed = last_used
        self.v = v


class Cache(Generic[K, V]):
    """LRU cache with a fixed maximum size."""

    def __init__(self, size: int) -> None:
        self._mu = threading.Lock()
        self._size = size
        self._entries: dict[K, _Entry[V]] = {}
        self._tick: int = 0

    def Get(self, k: K) -> Tuple[Optional[V], bool]:
        with self._mu:
            e = self._entries.get(k)
            if e is None:
                return None, False
            self._tick += 1
            e.lastUsed = self._tick
            return e.v, True

    def Put(self, k: K, v: V) -> None:
        with self._mu:
            existing = self._entries.get(k)
            if existing is None:
                if self._size < 1:
                    raise RuntimeError("attempting to insert into an uninitialized cache.")
                if len(self._entries) > self._size:
                    raise RuntimeError(
                        f"size of cache, {len(self._entries)}, has grown beyond size limit {self._size}"
                    )
                if len(self._entries) == self._size:
                    # Evict the least recently used entry.
                    oldest_key: Optional[K] = None
                    oldest_tick = float("inf")
                    for kk, ee in self._entries.items():
                        if ee.lastUsed <= oldest_tick:
                            oldest_tick = ee.lastUsed
                            oldest_key = kk
                    if oldest_key is not None:
                        del self._entries[oldest_key]
            self._tick += 1
            self._entries[k] = _Entry(self._tick, v)


def New(size: int) -> Cache:
    """Return a new ``Cache``. ``size`` must be positive."""
    if size < 1:
        raise ValueError(f"lru.New called with non-positive size {size}")
    return Cache(size)
