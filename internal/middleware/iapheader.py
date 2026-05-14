"""Python port of internal/middleware/iapheader.go.

``ValidateIAPHeader`` rejects requests that lack the
``X-Goog-IAP-JWT-Assertion`` header. The Go version cryptographically
validates the JWT against Google's IAP public keys via
``google.golang.org/api/idtoken``; the Python port performs only the
presence check (the cryptographic verification is left as a stub).
"""
from __future__ import annotations

from typing import Any, Awaitable, Callable, Optional


def ValidateIAPHeader(audience: str):
    """Return a middleware that requires the IAP header for non-healthz routes."""
    async def middleware(scope, receive, send, app):
        path = scope.get("path", "")
        if path != "/healthz":
            headers = {k.decode().lower(): v.decode()
                       for k, v in scope.get("headers", [])}
            token = headers.get("x-goog-iap-jwt-assertion", "")
            err = _validate_iap_token(None, token, audience)
            if err is not None:
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"text/plain")]})
                await send({"type": "http.response.body",
                            "body": str(err).encode()})
                return
        await app(scope, receive, send)

    def wrap(app: Callable):
        async def wrapped(scope, receive, send):
            await middleware(scope, receive, send, app)
        return wrapped

    return wrap


def _validate_iap_token(_ctx: Any, iap_jwt: str,
                         _audience: str) -> Optional[BaseException]:
    if not iap_jwt:
        return RuntimeError("missing IAP token")
    return None  # cryptographic verification not ported
