"""Python port of internal/cookie/flash.go.

Used to get and set HTTP cookies. The Python port operates on Starlette
Request / Response objects rather than ``http.ResponseWriter``, but the
exported function names (``Extract``, ``Base64Value``, ``Set``) and the
constant ``AlternativeModuleFlash`` mirror the Go API exactly.
"""
from __future__ import annotations

import base64
import datetime
from typing import Any, Optional, Tuple

from starlette.requests import Request
from starlette.responses import Response


AlternativeModuleFlash = "tmp-redirected-from-alternative-module"


def Base64Value(cookie_value: str) -> Tuple[str, Optional[BaseException]]:
    """Decode a cookie value with URL-safe base64.

    The Go signature takes ``*http.Cookie``; we accept the raw value to keep
    the Python API natural for Starlette.
    """
    try:
        data = base64.urlsafe_b64decode(cookie_value.encode("ascii"))
        return data.decode("utf-8"), None
    except Exception as e:
        return "", e


def Extract(response: Response, request: Request, name: str) -> Tuple[str, Optional[BaseException]]:
    """Return the named cookie's decoded value and clear the cookie on response."""
    raw = request.cookies.get(name)
    if raw is None:
        return "", None
    val, err = Base64Value(raw)
    if err is not None:
        return "", err
    response.delete_cookie(name, path=request.url.path)
    return val, None


def Set(response: Response, name: str, val: str, url_path: str) -> None:
    """Set a base64-encoded cookie on the response, scoped to ``url_path``."""
    encoded = base64.urlsafe_b64encode(val.encode("utf-8")).decode("ascii")
    response.set_cookie(name, encoded, path=url_path)
