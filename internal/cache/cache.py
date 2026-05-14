"""Python port of internal/cache/cache.go.

Redis-backed page cache for pkgsite.

Mirrors the Go API: Cache, New, Get, Put, Clear, Delete, DeletePrefix.
Operates on the synchronous ``redis-py`` client (mirroring the Go
``go-redis`` client). The Go ``ctx`` argument is preserved for signature
parity, even though redis-py drives I/O synchronously.
"""
from __future__ import annotations

import datetime
from typing import Any, List, Optional, Tuple

try:
    import redis as _redis
except ImportError:  # pragma: no cover - dep is in pyproject.toml
    _redis = None  # type: ignore[assignment]


scanCount = 100  # mirrors var scanCount in Go (mutable for testing)


class Cache:
    """Redis-based cache."""

    def __init__(self, client: Any) -> None:
        self._client = client

    def Get(self, ctx: Any, key: str) -> Tuple[Optional[bytes], Optional[BaseException]]:
        try:
            val = self._client.get(key)
        except BaseException as e:
            return None, e
        if val is None:
            return None, None
        if isinstance(val, str):
            val = val.encode("utf-8")
        return val, None

    def Put(self, ctx: Any, key: str, data: bytes, ttl: datetime.timedelta) -> Optional[BaseException]:
        try:
            self._client.set(key, data, ex=int(ttl.total_seconds()) if ttl else None)
            return None
        except BaseException as e:
            return e

    def Clear(self, ctx: Any) -> Optional[BaseException]:
        try:
            self._client.flushall()
            return None
        except BaseException as e:
            return e

    def Delete(self, ctx: Any, *keys: str) -> Optional[BaseException]:
        if not keys:
            return None
        try:
            self._client.unlink(*keys)
            return None
        except BaseException as e:
            return e

    def DeletePrefix(self, ctx: Any, prefix: str) -> Optional[BaseException]:
        try:
            batch: List[str] = []
            for key in self._client.scan_iter(match=prefix + "*", count=scanCount):
                if isinstance(key, bytes):
                    key = key.decode("utf-8")
                batch.append(key)
                if len(batch) > scanCount:
                    err = self.Delete(ctx, *batch)
                    if err is not None:
                        return err
                    batch.clear()
            if batch:
                return self.Delete(ctx, *batch)
            return None
        except BaseException as e:
            return e


def New(client: Any) -> Cache:
    """Create a new ``Cache`` using the given Redis client."""
    return Cache(client)
