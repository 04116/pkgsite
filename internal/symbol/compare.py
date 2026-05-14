"""Python port of internal/symbol/compare.go.

Mirrors Go's ``CompareAPIVersions``. Takes a SymbolHistory-like object
and a structured ``apiVersions`` mapping (the ``pkgAPIVersions`` Go
struct ported as a dataclass below) and returns a sorted list of error
messages describing mismatches.
"""
from __future__ import annotations

import dataclasses
from typing import Any, Dict, List, Optional, Tuple

from internal.symbol.intro import IntroducedHistory
from internal.symbol.stdlib import pathToEmbeddedMethods, pathToExceptions


@dataclasses.dataclass
class pkgAPIVersions:
    """Mirror of Go ``pkgAPIVersions`` struct (constSince/varSince/funcSince/typeSince/methodSince/fieldSince)."""

    constSince: Dict[str, str] = dataclasses.field(default_factory=dict)
    varSince: Dict[str, str] = dataclasses.field(default_factory=dict)
    funcSince: Dict[str, str] = dataclasses.field(default_factory=dict)
    typeSince: Dict[str, str] = dataclasses.field(default_factory=dict)
    methodSince: Dict[str, Dict[str, str]] = dataclasses.field(default_factory=dict)
    fieldSince: Dict[str, Dict[str, str]] = dataclasses.field(default_factory=dict)


def CompareAPIVersions(path: str, api_versions: pkgAPIVersions, in_sh: Any
                        ) -> Tuple[List[str], Optional[BaseException]]:
    sh, err = IntroducedHistory(in_sh)
    if err is not None:
        return [], err

    # Lazily import stdlib helpers; only stdlib paths exercise them.
    try:
        from internal import stdlib
    except ImportError:  # pragma: no cover - stdlib subpkg may not be ported
        stdlib = None  # type: ignore[assignment]

    in_stdlib = bool(stdlib and getattr(stdlib, "Contains", lambda _p: False)(path))

    got_name_to_version: Dict[str, str] = {}
    for v in sh.Versions():
        nts = sh.SymbolsAtVersion(v)
        if in_stdlib:
            v2, terr = stdlib.TagForVersion(v)
            if terr is not None:
                return [], terr
            v = v2
        for name in (nts.keys() if hasattr(nts, "keys") else nts):
            got_name_to_version.setdefault(name, v)

    errors: List[str] = []

    def should_skip(name: str) -> bool:
        if name.endswith("embedded"):
            return True
        methods = pathToEmbeddedMethods.get(path)
        if methods and name in methods:
            return True
        exceptions = pathToExceptions.get(path)
        if exceptions and name in exceptions:
            return True
        return False

    def check(name: str, want_version: str) -> None:
        if in_stdlib and should_skip(name):
            return
        got = got_name_to_version.pop(name, None)
        if got is None:
            if not in_stdlib:
                errors.append(f"not found: (want {want_version!r}) {name!r} \n")
        elif got != want_version:
            errors.append(f"mismatch: (want {want_version!r} | got {got!r}) {name!r}\n")

    for m in (api_versions.constSince, api_versions.varSince,
              api_versions.funcSince, api_versions.typeSince):
        for name, version in m.items():
            check(name, version)
    for typ, methods in api_versions.methodSince.items():
        for name, version in methods.items():
            t = typ.lstrip("*")
            check(f"{t}.{name}", version)
    for typ, fields in api_versions.fieldSince.items():
        for name, version in fields.items():
            check(f"{typ}.{name}", version)
    if not in_stdlib:
        for name, version in got_name_to_version.items():
            errors.append(f"got extra symbol: {name!r} {version!r}\n")
    errors.sort()
    return errors, None
