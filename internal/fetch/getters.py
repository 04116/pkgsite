"""Python port of internal/fetch/getters.go.

Provides the ``ModuleGetter`` protocol along with implementations that
fetch module data from the Go module proxy or from a local directory.
Some of the more specialised getters in the Go source (``go/packages``
based, stdlib zip, module-cache) require Go-only tooling and are kept
as informative shims.
"""
from __future__ import annotations

import datetime
import io
import os
import pathlib
import zipfile
from typing import Any, BinaryIO, List, Optional, Protocol, Tuple


LocalVersion = "v0.0.0"
LocalCommitTime: Optional[datetime.datetime] = None


class ModuleGetter(Protocol):
    def Info(self, ctx: Any, path: str, version: str) -> Any: ...
    def Mod(self, ctx: Any, path: str, version: str) -> bytes: ...
    def ContentDir(self, ctx: Any, path: str, version: str) -> Any: ...
    def SourceInfo(self, ctx: Any, path: str, version: str) -> Any: ...
    def SourceFS(self) -> Tuple[str, Any]: ...
    def String(self) -> str: ...


class SearchableModuleGetter(Protocol):
    def Search(self, ctx: Any, q: str, limit: int) -> List[Any]: ...


class VolatileModuleGetter(Protocol):
    def HasChanged(self, ctx: Any, m: Any) -> Tuple[bool, Optional[BaseException]]: ...


class _ProxyModuleGetter:
    def __init__(self, prox: Any, src: Any) -> None:
        self.prox = prox
        self.src = src

    def Info(self, ctx: Any, path: str, version: str) -> Any:
        return self.prox.Info(ctx, path, version)

    def Mod(self, ctx: Any, path: str, version: str) -> bytes:
        return self.prox.Mod(ctx, path, version)

    def ContentDir(self, ctx: Any, path: str, version: str) -> Any:
        return self.prox.Zip(ctx, path, version)

    def Zip(self, ctx: Any, path: str, version: str) -> bytes:
        zipdata = self.prox.Zip(ctx, path, version)
        if isinstance(zipdata, (bytes, bytearray)):
            return bytes(zipdata)
        if isinstance(zipdata, zipfile.ZipFile):
            buf = io.BytesIO()
            zipdata.fp.seek(0)  # type: ignore[union-attr]
            return zipdata.fp.read()  # type: ignore[union-attr]
        return b""

    def SourceInfo(self, ctx: Any, path: str, version: str) -> Any:
        try:
            from internal.source import ModuleInfo
            return ModuleInfo(ctx, self.src, path, version)
        except (ImportError, AttributeError):
            return None

    def SourceFS(self) -> Tuple[str, Any]:
        return "", None

    def String(self) -> str:
        return "Proxy"


def NewProxyModuleGetter(p: Any, s: Any) -> ModuleGetter:
    return _ProxyModuleGetter(p, s)


class _DirectoryModuleGetter:
    def __init__(self, module_path: str, directory: str) -> None:
        self.modulePath = module_path
        self.dir = os.path.abspath(directory)

    def _check_path(self, path: str) -> Optional[Exception]:
        if path != self.modulePath:
            return ValueError(
                f"given module path {path!r} does not match {self.modulePath!r} for directory {self.dir!r}: not found",
            )
        return None

    def Info(self, ctx: Any, path: str, version: str) -> Any:
        err = self._check_path(path)
        if err is not None:
            raise err
        try:
            from internal.proxy import VersionInfo
            return VersionInfo(Version=LocalVersion, Time=LocalCommitTime or datetime.datetime.fromtimestamp(0))
        except (ImportError, AttributeError):
            return {"Version": LocalVersion, "Time": LocalCommitTime}

    def Mod(self, ctx: Any, path: str, version: str) -> bytes:
        err = self._check_path(path)
        if err is not None:
            raise err
        mod_path = pathlib.Path(self.dir) / "go.mod"
        if mod_path.exists():
            return mod_path.read_bytes()
        return f"module {self.modulePath}\n".encode()

    def ContentDir(self, ctx: Any, path: str, version: str) -> Any:
        err = self._check_path(path)
        if err is not None:
            raise err
        return pathlib.Path(self.dir)

    def SourceInfo(self, ctx: Any, _path: str, _version: str) -> Any:
        try:
            from internal.source import FilesInfo
            return FilesInfo(self._file_serving_path())
        except (ImportError, AttributeError):
            return None

    def SourceFS(self) -> Tuple[str, Any]:
        return self._file_serving_path(), pathlib.Path(self.dir)

    def _file_serving_path(self) -> str:
        return f"{self.dir.replace(os.sep, '/')}/{self.modulePath}".rstrip("/")

    def String(self) -> str:
        return f"Dir({self.modulePath}, {self.dir})"


def NewDirectoryModuleGetter(module_path: str, dir: str):
    if not module_path:
        gomod = pathlib.Path(dir) / "go.mod"
        if not gomod.exists():
            raise FileNotFoundError(f"cannot obtain module path for {dir!r}: bad module")
        for line in gomod.read_text().splitlines():
            line = line.strip()
            if line.startswith("module "):
                module_path = line[len("module "):].strip()
                break
        if not module_path:
            raise ValueError(f"go.mod in {dir!r} has no module path: bad module")
    return _DirectoryModuleGetter(module_path, dir)


import json as _json
import shutil as _shutil
import subprocess as _subprocess


_GO_BIN = _shutil.which("go")


class _GoPackagesModuleGetter:
    """ModuleGetter backed by the local ``go list`` toolchain.

    Mirrors the Go implementation that uses ``go/packages.Load``. Each
    method shells out to ``go list -e -json <pattern>`` (or
    ``go list -m -json <path>``) and parses the JSON response.
    """

    def __init__(self, ctx: Any, directory: str, *patterns: str) -> None:
        if _GO_BIN is None:
            raise FileNotFoundError("fetch.NewGoPackagesModuleGetter: 'go' not in $PATH")
        self.dir = os.path.abspath(directory)
        self.patterns = list(patterns) or ["./..."]
        self._packages = self._list_packages()
        self._modules = self._list_modules()

    def _list_packages(self) -> list:
        try:
            out = _subprocess.run(
                [_GO_BIN, "list", "-e", "-json", *self.patterns],
                capture_output=True, text=True, timeout=60.0,
                cwd=self.dir, check=False,
            )
        except (_subprocess.TimeoutExpired, OSError) as e:
            raise RuntimeError(f"go list packages: {e}") from e
        pkgs: list = []
        decoder = _json.JSONDecoder()
        text = out.stdout
        idx = 0
        while idx < len(text):
            while idx < len(text) and text[idx].isspace():
                idx += 1
            if idx >= len(text):
                break
            obj, end = decoder.raw_decode(text, idx)
            pkgs.append(obj)
            idx = end
        return pkgs

    def _list_modules(self) -> dict:
        try:
            out = _subprocess.run(
                [_GO_BIN, "list", "-m", "-json"],
                capture_output=True, text=True, timeout=30.0,
                cwd=self.dir, check=False,
            )
        except (_subprocess.TimeoutExpired, OSError):
            return {}
        if out.returncode != 0:
            return {}
        try:
            mod = _json.loads(out.stdout)
        except _json.JSONDecodeError:
            return {}
        return {mod.get("Path", ""): mod}

    def Info(self, ctx: Any, path: str, version: str) -> Any:
        mod = self._modules.get(path) or {}
        return {"Version": mod.get("Version", LocalVersion), "Time": mod.get("Time")}

    def Mod(self, ctx: Any, path: str, version: str) -> bytes:
        mod_path = pathlib.Path(self.dir) / "go.mod"
        if mod_path.exists():
            return mod_path.read_bytes()
        return f"module {path}\n".encode()

    def ContentDir(self, ctx: Any, path: str, version: str) -> Any:
        return pathlib.Path(self.dir)

    def SourceInfo(self, ctx: Any, path: str, version: str) -> Any:
        try:
            from internal.source import FilesInfo
            return FilesInfo(self.dir)
        except (ImportError, AttributeError):
            return None

    def SourceFS(self) -> Tuple[str, Any]:
        return self.dir, pathlib.Path(self.dir)

    def String(self) -> str:
        return f"GoPackages({self.dir}, {self.patterns})"

    def Search(self, ctx: Any, q: str, limit: int) -> List[Any]:
        results: List[Any] = []
        q = q.lower()
        for pkg in self._packages:
            ip = pkg.get("ImportPath", "")
            name = pkg.get("Name", "")
            if q and q not in ip.lower() and q not in name.lower():
                continue
            results.append({
                "PackagePath": ip, "Name": name,
                "ModulePath": (pkg.get("Module") or {}).get("Path", ""),
                "Synopsis": pkg.get("Doc", ""),
            })
            if limit and len(results) >= limit:
                break
        return results


def NewGoPackagesModuleGetter(ctx: Any, directory: str, *patterns: str):
    return _GoPackagesModuleGetter(ctx, directory, *patterns)


def NewGoPackagesStdlibModuleGetter(ctx: Any, directory: str):
    if _GO_BIN is None:
        raise FileNotFoundError("NewGoPackagesStdlibModuleGetter: 'go' not in $PATH")
    return _GoPackagesModuleGetter(ctx, directory, "std", "cmd")


class _StdlibZipModuleGetter:
    """ModuleGetter that serves the Go standard library from local source."""

    def __init__(self, goroot: str) -> None:
        self.goroot = os.path.abspath(goroot)

    def Info(self, ctx: Any, path: str, version: str) -> Any:
        return {"Version": LocalVersion, "Time": None}

    def Mod(self, ctx: Any, path: str, version: str) -> bytes:
        return b"module std\n"

    def ContentDir(self, ctx: Any, path: str, version: str) -> Any:
        return pathlib.Path(self.goroot) / "src"

    def SourceInfo(self, ctx: Any, path: str, version: str) -> Any:
        return None

    def SourceFS(self) -> Tuple[str, Any]:
        return f"{self.goroot}/src", pathlib.Path(self.goroot) / "src"

    def String(self) -> str:
        return f"StdlibZip({self.goroot})"


def NewStdlibZipModuleGetter():
    if _GO_BIN is None:
        raise FileNotFoundError("NewStdlibZipModuleGetter: 'go' not in $PATH")
    try:
        out = _subprocess.run(
            [_GO_BIN, "env", "GOROOT"],
            capture_output=True, text=True, timeout=8.0, check=False,
        )
    except (_subprocess.TimeoutExpired, OSError) as e:
        raise RuntimeError(f"go env GOROOT: {e}") from e
    goroot = out.stdout.strip()
    if not goroot:
        raise RuntimeError("could not determine GOROOT from `go env`")
    return _StdlibZipModuleGetter(goroot)


class _ModCacheGetter:
    """ModuleGetter that serves modules from ``$GOPATH/pkg/mod``."""

    def __init__(self, modcache_dir: str) -> None:
        self.dir = os.path.abspath(modcache_dir)

    def _path_for(self, mod_path: str, version: str) -> pathlib.Path:
        return pathlib.Path(self.dir) / f"{mod_path}@{version}"

    def Info(self, ctx: Any, path: str, version: str) -> Any:
        return {"Version": version, "Time": None}

    def Mod(self, ctx: Any, path: str, version: str) -> bytes:
        p = self._path_for(path, version) / "go.mod"
        return p.read_bytes() if p.exists() else f"module {path}\n".encode()

    def ContentDir(self, ctx: Any, path: str, version: str) -> Any:
        return self._path_for(path, version)

    def SourceInfo(self, ctx: Any, path: str, version: str) -> Any:
        return None

    def SourceFS(self) -> Tuple[str, Any]:
        return self.dir, pathlib.Path(self.dir)

    def String(self) -> str:
        return f"ModCache({self.dir})"


def NewModCacheGetter(modcache_dir: Optional[str] = None):
    if modcache_dir is None:
        if _GO_BIN is None:
            raise FileNotFoundError("NewModCacheGetter: 'go' not in $PATH and no path provided")
        try:
            out = _subprocess.run(
                [_GO_BIN, "env", "GOMODCACHE"],
                capture_output=True, text=True, timeout=8.0, check=False,
            )
        except (_subprocess.TimeoutExpired, OSError) as e:
            raise RuntimeError(f"go env GOMODCACHE: {e}") from e
        modcache_dir = out.stdout.strip() or os.path.expanduser("~/go/pkg/mod")
    return _ModCacheGetter(modcache_dir)


def Info(mg: ModuleGetter, ctx: Any, path: str, version: str) -> Any:
    return mg.Info(ctx, path, version)


def Mod(mg: ModuleGetter, ctx: Any, path: str, version: str) -> bytes:
    return mg.Mod(ctx, path, version)


def ContentDir(mg: ModuleGetter, ctx: Any, path: str, version: str) -> Any:
    return mg.ContentDir(ctx, path, version)


def SourceInfo(mg: ModuleGetter, ctx: Any, path: str, version: str) -> Any:
    return mg.SourceInfo(ctx, path, version)


def SourceFS(mg: ModuleGetter) -> Tuple[str, Any]:
    return mg.SourceFS()


def String(mg: ModuleGetter) -> str:
    return mg.String()


def Open(mg: ModuleGetter, ctx: Any, path: str, version: str) -> Optional[BinaryIO]:
    if hasattr(mg, "Open"):
        return mg.Open(ctx, path, version)
    return None


def Search(mg: ModuleGetter, ctx: Any, q: str, limit: int) -> List[Any]:
    if hasattr(mg, "Search"):
        return mg.Search(ctx, q, limit)
    return []


def HasChanged(mg: ModuleGetter, ctx: Any, m: Any) -> Tuple[bool, Optional[BaseException]]:
    if hasattr(mg, "HasChanged"):
        return mg.HasChanged(ctx, m)
    return False, None


__all__ = [
    "ModuleGetter",
    "SearchableModuleGetter",
    "VolatileModuleGetter",
    "NewProxyModuleGetter",
    "NewDirectoryModuleGetter",
    "NewGoPackagesModuleGetter",
    "NewGoPackagesStdlibModuleGetter",
    "NewStdlibZipModuleGetter",
    "NewModCacheGetter",
    "Info",
    "Mod",
    "ContentDir",
    "SourceInfo",
    "SourceFS",
    "String",
    "Open",
    "Search",
    "HasChanged",
    "LocalVersion",
    "LocalCommitTime",
]
