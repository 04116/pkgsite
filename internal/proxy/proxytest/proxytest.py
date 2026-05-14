"""Python port of internal/proxy/proxytest/proxytest.go.

Test helpers for building an in-memory proxy. The heavyweight pieces
(``Server``, ``SetupTestClient``) require the Python proxy ``Client``
to plug into; only ``LoadTestModules`` and ``FindModule`` (pure data
helpers) are implemented in detail. ``SetupTestClient`` and
``NewClientForServer`` raise ``NotImplementedError`` because they
require an HTTP test server fixture.
"""
from __future__ import annotations

import glob
import os
import re
from typing import Any, List, Optional, Tuple

from internal.proxy.proxytest.module import Module


# ----------------------------------------------------------------------
# txtar parsing
# ----------------------------------------------------------------------


_TXTAR_FILE_RE = re.compile(r"^-- ([^ ]+) --$")
_GO_MOD_PATH_RE = re.compile(r"^module\s+(\S+)\s*$", re.MULTILINE)


def _parse_txtar(data: str) -> List[Tuple[str, str]]:
    """Return a list of ``(name, body)`` pairs from txtar-formatted ``data``."""
    files: List[Tuple[str, str]] = []
    current_name: Optional[str] = None
    current_body: List[str] = []
    for line in data.splitlines(keepends=True):
        m = _TXTAR_FILE_RE.match(line.rstrip("\n"))
        if m is not None:
            if current_name is not None:
                files.append((current_name, "".join(current_body)))
            current_name = m.group(1)
            current_body = []
        elif current_name is not None:
            current_body.append(line)
    if current_name is not None:
        files.append((current_name, "".join(current_body)))
    return files


# ----------------------------------------------------------------------
# LoadTestModules
# ----------------------------------------------------------------------


def _module_replacer(src: str) -> str:
    try:
        from internal.testing.testhelper import (
            MITLicense as _MIT, BSD0License as _BSD0,
        )
    except (ImportError, AttributeError):
        return src
    return src.replace("$MITLicense", _MIT).replace("$BSD0License", _BSD0)


def _read_txtar_module(filename: str) -> Module:
    base = os.path.basename(filename)
    stem, _ = os.path.splitext(base)
    if "@" not in stem:
        raise ValueError(f"{stem}: filename missing '@'")
    pre, _, version = stem.partition("@")
    module_path = "example.com/" + pre.replace(":", "/")
    if not module_path or not version:
        raise ValueError(f"{filename}: empty module path or version")
    m = Module(ModulePath=module_path, Version=version, Files={})
    with open(filename, "r", encoding="utf-8") as fh:
        data = fh.read()
    for name, body in _parse_txtar(data):
        if name == "go.mod":
            mp_match = _GO_MOD_PATH_RE.search(body)
            if mp_match:
                m.ModulePath = mp_match.group(1)
        m.Files[name] = _module_replacer(body).strip()
    return m


def _later(a: str, b: str) -> bool:
    """Return True if version ``a`` sorts later than ``b``.

    Best-effort lexicographic-with-numeric-segments fallback used when
    ``internal.version.Later`` is unavailable.
    """
    try:
        from internal.version import Later
        return bool(Later(a, b))
    except (ImportError, AttributeError):
        pass
    def _key(v: str) -> tuple:
        s = v.lstrip("v")
        out = []
        for chunk in re.split(r"[.\-]", s):
            out.append((0, int(chunk)) if chunk.isdigit() else (1, chunk))
        return tuple(out)
    return _key(a) > _key(b)


def LoadTestModules(directory: str) -> List[Module]:
    files = sorted(glob.glob(os.path.join(directory, "*.txtar")))
    modules: List[Module] = []
    for f in files:
        modules.append(_read_txtar_module(f))
    latest: dict = {}
    for m in modules:
        if not latest.get(m.ModulePath) or _later(m.Version, latest[m.ModulePath]):
            latest[m.ModulePath] = m.Version
    for m in modules:
        m.LatestVersion = latest[m.ModulePath]
    return modules


def FindModule(mods: List[Module], path: str, version: str) -> Optional[Module]:
    for m in mods:
        if m.ModulePath == path and (version == "" or m.Version == version):
            return m
    return None


# ----------------------------------------------------------------------
# Test-server wiring (depends on httpx test client)
# ----------------------------------------------------------------------


def SetupTestClient(_t: Any, modules: List[Module]) -> Tuple[Any, Any]:
    """Build a proxy ``Client`` backed by an in-process WSGI/ASGI server.

    Mirrors the Go helper; requires ``starlette``'s ``TestClient`` from
    httpx-style transports. Callers that want the fuller behaviour can
    construct :class:`internal.proxy.proxytest.server.Server` directly
    and adapt it with httpx.
    """
    from internal.proxy.proxytest.server import Server as _Server
    from internal.proxy import proxy as _proxy_pkg

    server = _Server(modules)
    import httpx
    if hasattr(server, "app"):
        transport = httpx.WSGITransport(app=server.app)
    else:
        # Fall back to using the Server itself as an ASGI app (Starlette).
        transport = httpx.ASGITransport(app=server)
    http_client = httpx.Client(transport=transport, base_url="http://test")
    client = _proxy_pkg.New(str(http_client.base_url), None)
    if hasattr(client, "HTTPClient"):
        client.HTTPClient = http_client

    def _close() -> None:
        http_client.close()

    return client, _close


def NewClientForServer(server: Any) -> Tuple[Any, Any, Optional[BaseException]]:
    try:
        client, close = SetupTestClient(None, list(getattr(server, "modules", []) or []))
    except NotImplementedError as e:
        return None, None, e
    return client, close, None


__all__ = [
    "LoadTestModules",
    "FindModule",
    "SetupTestClient",
    "NewClientForServer",
]
