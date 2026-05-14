"""Python port of internal/frontend/section.go."""
from __future__ import annotations

import dataclasses
from typing import Callable, List, Optional, Tuple

import internal as _internal


@dataclasses.dataclass
class Section:
    Prefix: str = ""
    Subs: Optional[List["Section"]] = None
    NumLines: int = 0


def _new_section(prefix: str) -> Section:
    return Section(Prefix=prefix, Subs=None, NumLines=0)


def _add(parent: Section, sub: Section) -> None:
    if parent.Subs is None:
        parent.Subs = []
    parent.Subs.append(sub)
    if sub.Subs is None:
        parent.NumLines += 1
    else:
        parent.NumLines += sub.NumLines


PrefixFunc = Callable[[str, str], str]


def Sections(lines: List[str], nextPrefix: PrefixFunc) -> List[Section]:
    s, _ = _section("", lines, nextPrefix)
    return s.Subs or []


def _section(prefix: str, lines: List[str], nextPrefix: PrefixFunc
                ) -> Tuple[Section, List[str]]:
    s = _new_section(prefix)
    while lines:
        l = lines[0]
        if not l.startswith(prefix):
            break
        np = nextPrefix(l, prefix)
        if not np:
            sub = _new_section(l)
            lines = lines[1:]
        else:
            sub, lines = _section(np, lines, nextPrefix)
        _add(s, sub)
    if s.Subs is not None and len(s.Subs) == 1 and prefix != "":
        s = s.Subs[0]
    return s, lines


def nextPrefixAccount(path: str, pre: str) -> str:
    if path == pre:
        return ""
    parts = path.split("/")
    prefix1, acct_parts = _account_prefix(parts)
    if pre == "":
        return prefix1
    if pre == prefix1:
        joined = "/".join(parts[: len(acct_parts) + 1])
        if joined != path:
            joined += "/"
        return joined
    return ""


def _account_prefix(parts: List[str]) -> Tuple[str, List[str]]:
    host = parts[0] if parts else ""
    if _internal.VCSHostWithThreeElementRepoName(host):
        n = 1
    elif host == "gopkg.in":
        n = 1
    elif host == "hub.jazz.net":
        n = 2
    else:
        n = 0
    if n >= len(parts) - 1:
        return "/".join(parts), parts
    return "/".join(parts[: n + 1]) + "/", parts[: n + 1]


__all__ = ["Section", "Sections", "nextPrefixAccount"]
