"""Python port of internal/middleware/quota.go.

IP-based quota middleware backed by a Redis ``redis.Redis`` client.
The Go file uses ``go-redis/redis_rate`` for sliding-window limiting; the
Python port implements an equivalent fixed-window counter using ``INCR``
+ ``EXPIRE`` so it does not require an external rate-limiter package.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
from typing import Any, Awaitable, Callable, Optional, Tuple

from internal import config as _config
from internal import log as _log


# --- view stubs (parity with Go's OpenCensus declarations) ----------------

QuotaResultCount = {
    "Name": "go-discovery/quota/result_count",
    "Description": "quota results, by blocked or allowed",
}


def _record_quota_metric(ctx: Any, blocked: str) -> None:
    _log.Debugf(ctx, "quota.result=%s", blocked)


def ipKey(s: str) -> str:
    addr = s.split(",", 1)[0].strip()
    if not addr:
        return ""
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return ""
    if isinstance(ip, ipaddress.IPv4Address):
        b = bytearray(ip.packed)
        b[-1] = 0
        return str(ipaddress.IPv4Address(bytes(b)))
    b = bytearray(ip.packed)
    b[-1] = 0
    return str(ipaddress.IPv6Address(bytes(b)))


def Quota(settings: _config.QuotaSettings, client: Any):
    """Return an ASGI middleware factory enforcing the configured quota."""

    def wrap(app: Callable):
        async def wrapped(scope, receive, send):
            ctx = None
            if not getattr(settings, "Enable", False):
                _record_quota_metric(ctx, "disabled")
                await app(scope, receive, send)
                return
            headers = {k.decode().lower(): v.decode()
                       for k, v in scope.get("headers", [])}
            auth_val = headers.get(_config.BypassQuotaAuthHeader.lower(), "")
            if auth_val and auth_val in (getattr(settings, "AuthValues", []) or []):
                _record_quota_metric(ctx, "bypassed")
                _log.Infof(ctx, "Quota: accepting %q", auth_val)
                await app(scope, receive, send)
                return
            header = (headers.get("x-godoc-forwarded-for", "")
                      or headers.get("x-forwarded-for", ""))
            blocked, reason = enforceQuota(ctx, client,
                                            getattr(settings, "QPS", 0),
                                            header,
                                            getattr(settings, "HMACKey", b""))
            _record_quota_metric(ctx, reason)
            record_only = getattr(settings, "RecordOnly", None)
            if blocked and record_only is not None and not record_only:
                await send({"type": "http.response.start", "status": 429,
                            "headers": [(b"content-type", b"text/plain")]})
                await send({"type": "http.response.body",
                            "body": b"Too Many Requests"})
                return
            await app(scope, receive, send)
        return wrapped

    return wrap


def enforceQuota(ctx: Any, client: Any, qps: int, header: str,
                  hmac_key: bytes) -> Tuple[bool, str]:
    if not header:
        return False, "no header"
    key = ipKey(header)
    if not key:
        return False, "bad header"
    mac = hmac.new(hmac_key, key.encode(), hashlib.sha256).digest()
    rkey = b"quota:" + mac
    if client is None:
        return False, "no client"
    try:
        n = client.incr(rkey)
        if n == 1:
            client.expire(rkey, 1)
    except BaseException as e:
        _log.Warningf(ctx, "quota: redis limiter: %v", e)
        return False, "timeout"
    if n <= max(qps, 1):
        return False, "allowed"
    return True, "blocked"
