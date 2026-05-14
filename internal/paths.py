"""Python port of internal/paths.go.

``VCSHostWithThreeElementRepoName`` and ``CandidateModulePaths``.
"""
from __future__ import annotations

import re
from typing import List, Optional


_THREE_ELEMENT_VCS_HOSTS = frozenset({
    "git.sr.ht",
    "gitea.com",
    "gitee.com",
    "gitlab.com",
    "hg.sr.ht",
    "bitbucket.org",
    "github.com",
    "golang.org",
})


def VCSHostWithThreeElementRepoName(hostname: str) -> bool:
    return hostname in _THREE_ELEMENT_VCS_HOSTS


# Module/import path validators mirror what golang.org/x/mod/module enforces:
# - non-empty, no leading/trailing slash, no double slashes
# - each element matches [A-Za-z0-9_.~+-]+ and is not all dots
# - elements may not begin/end with a dot
_PATH_ELEMENT = re.compile(r"^[A-Za-z0-9_.~+\-]+$")


def _check_path(path: str) -> Optional[BaseException]:
    if not path or path.startswith("/") or path.endswith("/"):
        return ValueError("invalid path")
    if "//" in path:
        return ValueError("invalid path")
    for el in path.split("/"):
        if not _PATH_ELEMENT.match(el):
            return ValueError(f"invalid path element: {el!r}")
        if el.startswith(".") or el.endswith("."):
            return ValueError(f"invalid path element: {el!r}")
        if all(ch == "." for ch in el):
            return ValueError(f"invalid path element: {el!r}")
    return None


def CandidateModulePaths(full_path: str) -> Optional[List[str]]:
    from internal import stdlib as _stdlib
    if _stdlib.Contains(full_path):
        if _check_path(full_path) is not None:
            return None
        return ["std"]
    out: List[str] = []
    p = full_path
    while p and p != "." and p != "/":
        if _check_path(p) is None:
            out.append(p)
        next_p = p.rsplit("/", 1)[0] if "/" in p else "."
        if next_p == p:
            break
        p = next_p
    if not out:
        return None
    if not VCSHostWithThreeElementRepoName(out[-1]):
        return out
    if len(out) < 3:
        return None
    return out[:-2]
