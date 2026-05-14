"""Python port of internal/build_context.go."""
from __future__ import annotations

import dataclasses
from typing import List, Optional, Tuple


All = "all"


@dataclasses.dataclass(frozen=True)
class BuildContext:
    GOOS: str = ""
    GOARCH: str = ""

    def String(self) -> str:
        return f"{self.GOOS}/{self.GOARCH}"

    def Match(self, target: "BuildContext") -> bool:
        def match(pat: str, targ: str) -> bool:
            return pat == "" or targ == All or pat == targ
        return match(self.GOOS, target.GOOS) and match(self.GOARCH, target.GOARCH)


BuildContextAll = BuildContext(All, All)
BuildContextLinux = BuildContext("linux", "amd64")
BuildContextWindows = BuildContext("windows", "amd64")
BuildContextDarwin = BuildContext("darwin", "amd64")
BuildContextJS = BuildContext("js", "wasm")


BuildContexts: List[BuildContext] = [
    BuildContextLinux,
    BuildContextWindows,
    BuildContextDarwin,
    BuildContextJS,
]


def CompareBuildContexts(c1: BuildContext, c2: BuildContext) -> int:
    if c1 == c2:
        return 0
    if c1 == BuildContextAll:
        return 0 if c2 == BuildContextAll else -1
    if c2 == BuildContextAll:
        return 1

    def pos(c: BuildContext) -> int:
        for i, d in enumerate(BuildContexts):
            if c == d:
                return i
        return len(BuildContexts)
    return pos(c1) - pos(c2)


def DocumentationForBuildContext(docs: list, bc: BuildContext):
    best_doc = None
    best_bc = BuildContext()
    for d in docs:
        dbc = BuildContext(GOOS=d.GOOS, GOARCH=d.GOARCH)
        if bc.Match(dbc) and (best_doc is None or CompareBuildContexts(dbc, best_bc) < 0):
            best_doc = d
            best_bc = dbc
    return best_doc


def MatchingBuildContext(bcs: List[BuildContext],
                          bc: BuildContext) -> Tuple[BuildContext, bool]:
    best = BuildContext()
    found = False
    for c in bcs:
        if bc.Match(c):
            if not found or CompareBuildContexts(c, best) < 0:
                best = c
                found = True
    return best, found


def SortedBuildContexts(bcs: List[BuildContext]) -> List[BuildContext]:
    import functools
    return sorted(bcs, key=functools.cmp_to_key(CompareBuildContexts))
