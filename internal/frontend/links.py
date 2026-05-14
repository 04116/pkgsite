"""Python port of internal/frontend/links.go.

Native implementation of the deps.dev / codewiki external link helpers
used by the unit page header.
"""
from __future__ import annotations

import dataclasses
import json
import logging
import urllib.parse
from typing import Any, Callable, Optional, Tuple

import httpx


depsDevBase = "https://deps.dev"
depsDevTimeout = 0.25  # seconds
codeWikiPrefix = "/codewiki?"
attributionParams = "?utm_source=first_party_link&utm_medium=go_pkg_web&utm_campaign="

codeWikiURLBase = "https://codewiki.google/"
codeWikiExistsURL = "https://codewiki.google/_/exists/"
codeWikiTimeout = 1.0

_log = logging.getLogger("pkgsite.frontend.links")


@dataclasses.dataclass(frozen=True)
class goPrivateConfig:
    goprivate: str = ""
    gonoproxy: str = ""
    ok: bool = False


_go_private_cache: Optional[goPrivateConfig] = None


def goPrivatePatterns() -> goPrivateConfig:
    """Load GOPRIVATE/GONOPROXY from ``go env``, caching the result."""
    global _go_private_cache
    if _go_private_cache is not None:
        return _go_private_cache
    _go_private_cache = loadGoPrivatePatterns()
    return _go_private_cache


def loadGoPrivatePatterns() -> goPrivateConfig:
    import subprocess
    try:
        out = subprocess.check_output(
            ["go", "env", "-json", "GOPRIVATE", "GONOPROXY"],
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
    except (subprocess.SubprocessError, FileNotFoundError, OSError) as e:
        _log.warning(
            "reading GOPRIVATE/GONOPROXY via 'go env': %s; external link lookups will be skipped",
            e,
        )
        return goPrivateConfig()
    try:
        v = json.loads(out)
    except json.JSONDecodeError as e:
        _log.warning("parsing 'go env' output: %s; external link lookups will be skipped", e)
        return goPrivateConfig()
    return goPrivateConfig(
        goprivate=v.get("GOPRIVATE", ""),
        gonoproxy=v.get("GONOPROXY", ""),
        ok=True,
    )


def _match_prefix_patterns(patterns: str, path: str) -> bool:
    """Lightweight port of ``module.MatchPrefixPatterns``.

    Patterns are comma-separated; each is matched as a path prefix, with a
    trailing "/..." meaning "any descendant".
    """
    if not patterns or not path:
        return False
    for raw in patterns.split(","):
        p = raw.strip()
        if not p:
            continue
        if p.endswith("/..."):
            base = p[: -len("/...")]
            if path == base or path.startswith(base + "/"):
                return True
        else:
            if path == p or path.startswith(p + "/"):
                return True
    return False


def isPrivateModulePath(modulePath: str, goprivate: str, gonoproxy: str) -> bool:
    return (
        _match_prefix_patterns(goprivate, modulePath)
        or _match_prefix_patterns(gonoproxy, modulePath)
    )


def externalLinkGenerators(ctx: Any, client: Optional[httpx.Client],
                              um: Any, goDocMode: bool,
                              recordCodeWikiClicks: bool) -> Tuple[Callable[[], str], Callable[[], str]]:
    """Return (depsDev, codeWiki) generators for ``um``.

    If suppressed, returns empty-string generators that make no network
    requests. Mirrors the Go API including the ``client`` parameter.
    """
    empty: Callable[[], str] = lambda: ""  # noqa: E731
    cfg = goPrivatePatterns()
    if goDocMode or not cfg.ok or isPrivateModulePath(
        getattr(um, "ModulePath", ""), cfg.goprivate, cfg.gonoproxy
    ):
        return empty, empty
    return (
        depsDevURLGenerator(ctx, client, um),
        codeWikiURLGenerator(ctx, client, um, recordCodeWikiClicks),
    )


def newURLGenerator(ctx: Any, client: Optional[httpx.Client], serviceName: str,
                       timeout: float,
                       fetch: Callable[[Any, Optional[httpx.Client]], Tuple[str, Optional[BaseException]]]
                       ) -> Callable[[], str]:
    """Return a generator that fetches a URL with a deadline.

    The Python port executes the fetch eagerly with a per-request timeout
    so that the returned closure simply returns the cached value.
    """
    result = {"url": ""}
    try:
        own_client = False
        if client is None:
            client = httpx.Client(timeout=timeout)
            own_client = True
        try:
            u, err = fetch(ctx, client)
        finally:
            if own_client:
                client.close()
        if err is not None:
            _log.warning("fetching url from %s: %s", serviceName, err)
        else:
            result["url"] = u
    except BaseException as e:  # pragma: no cover — defensive
        _log.warning("fetching url from %s: %s", serviceName, e)
    return lambda: result["url"]


def depsDevURLGenerator(ctx: Any, client: Optional[httpx.Client], um: Any
                            ) -> Callable[[], str]:
    def _fetch(c: Any, cl: Optional[httpx.Client]) -> Tuple[str, Optional[BaseException]]:
        return fetchDepsDevURL(c, cl, getattr(um, "ModulePath", ""), getattr(um, "Version", ""))
    return newURLGenerator(ctx, client, "deps.dev", depsDevTimeout, _fetch)


def fetchDepsDevURL(ctx: Any, client: Optional[httpx.Client], modulePath: str,
                      version: str) -> Tuple[str, Optional[BaseException]]:
    if client is None:
        return "", RuntimeError("nil http client")
    u = (
        depsDevBase
        + "/_/s/go/p/"
        + urllib.parse.quote(modulePath, safe="")
        + "/v/"
        + urllib.parse.quote(version, safe="")
        + "/exists"
    )
    try:
        resp = client.get(u)
    except httpx.HTTPError as e:
        return "", e
    if resp.status_code == 404:
        return "", None
    if resp.status_code != 200:
        return "", RuntimeError(f"deps.dev: {resp.status_code} {resp.reason_phrase}")
    try:
        data = resp.json()
    except (ValueError, json.JSONDecodeError) as e:
        return "", e
    name = data.get("Name", "")
    ver = data.get("Version", "")
    if not name or not ver:
        return "", RuntimeError("name or version unset in response")
    return (
        depsDevBase + "/go/"
        + urllib.parse.quote(name, safe="") + "/"
        + urllib.parse.quote(ver, safe="")
    ), None


def codeWikiURLGenerator(ctx: Any, client: Optional[httpx.Client], um: Any,
                            recordClick: bool) -> Callable[[], str]:
    def _fetch(c: Any, cl: Optional[httpx.Client]) -> Tuple[str, Optional[BaseException]]:
        return fetchCodeWikiURL(c, cl, um, recordClick)
    return newURLGenerator(ctx, client, "codewiki.google", codeWikiTimeout, _fetch)


def fetchCodeWikiURL(ctx: Any, client: Optional[httpx.Client], um: Any,
                       recordClick: bool) -> Tuple[str, Optional[BaseException]]:
    if client is None:
        return "", RuntimeError("nil http client")
    path = getattr(um, "ModulePath", "")
    if path.startswith("golang.org/x/"):
        path = "github.com/golang/" + path[len("golang.org/x/"):]
    if not path.startswith("github.com/"):
        return "", None
    try:
        resp = client.get(codeWikiExistsURL + path)
    except httpx.HTTPError as e:
        return "", e
    if resp.status_code == 404:
        return "", None
    if resp.status_code != 200:
        return "", RuntimeError(f"codewiki: {resp.status_code} {resp.reason_phrase}")
    res = codeWikiURLBase + path + attributionParams + path
    if recordClick:
        v = urllib.parse.urlencode({
            "url": res,
            "module": getattr(um, "ModulePath", ""),
            "package": getattr(um, "Path", ""),
        })
        res = codeWikiPrefix + v
    return res, None


__all__ = [
    "depsDevBase",
    "depsDevTimeout",
    "codeWikiPrefix",
    "attributionParams",
    "codeWikiURLBase",
    "codeWikiExistsURL",
    "codeWikiTimeout",
    "goPrivateConfig",
    "goPrivatePatterns",
    "loadGoPrivatePatterns",
    "isPrivateModulePath",
    "externalLinkGenerators",
    "newURLGenerator",
    "depsDevURLGenerator",
    "fetchDepsDevURL",
    "codeWikiURLGenerator",
    "fetchCodeWikiURL",
]
