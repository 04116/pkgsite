"""Python port of internal/testing/htmlcheck/htmlcheck.go.

Functions that check for properties of a parsed HTML document. Built
on top of :mod:`html.parser` + a simple CSS selector implementation
(see :mod:`internal.testing.htmlcheck.query`).
"""
from __future__ import annotations

import re
import sys
from typing import Any, Callable, List, Optional

from internal.testing.htmlcheck.query import HTMLNode, parse_html, query, mustParseSelector


Checker = Callable[[HTMLNode], Optional[BaseException]]


def Run(reader: Any, checker: Checker) -> Optional[BaseException]:
    """Parse HTML from ``reader`` and apply ``checker`` to the document root."""
    if isinstance(reader, (bytes, bytearray)):
        data = reader.decode("utf-8", errors="replace")
    elif hasattr(reader, "read"):
        data = reader.read()
        if isinstance(data, (bytes, bytearray)):
            data = data.decode("utf-8", errors="replace")
    else:
        data = str(reader)
    try:
        root = parse_html(data)
    except BaseException as e:
        return e
    return checker(root)


def In(selector: str, *checkers: Optional[Checker]) -> Checker:
    sel = mustParseSelector(selector)

    def _check(n: HTMLNode) -> Optional[BaseException]:
        m = query(n, sel)
        if m is None:
            return AssertionError(f"no element matches selector {selector!r}")
        err = _apply(m, checkers)
        if err is None:
            return None
        if selector == "":
            return err
        return AssertionError(f"{selector}: {err}")

    return _check


def NotIn(selector: str) -> Checker:
    sel = mustParseSelector(selector)

    def _check(n: HTMLNode) -> Optional[BaseException]:
        if query(n, sel) is not None:
            return AssertionError(f"{selector!r} matched one or more elements")
        return None

    return _check


def _apply(n: HTMLNode, checkers: tuple) -> Optional[BaseException]:
    for c in checkers:
        if c is None:
            continue
        err = c(n)
        if err is not None:
            return err
    return None


def HasText(wantRegexp: str) -> Checker:
    pattern = re.compile(wantRegexp)

    def _check(n: HTMLNode) -> Optional[BaseException]:
        text = _node_text(n)
        if not pattern.search(text):
            short = text if len(text) <= 100 else text[:97] + "..."
            return AssertionError(f"\n`{wantRegexp}` does not match\n{short!r}")
        return None

    return _check


def HasExactText(want: str) -> Checker:
    return HasText("^" + re.escape(want) + "$")


def HasExactTextCollapsed(want: str) -> Checker:
    escaped = re.escape(want).strip()
    parts = escaped.split()
    if not parts:
        return HasText(r"^\s*$")
    return HasText(r"^\s*" + r"\s*".join(parts) + r"\s*$")


def HasAttr(name: str, wantValRegexp: str) -> Checker:
    pattern = re.compile(wantValRegexp)

    def _check(n: HTMLNode) -> Optional[BaseException]:
        attrs = dict(n.attrs)
        if name not in attrs:
            return AssertionError(f"[{name!r}]: no such attribute")
        v = attrs[name] or ""
        if not pattern.search(v):
            return AssertionError(f"[{name!r}]:\n`{wantValRegexp}` does not match\n{v!r}")
        return None

    return _check


def HasHref(val: str) -> Checker:
    return HasAttr("href", "^" + re.escape(val) + "$")


def Dump() -> Checker:
    def _check(n: HTMLNode) -> Optional[BaseException]:
        _dump(n, 0)
        return None

    return _check


def _dump(n: HTMLNode, depth: int) -> None:
    indent = "  " * depth
    print(f"{indent}type {n.type}, data {n.tag!r}, attr {n.attrs}", file=sys.stdout)
    for c in n.children:
        _dump(c, depth + 1)


def _node_text(n: HTMLNode) -> str:
    parts: List[str] = []
    _collect_text(n, parts)
    return "".join(parts)


def _collect_text(n: HTMLNode, parts: List[str]) -> None:
    if n is None:
        return
    if n.type == "text":
        parts.append(n.data or "")
        return
    for c in n.children:
        _collect_text(c, parts)


__all__ = [
    "Checker",
    "Run",
    "In",
    "NotIn",
    "HasText",
    "HasExactText",
    "HasExactTextCollapsed",
    "HasAttr",
    "HasHref",
    "Dump",
]
