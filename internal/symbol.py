"""Python port of internal/symbol.go."""
from __future__ import annotations

import dataclasses
import functools
from typing import Dict, List, Optional, Tuple


SymbolSection = str
SymbolSectionConstants: SymbolSection = "Constants"
SymbolSectionVariables: SymbolSection = "Variables"
SymbolSectionFunctions: SymbolSection = "Functions"
SymbolSectionTypes: SymbolSection = "Types"


SymbolKind = str
SymbolKindConstant: SymbolKind = "Constant"
SymbolKindVariable: SymbolKind = "Variable"
SymbolKindFunction: SymbolKind = "Function"
SymbolKindType: SymbolKind = "Type"
SymbolKindField: SymbolKind = "Field"
SymbolKindMethod: SymbolKind = "Method"


@dataclasses.dataclass(frozen=True)
class SymbolMeta:
    Name: str = ""
    Synopsis: str = ""
    Section: SymbolSection = SymbolSectionFunctions
    Kind: SymbolKind = SymbolKindFunction
    ParentName: str = ""


@dataclasses.dataclass
class Symbol:
    Name: str = ""
    Synopsis: str = ""
    Section: SymbolSection = SymbolSectionFunctions
    Kind: SymbolKind = SymbolKindFunction
    ParentName: str = ""
    Children: List[SymbolMeta] = dataclasses.field(default_factory=list)
    GOOS: str = ""
    GOARCH: str = ""


@dataclasses.dataclass
class SymbolBuildContexts:
    builds: Dict = dataclasses.field(default_factory=dict)

    def BuildContexts(self) -> List:
        return sorted(self.builds.keys(), key=lambda b: b.GOOS)

    def AddBuildContext(self, build) -> None:
        import internal as _internal
        if build != _internal.BuildContextAll:
            self.builds[build] = True
            return
        for b in _internal.BuildContexts:
            self.builds[b] = True

    def SupportsBuild(self, build) -> bool:
        import internal as _internal
        if build == _internal.BuildContextAll:
            return len(self.builds) > 0
        return self.builds.get(build, False)

    def InAll(self) -> bool:
        import internal as _internal
        return len(self.builds) == len(_internal.BuildContexts)

    def RemoveBuildContexts(self) -> None:
        self.builds = {}


@dataclasses.dataclass
class SymbolHistory:
    m: Dict[str, Dict[str, Dict[SymbolMeta, SymbolBuildContexts]]] = dataclasses.field(default_factory=dict)

    def SymbolsAtVersion(self, v: str) -> Dict[str, Dict[SymbolMeta, SymbolBuildContexts]]:
        return self.m.get(v, {})

    def Versions(self) -> List[str]:
        from internal.version import version as _vmod
        cmp = _vmod._semver_compare
        return sorted(self.m.keys(), key=functools.cmp_to_key(cmp))

    def GetSymbol(self, name: str, v: str, build) -> Tuple[Optional[SymbolMeta], Optional[BaseException]]:
        sav = self.m.get(v)
        if sav is None:
            return None, RuntimeError(f"version {v!r} could not be found: {name!r}")
        stu = sav.get(name)
        if stu is None:
            return None, RuntimeError(f"symbol {name!r} could not be found at version {v!r}")
        for sm, us in stu.items():
            if us.SupportsBuild(build):
                return sm, None
        return None, RuntimeError(f"symbol {name!r} does not have build {build} at version {v!r}")

    def AddSymbol(self, sm: SymbolMeta, v: str, build) -> None:
        sav = self.m.setdefault(v, {})
        stu = sav.setdefault(sm.Name, {})
        us = stu.get(sm)
        if us is None:
            us = SymbolBuildContexts()
            stu[sm] = us
        us.AddBuildContext(build)


def NewSymbolHistory() -> SymbolHistory:
    return SymbolHistory()
