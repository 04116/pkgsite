"""Python port of internal/frontend/markdown.go.

Renders README content into sanitized HTML, extracts a heading outline,
and pulls links from the "Links" section. The Go code uses
``rsc.io/markdown``; the Python port uses the well-known ``markdown``
package (with the ``toc`` extension) and ``html.parser`` for sanitization
and link extraction.
"""
from __future__ import annotations

import html
import html.parser
import logging
import os.path
import re
from typing import Any, List, Optional, Tuple

from internal.frontend.breadcrumb import link
from internal.frontend.readme import Heading, Readme, sanitizeHTML


_log = logging.getLogger("pkgsite.frontend.markdown")


def isMarkdown(filename: str) -> bool:
    ext = os.path.splitext(filename)[1].lower()
    return ext in (".md", ".markdown")


def ProcessReadme(ctx: Any, unit: Any) -> Tuple[Readme, Optional[BaseException]]:
    """Process the README of ``unit``.

    Mirrors ``ProcessReadme`` from the Go source. ``unit`` must expose
    ``Readme`` and ``SourceInfo`` attributes (which may be ``None``).
    """
    try:
        return processReadme(ctx, getattr(unit, "Readme", None),
                              getattr(unit, "SourceInfo", None)), None
    except BaseException as e:
        return Readme(), e


def processReadme(ctx: Any, readme: Any, info: Any) -> Readme:
    if readme is None or not getattr(readme, "Contents", ""):
        return Readme()
    filepath = getattr(readme, "Filepath", "")
    contents = readme.Contents
    if not isMarkdown(filepath):
        # Render plain text in a <pre> block, like the Go server.
        return Readme(HTML="<pre class=\"readme\">" + html.escape(contents) + "</pre>")
    try:
        import markdown as _md
    except ImportError as e:  # pragma: no cover
        _log.error("markdown package is unavailable: %s", e)
        return Readme(HTML="<pre class=\"readme\">" + html.escape(contents) + "</pre>")
    md = _md.Markdown(extensions=["fenced_code", "tables", "toc"])
    raw_html = md.convert(contents)
    raw_html = _adjust_heading_levels(raw_html)
    sanitized = sanitizeHTML(raw_html.encode("utf-8"))
    outline = _extract_toc(getattr(md, "toc_tokens", []))
    links = _extract_links_section(sanitized)
    return Readme(HTML=sanitized, Outline=outline, Links=links)


def _adjust_heading_levels(html_text: str) -> str:
    """Bump headings so the first one is ``<h3>``.

    Mirrors ``transformHeadingsToHTML`` from the Go source. Headings that
    would exceed ``<h6>`` are rendered as ``<div class="hN">``.
    """
    found_first = [False]
    offset = [0]

    def repl(match: re.Match) -> str:
        level = int(match.group(1))
        attrs = match.group(2)
        if not found_first[0]:
            offset[0] = 3 - level
            found_first[0] = True
        new = level + offset[0]
        if new <= 6:
            return f"<h{new} class=\"h{level}\"{attrs}>"
        return f"<div class=\"h{new}\" role=\"heading\" aria-level=\"{level}\"{attrs}>"

    def close_repl(match: re.Match) -> str:
        level = int(match.group(1))
        new = level + offset[0]
        if new <= 6:
            return f"</h{new}>"
        return "</div>"

    out = re.sub(r"<h([1-6])(\s[^>]*)?>", repl, html_text)
    out = re.sub(r"</h([1-6])>", close_repl, out)
    return out


def _extract_toc(toc_tokens: List[dict], parent: Optional[Heading] = None) -> List[Heading]:
    """Convert the python-markdown TOC token tree into Heading objects."""
    result: List[Heading] = []
    for tok in toc_tokens:
        h = Heading(
            Level=int(tok.get("level", 0)),
            Text=str(tok.get("name", "")),
            ID="readme-" + str(tok.get("id", "")),
            parent=parent,
        )
        h.Children = _extract_toc(tok.get("children", []) or [], parent=h)
        result.append(h)
    return result


class _LinksExtractor(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_links = False
        self.current_link_href: Optional[str] = None
        self.current_link_text: List[str] = []
        self.links: List[link] = []
        self._heading_text: List[str] = []
        self._inside_heading = False
        self._heading_level = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._inside_heading = True
            self._heading_level = int(tag[1])
            self._heading_text = []
        elif tag == "a" and self.in_links and self.current_link_href is None:
            href = ""
            for k, v in attrs:
                if k == "href":
                    href = v or ""
                    break
            self.current_link_href = href
            self.current_link_text = []

    def handle_endtag(self, tag):
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6") and self._inside_heading:
            text = "".join(self._heading_text).strip()
            self.in_links = (text == "Links")
            self._inside_heading = False
            self._heading_text = []
        elif tag == "a" and self.current_link_href is not None:
            self.links.append(link(
                Href=self.current_link_href,
                Body="".join(self.current_link_text).strip(),
            ))
            self.current_link_href = None
            self.current_link_text = []

    def handle_data(self, data):
        if self._inside_heading:
            self._heading_text.append(data)
        elif self.current_link_href is not None:
            self.current_link_text.append(data)


def _extract_links_section(html_text: str) -> List[link]:
    p = _LinksExtractor()
    p.feed(html_text)
    return p.links


__all__ = [
    "isMarkdown",
    "ProcessReadme",
    "processReadme",
]
