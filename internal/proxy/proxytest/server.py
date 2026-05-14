"""Python port of internal/proxy/proxytest/server.go.

Builds an in-memory proxy server (as a Starlette ``Starlette`` app)
suitable for tests. Mirrors the Go ``Server`` constructor and routing
shape.
"""
from __future__ import annotations

import datetime
import io
import json
import threading
import zipfile
from typing import Dict, List, Optional


CommitTime = datetime.datetime(2019, 1, 30, tzinfo=datetime.timezone.utc)


def _default_info(resolved_version: str) -> bytes:
    return json.dumps({
        "Version": resolved_version,
        "Time": CommitTime.isoformat().replace("+00:00", "Z"),
    }).encode("utf-8")


def _zip_module(module_path: str, version: str, files: Dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, body in files.items():
            zf.writestr(f"{module_path}@{version}/{name}", body)
    return buf.getvalue()


def _later(a: str, b: str) -> bool:
    """Best-effort semver-ish comparison (a > b)."""
    import re
    def _key(v: str) -> tuple:
        s = v.lstrip("v")
        return tuple(
            (0, int(c)) if c.isdigit() else (1, c)
            for c in re.split(r"[.\-+]", s)
        )
    return _key(a) > _key(b)


class Server:
    """In-memory proxy test server.

    The instance is callable as a Starlette/WSGI application; routes are
    matched explicitly to mirror the Go ``http.ServeMux`` paths.
    """

    def __init__(self, modules: Optional[List] = None) -> None:
        self._mu = threading.Lock()
        self.modules: Dict[str, List] = {}
        self.zipRequests = 0
        for m in modules or []:
            self.AddModule(m)
        # Pre-built starlette app exposed for proxytest.SetupTestClient.
        try:
            from starlette.applications import Starlette
            from starlette.routing import Route
            from starlette.responses import PlainTextResponse, JSONResponse, Response

            async def _dispatch(request):
                return self._handle_async(request)

            self.app = Starlette(routes=[Route("/{path:path}", _dispatch)])
        except ImportError:  # pragma: no cover
            self.app = None

    # ------------------------------------------------------------------
    # Module registration
    # ------------------------------------------------------------------

    def AddModule(self, m) -> None:
        self._add_module(m, has_versions=True)

    def AddModuleNoVersions(self, m) -> None:
        self._add_module(m, has_versions=False)

    def _add_module(self, m, has_versions: bool) -> None:
        m = self._clean_module(m)
        with self._mu:
            mods = self.modules.setdefault(m.ModulePath, [])
            mods.append(m)
            # Sort modules by semver ascending so that the *last* element
            # is the latest version (matching the Go server).
            mods.sort(key=lambda mod: tuple(
                (0, int(p)) if p.isdigit() else (1, p)
                for p in mod.Version.lstrip("v").replace("+", ".").replace("-", ".").split(".")
            ))
            m._has_versions = has_versions  # type: ignore[attr-defined]

    @staticmethod
    def _clean_module(m):
        if not m.Version:
            m.Version = "v1.0.0"
        m.zip = _zip_module(m.ModulePath, m.Version, dict(m.Files))
        return m

    def ZipRequests(self) -> int:
        with self._mu:
            return self.zipRequests

    def AddRoute(self, route: str, fn) -> None:
        """Backwards-compatible no-op; the Python port routes dynamically."""
        if not hasattr(self, "_extra_routes"):
            self._extra_routes = {}
        self._extra_routes[route] = fn

    # ------------------------------------------------------------------
    # Request dispatch
    # ------------------------------------------------------------------

    def _handle_async(self, request):  # pragma: no cover - tested via httpx
        from starlette.responses import PlainTextResponse, Response
        path = "/" + request.path_params.get("path", "")
        body, status, ctype = self._handle(path, dict(request.headers))
        if body is None:
            return PlainTextResponse("not found", status_code=404)
        return Response(body, status_code=status, media_type=ctype)

    def _handle(self, path: str, headers: Dict[str, str]):
        for module_path, modules in self.modules.items():
            prefix = f"/{module_path}/@v/"
            if path.startswith(prefix):
                rest = path[len(prefix):]
                if rest == "list":
                    return self._serve_list(module_path), 200, "text/plain"
                if rest.endswith(".info"):
                    v = rest[: -len(".info")]
                    return self._serve_info(module_path, v, headers), 200, "application/json"
                if rest.endswith(".mod"):
                    v = rest[: -len(".mod")]
                    return self._serve_mod(module_path, v), 200, "text/plain"
                if rest.endswith(".zip"):
                    v = rest[: -len(".zip")]
                    return self._serve_zip(module_path, v), 200, "application/zip"
            if path == f"/{module_path}/@latest":
                return self._serve_latest(module_path), 200, "application/json"
        return None, 404, "text/plain"

    def _serve_list(self, module_path: str) -> bytes:
        out: List[str] = []
        for m in self.modules.get(module_path, []):
            v = m.Version
            if not v.startswith("v0.0.0-"):  # heuristic: skip pseudo
                out.append(v)
        return "\n".join(out).encode("utf-8")

    def _serve_info(self, module_path: str, version: str, headers: Dict[str, str]) -> Optional[bytes]:
        for m in self.modules.get(module_path, []):
            if m.Version == version:
                if m.NotCached and headers.get("disable-module-fetch") == "true":
                    return None
                return _default_info(version)
        if version in ("master", "main", "latest"):
            mods = self.modules.get(module_path, [])
            if mods:
                return _default_info(mods[-1].Version)
        return None

    def _serve_mod(self, module_path: str, version: str) -> Optional[bytes]:
        for m in self.modules.get(module_path, []):
            if m.Version == version:
                go_mod = m.Files.get("go.mod") or f"module {m.ModulePath}\n\ngo 1.12"
                return go_mod.encode("utf-8")
        return None

    def _serve_zip(self, module_path: str, version: str) -> Optional[bytes]:
        for m in self.modules.get(module_path, []):
            if m.Version == version:
                with self._mu:
                    self.zipRequests += 1
                return m.zip
        return None

    def _serve_latest(self, module_path: str) -> Optional[bytes]:
        mods = self.modules.get(module_path, [])
        if not mods:
            return None
        return _default_info(mods[-1].Version)


def NewServer(modules: Optional[List] = None) -> Server:
    """Mirror of the Go ``NewServer`` constructor."""
    return Server(modules)


__all__ = ["Server", "NewServer", "CommitTime"]
