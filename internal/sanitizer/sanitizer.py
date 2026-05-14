"""Python port of internal/sanitizer/sanitizer.go.

A simple HTML sanitizer that mirrors Go's allow-list approach. Removes
any element not in ``allowElems`` and any attribute not in ``allowAttrs``
(per-element + global). Adds ``rel="nofollow"`` to anchor tags with an
``href``.

This is a minimal but working subset: it does not implement every regex
validator from the Go source. Disallowed elements have their text content
preserved (matching Go's "extract sanitized children" behaviour) for the
common subset of structural tags.
"""
from __future__ import annotations

import html
import html.parser
import re
from typing import Dict, List, Optional, Set, Tuple


# ---- allow lists -----------------------------------------------------------


allowElems: Set[str] = {
    "a", "abbr", "article", "aside", "b", "bdi", "bdo", "blockquote", "br",
    "caption", "cite", "code", "col", "colgroup", "details", "dd", "del",
    "div", "dl", "dt", "em", "figcaption", "figure", "h1", "h2", "h3",
    "h4", "h5", "h6", "hr", "i", "img", "ins", "li", "mark", "ol", "p",
    "picture", "pre", "q", "rp", "rt", "ruby", "s", "samp", "section",
    "small", "source", "span", "strike", "strong", "sub", "sup", "summary",
    "table", "tbody", "tfoot", "thead", "time", "td", "th", "tr", "tt",
    "u", "ul", "var", "wbr",
}

# Tags whose subtree is dropped entirely (Go: ``frame``, ``script``, ``style``...).
dropSubtreeTags: Set[str] = {
    "frame", "frameset", "iframe", "noembed", "noframes", "noscript",
    "nostyle", "object", "script", "style", "title",
}

_global_attrs: Set[str] = {"dir", "lang", "id", "title", "class"}

# Per-element extra allowed attributes.
_element_attrs: Dict[str, Set[str]] = {
    "a": {"href", "name", "target"},
    "blockquote": {"cite"},
    "bdi": {"dir"},
    "bdo": {"dir"},
    "details": {"open"},
    "div": {"align", "width", "role", "aria-level"},
    "del": {"cite", "datetime"},
    "img": {"src", "alt", "height", "width", "usemap", "align"},
    "ins": {"cite", "datetime"},
    "p": {"align", "width"},
    "q": {"cite"},
    "time": {"datetime"},
    "ol": {"type"},
    "li": {"value"},
    "table": {"border", "cellpadding", "cellspacing", "summary"},
    "th": {"colspan", "rowspan", "scope"},
    "td": {"colspan", "rowspan"},
    "source": {"media", "srcset"},
    "col": {"span"},
    "colgroup": {"span"},
}


_url_attrs = {"href", "src", "cite", "srcset"}
_unsafe_url = re.compile(r"^\s*(javascript|data|vbscript)\s*:", re.IGNORECASE)


# ---- sanitizer -------------------------------------------------------------


class _Sanitizer(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._stack: List[Tuple[str, bool]] = []  # (tag, kept)
        self._drop_depth = 0
        self.out: List[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if self._drop_depth > 0:
            return
        tag = tag.lower()
        if tag in dropSubtreeTags:
            self._drop_depth = 1
            self._stack.append((tag, False))
            return
        if tag not in allowElems:
            self._stack.append((tag, False))
            return

        kept = self._render_attrs(tag, attrs)
        self.out.append("<" + tag)
        for k, v in kept:
            self.out.append(f' {k}="{html.escape(v, quote=True)}"')
        self.out.append(">")
        self._stack.append((tag, True))

    def handle_startendtag(self, tag: str, attrs: list) -> None:
        if self._drop_depth > 0:
            return
        tag = tag.lower()
        if tag in dropSubtreeTags or tag not in allowElems:
            return
        kept = self._render_attrs(tag, attrs)
        self.out.append("<" + tag)
        for k, v in kept:
            self.out.append(f' {k}="{html.escape(v, quote=True)}"')
        self.out.append("/>")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if not self._stack:
            return
        opened_tag, kept = self._stack.pop()
        if self._drop_depth > 0 and tag in dropSubtreeTags:
            self._drop_depth = 0
            return
        if kept:
            self.out.append(f"</{opened_tag}>")

    def handle_data(self, data: str) -> None:
        if self._drop_depth > 0:
            return
        self.out.append(html.escape(data, quote=False))

    def _render_attrs(self, tag: str, attrs: list) -> List[Tuple[str, str]]:
        allowed = _global_attrs | _element_attrs.get(tag, set())
        kept: List[Tuple[str, str]] = []
        has_href = False
        has_rel = False
        for k, v in attrs:
            if v is None:
                v = ""
            k = k.lower()
            if k not in allowed:
                continue
            if k in _url_attrs and _unsafe_url.match(v):
                continue
            if k == "href":
                has_href = True
            if k == "rel":
                has_rel = True
                v = "nofollow"
            kept.append((k, v))
        if tag == "a":
            if not kept:
                return []
            if has_href and not has_rel:
                kept.append(("rel", "nofollow"))
        if tag == "img" and not kept:
            return []
        return kept


def SanitizeBytes(b: bytes) -> bytes:
    """Mirror of Go ``SanitizeBytes`` returning sanitized HTML bytes."""
    text = b.decode("utf-8", errors="replace") if isinstance(b, (bytes, bytearray)) else b
    s = _Sanitizer()
    try:
        s.feed(text)
        s.close()
    except Exception:
        return b""
    return "".join(s.out).encode("utf-8")
