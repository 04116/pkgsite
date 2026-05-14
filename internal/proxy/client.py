"""Python port of internal/proxy/client.go.

A synchronous HTTP client for talking to a Go module proxy
(`go help goproxy`). Mirrors the public surface of Go's ``proxy.Client``:
``New``, ``WithFetchDisabled``, ``WithCache``, ``Info``, ``Mod``, ``Zip``,
``ZipSize``, ``EscapedURL``, ``Versions``, plus ``VersionInfo`` and the
``DisableFetchHeader`` constant.

Uses ``httpx`` for HTTP and the standard library ``zipfile`` for the
``.zip`` reader.
"""
from __future__ import annotations

import dataclasses
import datetime
import io
import json
import zipfile
from typing import Any, Callable, List, Optional, Tuple

import httpx

from internal import derrors as _derrors
from internal import version as _version
from internal.proxy.cache import _Cache


DisableFetchHeader = "Disable-Module-Fetch"


@dataclasses.dataclass
class VersionInfo:
    Version: str = ""
    Time: Optional[datetime.datetime] = None


# ---- module path/version escaping (golang.org/x/mod/module) ----------------


def _escape_path(path: str) -> Tuple[str, Optional[BaseException]]:
    """Mirror of ``module.EscapePath``: lowercase letters stay, uppercase get ``!`` prefix."""
    if not path:
        return "", ValueError("empty path")
    out: List[str] = []
    for ch in path:
        if "A" <= ch <= "Z":
            out.append("!" + ch.lower())
        else:
            out.append(ch)
    return "".join(out), None


def _escape_version(v: str) -> Tuple[str, Optional[BaseException]]:
    if not v:
        return "", ValueError("empty version")
    out: List[str] = []
    for ch in v:
        if "A" <= ch <= "Z":
            out.append("!" + ch.lower())
        else:
            out.append(ch)
    return "".join(out), None


# ---- Client ---------------------------------------------------------------


class Client:
    """Synchronous module-proxy client."""

    def __init__(self, url: str, transport: Optional[httpx.BaseTransport] = None) -> None:
        self.url = url.rstrip("/")
        self.HTTPClient = httpx.Client(transport=transport)
        self._disableFetch = False
        self._cache: Optional[_Cache] = None

    @classmethod
    def New(cls, u: str, transport: Optional[httpx.BaseTransport] = None) -> Tuple["Client", Optional[BaseException]]:
        try:
            return cls(u, transport=transport), None
        except BaseException as e:
            return None, e  # type: ignore[return-value]

    def WithFetchDisabled(self) -> "Client":
        c = Client.__new__(Client)
        c.url = self.url
        c.HTTPClient = self.HTTPClient
        c._disableFetch = True
        c._cache = self._cache
        return c

    def FetchDisabled(self) -> bool:
        return self._disableFetch

    def WithCache(self) -> "Client":
        c = Client.__new__(Client)
        c.url = self.url
        c.HTTPClient = self.HTTPClient
        c._disableFetch = self._disableFetch
        c._cache = _Cache()
        return c

    # ---- public RPCs ------------------------------------------------------

    def Info(self, ctx: Any, modulePath: str, requestedVersion: str
             ) -> Tuple[Optional[VersionInfo], Optional[BaseException]]:
        if self._cache is not None:
            v = self._cache.getInfo(modulePath, requestedVersion)
            if v is not None:
                return v, None
        data, err = self.readBody(ctx, modulePath, requestedVersion, "info")
        if err is not None:
            return None, err
        try:
            payload = json.loads(data)
        except BaseException as e:
            return None, e
        v = VersionInfo(
            Version=payload.get("Version", ""),
            Time=_parse_time(payload.get("Time")) if payload.get("Time") else None,
        )
        if self._cache is not None:
            self._cache.putInfo(modulePath, requestedVersion, v)
        return v, None

    def Mod(self, ctx: Any, modulePath: str, resolvedVersion: str
            ) -> Tuple[Optional[bytes], Optional[BaseException]]:
        if self._cache is not None:
            b = self._cache.getMod(modulePath, resolvedVersion)
            if b is not None:
                return b, None
        b, err = self.readBody(ctx, modulePath, resolvedVersion, "mod")
        if err is not None:
            return None, err
        if self._cache is not None:
            self._cache.putMod(modulePath, resolvedVersion, b)
        return b, None

    def Zip(self, ctx: Any, modulePath: str, resolvedVersion: str
            ) -> Tuple[Optional[zipfile.ZipFile], Optional[BaseException]]:
        if self._cache is not None:
            r = self._cache.getZip(modulePath, resolvedVersion)
            if r is not None:
                return r, None
        body, err = self.readBody(ctx, modulePath, resolvedVersion, "zip")
        if err is not None:
            return None, err
        try:
            zip_reader = zipfile.ZipFile(io.BytesIO(body))
        except BaseException as e:
            return None, RuntimeError(f"zip.NewReader: {e}: {_derrors.BadModule}")
        if self._cache is not None:
            self._cache.putZip(modulePath, resolvedVersion, zip_reader)
        return zip_reader, None

    def ZipSize(self, ctx: Any, modulePath: str, resolvedVersion: str
                 ) -> Tuple[int, Optional[BaseException]]:
        url, err = self.EscapedURL(modulePath, resolvedVersion, "zip")
        if err is not None:
            return 0, err
        try:
            res = self.HTTPClient.head(url, follow_redirects=True)
        except BaseException as e:
            return 0, RuntimeError(f"HEAD({url!r}): {e}")
        rerr = _responseError(res, self._disableFetch)
        if rerr is not None:
            return 0, rerr
        cl = res.headers.get("content-length")
        if cl is None:
            return 0, RuntimeError("unknown content length")
        try:
            return int(cl), None
        except ValueError as e:
            return 0, e

    def EscapedURL(self, modulePath: str, requestedVersion: str, suffix: str
                    ) -> Tuple[str, Optional[BaseException]]:
        if suffix not in ("info", "mod", "zip"):
            return "", ValueError('suffix must be "info", "mod" or "zip"')
        escaped_path, err = _escape_path(modulePath)
        if err is not None:
            return "", RuntimeError(f"path: {err}: {_derrors.InvalidArgument}")
        if requestedVersion == _version.Latest:
            if suffix != "info":
                return "", RuntimeError(f"cannot ask for latest with suffix {suffix!r}")
            return f"{self.url}/{escaped_path}/@latest", None
        escaped_version, err = _escape_version(requestedVersion)
        if err is not None:
            return "", RuntimeError(f"version: {err}: {_derrors.InvalidArgument}")
        return f"{self.url}/{escaped_path}/@v/{escaped_version}.{suffix}", None

    def readBody(self, ctx: Any, modulePath: str, requestedVersion: str, suffix: str
                  ) -> Tuple[bytes, Optional[BaseException]]:
        u, err = self.EscapedURL(modulePath, requestedVersion, suffix)
        if err is not None:
            return b"", err
        data: List[bytes] = []

        def collect(body: io.IOBase) -> Optional[BaseException]:
            try:
                data.append(body.read())
                return None
            except BaseException as e:
                return e

        err = self.executeRequest(ctx, u, collect)
        if err is not None:
            return b"", err
        return data[0] if data else b"", None

    def Versions(self, ctx: Any, modulePath: str
                  ) -> Tuple[List[str], Optional[BaseException]]:
        escaped_path, err = _escape_path(modulePath)
        if err is not None:
            return [], RuntimeError(f"module.EscapePath({modulePath!r}): {_derrors.InvalidArgument}")
        u = f"{self.url}/{escaped_path}/@v/list"
        versions: List[str] = []

        def collect(body: io.IOBase) -> Optional[BaseException]:
            try:
                text = body.read().decode()
            except BaseException as e:
                return e
            for line in text.splitlines():
                v = line.strip()
                if v:
                    versions.append(v)
            return None

        err = self.executeRequest(ctx, u, collect)
        if err is not None:
            return [], err
        return versions, None

    def executeRequest(self, ctx: Any, url: str,
                       body_func: Callable[[io.IOBase], Optional[BaseException]]
                       ) -> Optional[BaseException]:
        headers = {}
        if self._disableFetch:
            headers[DisableFetchHeader] = "true"
        try:
            res = self.HTTPClient.get(url, headers=headers, follow_redirects=True)
        except BaseException as e:
            return RuntimeError(f"httpx.get({url!r}): {e}")
        rerr = _responseError(res, self._disableFetch)
        if rerr is not None:
            return rerr
        return body_func(io.BytesIO(res.content))


# ---- helpers --------------------------------------------------------------


def _parse_time(s: str) -> Optional[datetime.datetime]:
    if not s:
        return None
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        return datetime.datetime.fromisoformat(s)
    except ValueError:
        return None


def _responseError(res: httpx.Response, fetch_disabled: bool) -> Optional[BaseException]:
    code = res.status_code
    if 200 <= code < 300:
        return None
    if code >= 500:
        return _derrors.ProxyError
    if code in (404, 410):
        try:
            data = res.content
        except BaseException as e:
            return RuntimeError(f"read body: {e}")
        d = data.decode(errors="replace")
        if "fetch timed out" in d:
            err = _derrors.ProxyTimedOut
        elif fetch_disabled:
            err = _derrors.NotFetched
        else:
            err = _derrors.NotFound
        return RuntimeError(f"{d!r}: {err}")
    return RuntimeError(f"unexpected status {code} {res.reason_phrase}")


# Public free function aliases mirroring Go's ``proxy.New``.
def New(u: str, transport: Optional[httpx.BaseTransport] = None
         ) -> Tuple[Optional[Client], Optional[BaseException]]:
    return Client.New(u, transport=transport)
