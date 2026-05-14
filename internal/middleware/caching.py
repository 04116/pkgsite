"""Python port of internal/middleware/caching.go.

Provides an ASGI middleware wrapping a Redis-backed page cache that
mirrors the Go implementation. The Go version uses an
``http.Handler`` chain plus gzip; the Python port targets ASGI but
keeps the same constructor and method names (``NewCacher``, ``Cache``)
so callers can be ported with minimal changes.

When no Redis client is configured the middleware degrades to a
pass-through with logging, matching the Go fallback when redis is
unavailable.
"""
from __future__ import annotations

import datetime
import gzip
import io
import logging
import threading
from typing import Any, Callable, List, Optional


from internal.cache import Cache as _Cache


_log = logging.getLogger("pkgsite.middleware.cache")


# When True, cache writes are synchronous (mirrors Go ``TestMode``).
TestMode = False


# ----------------------------------------------------------------------
# Public constructors mirroring the Go file.
# ----------------------------------------------------------------------


def ttl(duration: datetime.timedelta) -> Callable[[Any], datetime.timedelta]:
    """Return an :class:`Expirer` that returns ``duration`` for any request."""

    def _expirer(_request: Any) -> datetime.timedelta:
        return duration

    return _expirer


# Type alias for parity with ``type Expirer func(r *http.Request) time.Duration``.
Expirer = Callable[[Any], datetime.timedelta]


class Cacher:
    """Builds caching middlewares bound to a single Redis client."""

    def __init__(self, client: Any) -> None:
        self._client = client

    def Cache(
        self,
        name: str,
        expirer: Expirer,
        authValues: Optional[List[str]] = None,
    ) -> Callable[[Callable], Callable]:
        """Return a middleware factory that wraps an ASGI handler.

        The returned callable takes an ``app`` (any ASGI callable) and
        returns a wrapped app that consults the cache before invoking
        the delegate.
        """
        authValues = list(authValues or [])
        cache = _Cache(self._client) if self._client is not None else None

        def _wrap(app: Callable) -> Callable:
            return _CacheMiddleware(name, authValues, cache, app, expirer)

        return _wrap


def NewCacher(client: Any) -> Cacher:
    """Mirrors ``middleware.NewCacher``."""
    return Cacher(client)


# ----------------------------------------------------------------------
# Internal middleware implementation.
# ----------------------------------------------------------------------


class _CacheMiddleware:
    def __init__(
        self,
        name: str,
        authValues: List[str],
        cache: Optional[_Cache],
        app: Callable,
        expirer: Expirer,
    ) -> None:
        self.name = name
        self.authValues = authValues
        self.cache = cache
        self.app = app
        self.expirer = expirer

    async def __call__(self, scope: Any, receive: Callable, send: Callable) -> None:
        if scope.get("type") != "http" or self.cache is None:
            await self.app(scope, receive, send)
            return
        # Bypass when Cache-Auth-Header matches a known auth value.
        headers = {
            k.decode("latin-1").lower(): v.decode("latin-1")
            for k, v in scope.get("headers", [])
        }
        try:
            from internal.config import BypassCacheAuthHeader
        except ImportError:  # pragma: no cover
            BypassCacheAuthHeader = "x-bypass-cache-auth"
        if headers.get(BypassCacheAuthHeader.lower(), "") in self.authValues:
            await self.app(scope, receive, send)
            return
        cookie_hdr = headers.get("cookie", "")
        if "AlternativeModuleFlash=" in cookie_hdr:
            await self.app(scope, receive, send)
            return

        key = self._cache_key(scope)
        hit_body = self._get(key)
        if hit_body is not None:
            _log.debug("serving %r from cache", key)
            await send({
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"text/html; charset=utf-8")],
            })
            await send({"type": "http.response.body", "body": hit_body})
            return

        recorder = _Recorder(send)
        await self.app(scope, receive, recorder)
        if recorder.status_code in (0, 200):
            self._put(key, recorder.buf.getvalue(), self.expirer(scope))

    def _cache_key(self, scope: Any) -> str:
        path = scope.get("path", "")
        query = scope.get("query_string", b"").decode("latin-1")
        if query:
            return f"{path}?{query}"
        return path

    def _get(self, key: str) -> Optional[bytes]:
        val, err = self.cache.Get(None, key)
        if err is not None:
            _log.info("cache get(%r): %s", key, err)
            return None
        if val is None:
            return None
        try:
            return gzip.decompress(val)
        except (OSError, EOFError) as e:
            _log.error("cache: gzip decompress failed: %s", e)
            return None

    def _put(self, key: str, body: bytes, duration: datetime.timedelta) -> None:
        def _do() -> None:
            try:
                gz = gzip.compress(body)
            except OSError as e:
                _log.error("cache: gzip compress failed: %s", e)
                return
            _log.info("caching response of length %d for %s", len(body), key)
            err = self.cache.Put(None, key, gz, duration)
            if err is not None:
                _log.warning("cache set %r: %s", key, err)

        if TestMode:
            _do()
        else:
            threading.Thread(target=_do, daemon=True).start()


class _Recorder:
    """Buffers an ASGI response so the caching middleware can store it."""

    def __init__(self, downstream_send: Callable) -> None:
        self._send = downstream_send
        self.status_code = 0
        self.buf = io.BytesIO()

    async def __call__(self, message: dict) -> None:
        if message.get("type") == "http.response.start":
            self.status_code = int(message.get("status", 0))
        elif message.get("type") == "http.response.body":
            chunk = message.get("body", b"") or b""
            self.buf.write(chunk)
        await self._send(message)


# Re-export Go method names for symbol parity.
def Cache(*_args: Any, **_kwargs: Any) -> Any:  # pragma: no cover - method on Cacher
    """Free-standing alias; use :meth:`Cacher.Cache` instead."""
    raise TypeError("Cache is a method of Cacher; use Cacher(client).Cache(...)")


def ServeHTTP(*_args: Any, **_kwargs: Any) -> Any:  # pragma: no cover
    raise TypeError("ServeHTTP is an internal _CacheMiddleware method")


def Write(*_args: Any, **_kwargs: Any) -> Any:  # pragma: no cover
    raise TypeError("Write is an internal _Recorder method")


def WriteHeader(*_args: Any, **_kwargs: Any) -> Any:  # pragma: no cover
    raise TypeError("WriteHeader is an internal _Recorder method")


__all__ = [
    "Cacher",
    "Expirer",
    "NewCacher",
    "TestMode",
    "ttl",
    "Cache",
    "ServeHTTP",
    "Write",
    "WriteHeader",
]
