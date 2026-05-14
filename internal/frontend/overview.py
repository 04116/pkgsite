"""Python port of internal/frontend/overview.go.

Image/link rewriting helpers used when rendering a README. The Go
implementation rewrites relative image paths so that the discovery
site can host them; the Python port mirrors the behaviour.
"""
from __future__ import annotations

import logging
import os.path
import re
import urllib.parse
from html.parser import HTMLParser
from typing import Any, Optional, Tuple


_log = logging.getLogger("pkgsite.frontend.overview")


def isMarkdown(filename: str) -> bool:
    ext = os.path.splitext(filename)[1].lower()
    return ext in (".md", ".markdown")


def translateLink(dest: str, info: Any, useRaw: bool, readme: Any) -> str:
    """Rewrite a relative ``dest`` to point at the README's repo host.

    Mirrors the Go logic: absolute github links are normalized to
    ``/raw/`` paths for images; relative paths join the README directory.
    Returns the empty string when the link should be left alone or
    cannot be rewritten.
    """
    try:
        destURL = urllib.parse.urlparse(dest)
    except ValueError:
        return ""
    if destURL.scheme and destURL.netloc:
        if destURL.hostname != "github.com":
            return ""
        if destURL.path.endswith(".md"):
            return ""
        parts = destURL.path.split("/")
        if len(parts) < 4 or parts[3] != "blob":
            return ""
        parts[3] = "raw"
        new_path = "/".join(parts)
        return urllib.parse.urlunparse(destURL._replace(path=new_path))
    if not destURL.path:
        return "#readme-" + (destURL.fragment or "")
    readme_path = getattr(readme, "Filepath", "") if readme is not None else ""
    base = os.path.dirname(readme_path)
    cleaned = os.path.normpath(destURL.path.strip())
    rel = os.path.normpath(os.path.join(base, cleaned)) if base else cleaned
    rel = rel.replace(os.sep, "/")
    if info is None:
        return rel
    if useRaw and hasattr(info, "RawURL"):
        return info.RawURL(rel)
    if hasattr(info, "FileURL"):
        return info.FileURL(rel)
    return rel


class _ImageRewriter(HTMLParser):
    def __init__(self, info: Any, readme: Any) -> None:
        super().__init__(convert_charrefs=False)
        self._info = info
        self._readme = readme
        self.parts: list = []
        self.changed = False

    def handle_starttag(self, tag, attrs):
        new_attrs = []
        changed_here = False
        for k, v in attrs:
            if tag in ("img", "source") and k in ("src", "srcset") and v:
                rewritten = translateLink(v, self._info, True, self._readme)
                if rewritten:
                    v = rewritten
                    changed_here = True
            new_attrs.append((k, v))
        if changed_here:
            self.changed = True
        attr_str = "".join(f' {k}="{(v or "").replace("\"", "&quot;")}"' for k, v in new_attrs)
        self.parts.append(f"<{tag}{attr_str}>")

    def handle_endtag(self, tag):
        self.parts.append(f"</{tag}>")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        # Self-closing tags emitted as the start tag are fine for HTML.

    def handle_data(self, data):
        self.parts.append(data)

    def handle_entityref(self, name):
        self.parts.append(f"&{name};")

    def handle_charref(self, name):
        self.parts.append(f"&#{name};")

    def handle_comment(self, data):
        self.parts.append(f"<!--{data}-->")


def translateHTML(htmlText: bytes, info: Any, readme: Any
                     ) -> Tuple[bytes, Optional[BaseException]]:
    """Rewrite image src/srcset attributes in ``htmlText``."""
    if isinstance(htmlText, str):
        text = htmlText
    else:
        text = htmlText.decode("utf-8", errors="replace")
    try:
        parser = _ImageRewriter(info, readme)
        parser.feed(text)
        parser.close()
    except BaseException as e:
        return htmlText, e
    if parser.changed:
        return "".join(parser.parts).encode("utf-8"), None
    if isinstance(htmlText, str):
        return htmlText.encode("utf-8"), None
    return htmlText, None


__all__ = ["isMarkdown", "translateLink", "translateHTML"]
