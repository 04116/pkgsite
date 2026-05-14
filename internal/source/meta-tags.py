"""Python port of internal/source/meta-tags.go.

Parses ``go-import`` and ``go-source`` ``<meta>`` tags from an HTML
document, returning a ``sourceMeta`` describing the repository.

Filename keeps the original Go hyphen for 1:1 layout. Because Python
``import`` does not accept hyphens, ``internal/source/__init__.py``
loads this file via ``importlib.util`` and re-exports its symbols.
"""
from __future__ import annotations

import dataclasses
import html.parser
from typing import List, Optional, Tuple


@dataclasses.dataclass
class sourceMeta:
    repoRootPrefix: str = ""
    repoURL: str = ""
    repoSubdir: str = ""
    dirTemplate: str = ""
    fileTemplate: str = ""


class _MetaParser(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.metas: List[dict] = []
        self.in_head = True

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag.lower() == "body":
            self.in_head = False
            return
        if not self.in_head or tag.lower() != "meta":
            return
        d = {k.lower(): (v or "") for k, v in attrs}
        self.metas.append(d)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "head":
            self.in_head = False


def parseMeta(import_path: str, body) -> Tuple[Optional[sourceMeta], Optional[BaseException]]:
    error_message = "go-import and go-source meta tags not found"
    parser = _MetaParser()
    text = body.decode(errors="replace") if isinstance(body, (bytes, bytearray)) else body
    try:
        parser.feed(text)
    except BaseException as e:
        return None, RuntimeError(f"parseMeta: {e}")

    sm: Optional[sourceMeta] = None
    for meta in parser.metas:
        name_attr = meta.get("name", "")
        if name_attr not in ("go-import", "go-source"):
            continue
        fields = meta.get("content", "").split()
        if not fields:
            continue
        repo_root_prefix = fields[0]
        if not import_path.startswith(repo_root_prefix):
            continue
        if not (len(import_path) == len(repo_root_prefix)
                or import_path[len(repo_root_prefix)] == "/"):
            continue

        if name_attr == "go-import":
            repo_subdir = ""
            if len(fields) == 4:
                repo_subdir = fields[3]
            elif len(fields) != 3:
                error_message = "go-import meta tag content attribute does not have three or four fields"
                continue
            if fields[1] == "mod":
                continue
            if sm is not None:
                sm = None
                error_message = "more than one go-import meta tag found"
                break
            sm = sourceMeta(repoRootPrefix=repo_root_prefix,
                            repoURL=fields[2], repoSubdir=repo_subdir)
            continue

        if name_attr == "go-source":
            if len(fields) != 4:
                error_message = "go-source meta tag content attribute does not have four fields"
                continue
            if sm is not None and sm.repoRootPrefix != repo_root_prefix:
                error_message = (
                    f"import path prefixes {sm.repoRootPrefix!r} for go-import "
                    f"and {repo_root_prefix!r} for go-source disagree"
                )
                sm = None
                break
            repo_url = fields[1]
            repo_subdir = sm.repoSubdir if sm is not None else ""
            if repo_url == "_":
                if sm is None:
                    error_message = 'go-source repo is "_", but no previous go-import tag'
                    break
                repo_url = sm.repoURL
            sm = sourceMeta(
                repoRootPrefix=repo_root_prefix,
                repoURL=repo_url,
                repoSubdir=repo_subdir,
                dirTemplate=fields[2],
                fileTemplate=fields[3],
            )
            break

    if sm is None:
        from internal import derrors as _derrors
        return None, RuntimeError(f"{error_message}: {_derrors.NotFound}")
    return sm, None


def attrValue(attrs: List[Tuple[str, str]], name: str) -> str:
    for k, v in attrs:
        if k.lower() == name.lower():
            return v
    return ""
