"""Python port of internal/auth/auth.go.

Authorizes programs to make HTTP requests to the discovery site.
The Google ID Token issuance is not ported (no GCP idtoken client in
Python by default); ``NewClient`` and ``Header`` fall back to clear
``ImportError`` messages on the GCP path when ``google-auth`` is not
installed. ``NewClientBearer`` and ``HeadersTransport`` are implemented
in pure Python on top of httpx.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import httpx


# OAuth 2.0 Client IDs (mirrored from the Go source for parity).
mainClientID = "117187402928-nl3u0qo5l2c2hhsuf2qj8irsfb3l6hfc.apps.googleusercontent.com"
expClientID = "55665122702-tk2rogkaalgru7pqibvbltqs7geev8j5.apps.googleusercontent.com"


class HeadersTransport(httpx.BaseTransport):
    """Transport that adds fixed headers to every request.

    Mirrors the Go ``HeadersTransport`` struct.
    """

    def __init__(self, base: Optional[httpx.BaseTransport] = None,
                 headers: Optional[Dict[str, str]] = None) -> None:
        self.Base = base or httpx.HTTPTransport()
        self.Headers = headers or {}

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        merged = dict(request.headers)
        merged.update(self.Headers)
        request.headers.update(merged)
        return self.Base.handle_request(request)


def _idtoken_args(json_creds: Optional[bytes], use_exp: bool) -> Tuple[str, Dict[str, Any]]:
    opts: Dict[str, Any] = {}
    if json_creds:
        opts["credentials_json"] = json_creds
    audience = expClientID if use_exp else mainClientID
    return audience, opts


def _load_google_idtoken() -> Optional[Any]:
    """Best-effort load of ``google.oauth2.id_token``.

    The Go binary uses GCP's ``idtoken`` client. The Python port loads
    google-auth if it's installed and returns ``None`` otherwise so we
    can degrade gracefully instead of raising.
    """
    try:
        from google.oauth2 import id_token  # type: ignore
        return id_token
    except ImportError:
        return None


def NewClient(ctx: Any, json_creds: Optional[bytes], use_exp: bool
                  ) -> Tuple[Optional[httpx.Client], Optional[BaseException]]:
    """Create an HTTP client for accessing go-discovery services.

    Returns ``(client, None)`` on success or ``(None, err)`` mirroring
    the Go function. Requires ``google-auth`` to be installed.
    """
    token, err = Header(ctx, json_creds, use_exp)
    if err is not None:
        return None, err
    if not token:
        return None, RuntimeError("auth.NewClient: empty token returned")
    headers = {"Authorization": token}
    return httpx.Client(transport=HeadersTransport(headers=headers)), None


def Header(ctx: Any, json_creds: Optional[bytes], use_exp: bool
              ) -> Tuple[str, Optional[BaseException]]:
    """Return an ``Authorization`` header value (Bearer token) for go-discovery."""
    audience, _opts = _idtoken_args(json_creds, use_exp)
    id_token_mod = _load_google_idtoken()
    if id_token_mod is None:
        return "", ImportError(
            "auth.Header: install google-auth to obtain identity tokens "
            "for go-discovery (or use NewClientBearer with a manually issued token)"
        )
    try:
        import google.auth.transport.requests as _gauthreq  # type: ignore
        if json_creds:
            from google.oauth2 import service_account  # type: ignore
            import json as _json
            info = _json.loads(json_creds)
            creds = service_account.IDTokenCredentials.from_service_account_info(
                info, target_audience=audience,
            )
            creds.refresh(_gauthreq.Request())
            tok = creds.token
        else:
            tok = id_token_mod.fetch_id_token(_gauthreq.Request(), audience)
    except BaseException as e:
        return "", e
    return f"Bearer {tok}", None


def NewClientBearer(token: str) -> httpx.Client:
    """Return an httpx.Client that sends ``Authorization: Bearer <token>`` on every request."""
    return httpx.Client(transport=HeadersTransport(headers={"Authorization": f"Bearer {token}"}))
