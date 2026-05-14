"""Python port of internal/symbol/apigodoc.go.

Parses ``$GOROOT/api/go*.txt`` (and per-package ``v*.txt``) files into
``apiVersions`` (``Dict[str, pkgAPIVersions]``). Mirrors Go's
``ParsePackageAPIInfo``, ``LoadAPIFiles``, and ``parseRow``.
"""
from __future__ import annotations

import dataclasses
import glob
import os
import re
from typing import Dict, List, Optional, Tuple

from internal.symbol.compare import pkgAPIVersions


# Re-export ``pkgAPIVersions`` for callers that import from apigodoc.
__all__ = [
    "ParsePackageAPIInfo",
    "LoadAPIFiles",
    "apiVersions",
    "pkgAPIVersions",
    "versionedRow",
    "parseRow",
]


apiVersions = Dict[str, pkgAPIVersions]


@dataclasses.dataclass
class versionedRow:
    pkg: str = ""
    kind: str = ""  # "type", "func", "method", "field", "const", "var"
    recv: str = ""  # for methods
    name: str = ""
    structName: str = ""


def ParsePackageAPIInfo(files: List[str]
                         ) -> Tuple[Optional[Dict[str, pkgAPIVersions]], Optional[BaseException]]:
    """Parse a list of api/*.txt files and return ``apiVersions``."""
    from internal.version import _semver_compare  # local: avoid cycle  # type: ignore

    def file_version(name: str) -> str:
        base = os.path.basename(name)
        v = base[:-4] if base.endswith(".txt") else base
        if base.startswith("go"):
            try:
                from internal import stdlib
                v = stdlib.VersionForTag(v)
            except Exception:
                # If stdlib helpers aren't available, fall back to lexical.
                pass
        return v

    files = sorted(files, key=file_version, reverse=True)

    res: Dict[str, pkgAPIVersions] = {}
    for f in files:
        err = _parse_file(f, res)
        if err is not None:
            return None, err

    if not res:
        return None, RuntimeError("apiVersions should not be empty")
    return res, None


def LoadAPIFiles(pkg_path: str, dir_path: str) -> Tuple[List[str], Optional[BaseException]]:
    try:
        from internal import stdlib
        in_stdlib = stdlib.Contains(pkg_path)
        from internal.util import GOROOT
        goroot = GOROOT()
    except Exception:
        in_stdlib = False
        goroot = ""
    if in_stdlib and goroot:
        api_glob = os.path.join(goroot, "api", "go*.txt")
    else:
        api_glob = os.path.join(dir_path, pkg_path, "v*.txt")
    files = sorted(glob.glob(api_glob))
    if not files:
        return [], RuntimeError(f"no files matching {api_glob!r}")
    return files, None


def _parse_file(filename: str, res: Dict[str, pkgAPIVersions]) -> Optional[BaseException]:
    base = os.path.basename(filename)
    ver = base[:-4] if base.endswith(".txt") else base
    try:
        with open(filename, encoding="utf-8") as f:
            for line in f:
                row, ok = parseRow(line.rstrip("\n"))
                if not ok:
                    continue
                pkgi = res.setdefault(row.pkg, pkgAPIVersions())
                if row.kind == "const":
                    pkgi.constSince[row.name] = ver
                elif row.kind == "var":
                    pkgi.varSince[row.name] = ver
                elif row.kind == "func":
                    pkgi.funcSince[row.name] = ver
                elif row.kind == "type":
                    pkgi.typeSince[row.name] = ver
                elif row.kind == "method":
                    pkgi.methodSince.setdefault(row.recv, {})[row.name] = ver
                elif row.kind == "field":
                    pkgi.fieldSince.setdefault(row.structName, {})[row.name] = ver
        return None
    except BaseException as e:
        return RuntimeError(f"parseFile({filename!r}): {e}")


_PKG_NAME_RE = re.compile(r"[A-Za-z0-9./-]+")


def parseRow(s: str) -> Tuple[versionedRow, bool]:
    vr = versionedRow()
    if not s.startswith("pkg "):
        return vr, False
    rest = s[len("pkg "):]
    m = _PKG_NAME_RE.match(rest)
    if not m:
        return vr, False
    vr.pkg = m.group(0)
    rest = rest[m.end():]
    if not rest.startswith(", "):
        return vr, False
    rest = rest[2:]

    if rest.startswith("type "):
        rest = rest[len("type "):]
        sp = rest.find(" ")
        if sp == -1:
            return vr, False
        vr.name, rest = rest[:sp], rest[sp + 1:]
        if rest.startswith("struct, "):
            rest = rest[len("struct, "):]
            i = rest.find(" ")
            if i != -1:
                vr.kind = "field"
                vr.structName = vr.name
                vr.name = rest[:i]
                return vr, True
        elif rest.startswith("interface, "):
            rest = rest[len("interface, "):]
            i = rest.find("(")
            if i != -1:
                vr.kind = "method"
                vr.recv = vr.name
                vr.name = rest[:i]
                return vr, True
        else:
            vr.kind = "type"
            return vr, True
    elif rest.startswith("const "):
        vr.kind = "const"
        rest = rest[len("const "):]
        i = rest.find(" ")
        if i != -1:
            vr.name = rest[:i]
            return vr, True
    elif rest.startswith("var "):
        vr.kind = "var"
        rest = rest[len("var "):]
        i = rest.find(" ")
        if i != -1:
            vr.name = rest[:i]
            return vr, True
    elif rest.startswith("func "):
        vr.kind = "func"
        rest = rest[len("func "):]
        i = rest.find("(")
        if i != -1:
            vr.name = rest[:i]
            return vr, True
    elif rest.startswith("method "):
        vr.kind = "method"
        rest = rest[len("method "):]
        sp = rest.find(" ")
        if sp == -1:
            return vr, False
        recv = rest[:sp].strip("()")
        if recv.startswith("*"):
            recv = recv[1:]
        vr.recv = recv
        rest = rest[sp + 1:]
        i = rest.find("(")
        if i == -1:
            return vr, False
        vr.name = rest[:i]
        return vr, True

    return vr, False
