"""Python port of internal/index/index.go.

Synchronous client for the Go module index (default: index.golang.org). It
streams newline-delimited JSON objects from ``/index?since=...`` and yields
``IndexVersion`` records.
"""
from __future__ import annotations

import datetime
import json
from dataclasses import dataclass
from typing import Any, List, Optional, Tuple
from urllib.parse import urlencode, urlparse

import httpx


@dataclass
class IndexVersion:
    """Mirror of ``internal.IndexVersion`` used by the index client."""

    Path: str = ""
    Version: str = ""
    Timestamp: Optional[datetime.datetime] = None


class Client:
    """Module-index HTTP client."""

    def __init__(self, url: str) -> None:
        parsed = urlparse(url)
        if not parsed.scheme:
            raise ValueError(f"index.New: invalid url {url!r}")
        self.url = url.rstrip("/")
        self.httpClient = httpx.Client()

    def _poll_url(self, since: datetime.datetime, limit: int) -> str:
        if since.tzinfo is None:
            since = since.replace(tzinfo=datetime.timezone.utc)
        params = {"since": since.isoformat().replace("+00:00", "Z")}
        if limit > 0:
            params["limit"] = str(limit)
        return f"{self.url}?{urlencode(params)}"

    def GetVersions(self, ctx: Any, since: datetime.datetime, limit: int
                    ) -> Tuple[List[IndexVersion], Optional[BaseException]]:
        u = self._poll_url(since, limit)
        try:
            r = self.httpClient.get(u)
        except BaseException as e:
            return [], RuntimeError(f"httpx.get({u!r}): {e}")
        if r.status_code >= 400:
            return [], RuntimeError(f"GET {u!r}: status {r.status_code}")
        versions: List[IndexVersion] = []
        try:
            for line in r.text.splitlines():
                line = line.strip()
                if not line:
                    continue
                payload = json.loads(line)
                versions.append(IndexVersion(
                    Path=payload.get("Path", ""),
                    Version=payload.get("Version", ""),
                    Timestamp=_parse_time(payload.get("Timestamp")),
                ))
        except BaseException as e:
            return [], RuntimeError(f"decoding JSON: {e}")
        return versions, None


def New(rawurl: str) -> Tuple[Optional[Client], Optional[BaseException]]:
    try:
        return Client(rawurl), None
    except BaseException as e:
        return None, e


def _parse_time(s: Optional[str]) -> Optional[datetime.datetime]:
    if not s:
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        return datetime.datetime.fromisoformat(s)
    except ValueError:
        return None
