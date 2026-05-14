"""Python port of internal/frontend/client/client.go.

A small HTTP client used by tests to drive a running frontend.
Mirrors the Go ``Client``, ``New``, ``GetVersions``, and ``Search``
helpers.
"""
from __future__ import annotations

import json
import os
from typing import Any, Optional, Tuple
from urllib.parse import quote

import httpx

from internal.auth import auth as _auth


class Client:
    """A small HTTP client used by tests to drive the running frontend."""

    def __init__(self, url: str, http_client: Optional[httpx.Client] = None) -> None:
        # ``url`` is the frontend host root (no trailing slash).
        self.url = url.rstrip("/")
        self.httpClient = http_client or httpx.Client()

    def GetVersions(self, pkgPath: str) -> Tuple[Optional[Any], Optional[BaseException]]:
        u = f"{self.url}/{pkgPath}?tab=versions&content=json"
        body, err = self._fetchJSONPage(u)
        if err is not None:
            return None, err
        try:
            data = json.loads(body)
        except json.JSONDecodeError as e:
            return None, RuntimeError(
                f"json.loads: {e}:\n"
                "Does GO_DISCOVERY_SERVE_STATS=true on the frontend?"
            )
        try:
            from internal.frontend.versions import VersionsDetails  # type: ignore
            return VersionsDetails(**data) if isinstance(data, dict) else data, None
        except (ImportError, TypeError):
            return data, None

    def Search(self, q: str, mode: str) -> Tuple[Optional[Any], Optional[BaseException]]:
        u = f"{self.url}/search?q={quote(q)}&content=json&m={mode}"
        body, err = self._fetchJSONPage(u)
        if err is not None:
            return None, err
        try:
            data = json.loads(body)
        except json.JSONDecodeError as e:
            return None, RuntimeError(
                f"json.loads: {e}:\n"
                "Does GO_DISCOVERY_SERVE_STATS=true on the frontend?"
            )
        try:
            from internal.frontend.search import SearchPage  # type: ignore
            return SearchPage(**data) if isinstance(data, dict) else data, None
        except (ImportError, TypeError):
            return data, None

    def _fetchJSONPage(self, url: str) -> Tuple[Optional[bytes], Optional[BaseException]]:
        try:
            r = self.httpClient.get(url)
        except httpx.HTTPError as e:
            return None, e
        if r.status_code != 200:
            return None, RuntimeError(f"{r.status_code} {r.reason_phrase}")
        return r.content, None


def New(url: str) -> Client:
    """Create a new :class:`Client`. Mirrors the Go ``New`` constructor."""
    tok = os.environ.get("GO_DISCOVERY_FRONTEND_AUTHORIZATION")
    if tok:
        return Client(url, http_client=_auth.NewClientBearer(tok))
    return Client(url)


def GetVersions(c: Client, pkgPath: str) -> Tuple[Optional[Any], Optional[BaseException]]:
    """Free-standing alias mirroring the Go method dispatch."""
    return c.GetVersions(pkgPath)


def Search(c: Client, q: str, mode: str) -> Tuple[Optional[Any], Optional[BaseException]]:
    """Free-standing alias mirroring the Go method dispatch."""
    return c.Search(q, mode)


__all__ = ["Client", "New", "GetVersions", "Search"]
