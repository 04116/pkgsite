"""Python port of internal/frontend/versions/symbol.go."""
from __future__ import annotations

import dataclasses
from typing import Dict, List, Optional, Tuple

import internal as _internal
from internal import stdlib as _stdlib


@dataclasses.dataclass
class Symbol:
    Name: str = ""
    Synopsis: str = ""
    Section: str = ""
    Kind: str = ""
    Link: str = ""
    Children: List["Symbol"] = dataclasses.field(default_factory=list)
    Builds: List[str] = dataclasses.field(default_factory=list)
    builds: dict = dataclasses.field(default_factory=dict)
    New: bool = False

    def addBuilds(self, *builds) -> None:
        for b in builds:
            self.builds[b] = True


def symbolLink(pkgURLPath: str, name: str, builds: List) -> str:
    all_builds = getattr(_internal, "BuildContexts", [])
    if len(builds) == len(all_builds):
        return f"{pkgURLPath}#{name}"
    if not builds:
        return f"{pkgURLPath}#{name}"
    goos = getattr(builds[0], "GOOS", "")
    return f"{pkgURLPath}?GOOS={goos}#{name}"


def createParent(parentName: str, pkgURLPath: str, *builds) -> Symbol:
    s = Symbol(
        Name=parentName,
        Synopsis=f"type {parentName}",
        Section=getattr(_internal, "SymbolSectionTypes", "Types"),
        Kind=getattr(_internal, "SymbolKindType", "Type"),
        Link=symbolLink(pkgURLPath, parentName, list(builds)),
    )
    s.addBuilds(*builds)
    return s


def _compare_string_slices(a: List[str], b: List[str]) -> int:
    for i, s in enumerate(a):
        if i >= len(b):
            return 1
        if s < b[i]:
            return -1
        if s > b[i]:
            return 1
    if len(a) == len(b):
        return 0
    return -1


def sortSymbolsGroup(syms: List[Symbol]) -> None:
    def key(s: Symbol) -> Tuple[str, Tuple[int, ...]]:
        return (s.Synopsis, tuple(map(ord, "".join(s.Builds))))
    syms.sort(key=lambda s: (s.Synopsis, s.Builds))


def sortSymbols(symbols: List[Symbol]) -> List[List[Symbol]]:
    section_constants = getattr(_internal, "SymbolSectionConstants", "Constants")
    section_variables = getattr(_internal, "SymbolSectionVariables", "Variables")
    section_functions = getattr(_internal, "SymbolSectionFunctions", "Functions")
    section_types = getattr(_internal, "SymbolSectionTypes", "Types")
    kind_field = getattr(_internal, "SymbolKindField", "Field")
    kind_const = getattr(_internal, "SymbolKindConstant", "Constant")
    kind_var = getattr(_internal, "SymbolKindVariable", "Variable")
    kind_func = getattr(_internal, "SymbolKindFunction", "Function")
    kind_method = getattr(_internal, "SymbolKindMethod", "Method")

    sm: Dict[str, List[Symbol]] = {}
    for parent in symbols:
        sm.setdefault(parent.Section, []).append(parent)
        # Trim Go interface markers off the synopsis so sortSymbolsGroup
        # produces stable orderings.
        if parent.Synopsis.endswith("{ ... }"):
            parent.Synopsis = parent.Synopsis[: -len("{ ... }")].rstrip()
        elif parent.Synopsis.endswith("{}"):
            parent.Synopsis = parent.Synopsis[:-2].rstrip()
        cm: Dict[str, List[Symbol]] = {}
        for c in parent.Children:
            cm.setdefault(c.Kind, []).append(c)
        for syms in cm.values():
            sortSymbolsGroup(syms)
        ordered = (
            cm.get(kind_field, [])
            + cm.get(kind_const, [])
            + cm.get(kind_var, [])
            + cm.get(kind_func, [])
        )
        if "interface" in parent.Synopsis:
            parent.Children = cm.get(kind_method, []) + ordered
        else:
            parent.Children = ordered + cm.get(kind_method, [])
    for syms in sm.values():
        sortSymbolsGroup(syms)
    out: List[List[Symbol]] = []
    for section in (section_constants, section_variables, section_functions,
                     section_types):
        if section in sm:
            out.append(sm[section])
    return out


def ParseVersionsDetails(vd) -> Tuple[object, Optional[BaseException]]:
    """Build a SymbolHistory from a populated :class:`VersionsDetails`."""
    sh = _internal.NewSymbolHistory()
    if not getattr(vd, "ThisModule", None):
        return sh, None
    for vl in vd.ThisModule:
        for vs in vl.Versions:
            v = vs.Version
            if vd.ThisModule[0].ModulePath == _stdlib.ModulePath:
                try:
                    v = _stdlib.VersionForTag(v) or v
                except BaseException:
                    pass
            for syms in vs.Symbols:
                for s in syms:
                    if s.New:
                        _add_symbol(s, v, sh, s.Builds)
                    for c in s.Children:
                        _add_symbol(c, v, sh, s.Builds)
    return sh, None


def _add_symbol(s: Symbol, v: str, sh, builds: List[str]) -> None:
    sm = _internal.SymbolMeta(Name=s.Name)
    if not builds:
        sh.AddSymbol(sm, v, _internal.BuildContextAll)
        return
    for b in builds:
        goos = b.split("/", 1)[0]
        build = None
        if goos == "linux":
            build = getattr(_internal, "BuildContextLinux", None)
        elif goos == "darwin":
            build = getattr(_internal, "BuildContextDarwin", None)
        elif goos == "windows":
            build = getattr(_internal, "BuildContextWindows", None)
        elif goos == "js":
            build = getattr(_internal, "BuildContextJS", None)
        if build is not None:
            sh.AddSymbol(sm, v, build)


__all__ = [
    "Symbol",
    "symbolLink",
    "createParent",
    "sortSymbols",
    "sortSymbolsGroup",
    "ParseVersionsDetails",
]
