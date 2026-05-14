"""Python port of internal/testing/htmlcheck/query.go.

CSS-like selector engine on top of a lightweight HTML tree built from
:mod:`html.parser`. Supports element, ``#id``, ``.class``,
``[attr="value"]`` atoms, descendant combinator (space) and
``:nth-of-type(N)`` / ``:nth-child(N)`` pseudo classes.
"""
from __future__ import annotations

import dataclasses
import html.parser
from typing import Any, Dict, List, Optional, Tuple


# ----------------------------------------------------------------------
# Tiny HTML tree
# ----------------------------------------------------------------------


@dataclasses.dataclass
class HTMLNode:
    type: str  # "document", "element", "text", "comment"
    tag: str = ""
    attrs: List[Tuple[str, str]] = dataclasses.field(default_factory=list)
    children: List["HTMLNode"] = dataclasses.field(default_factory=list)
    parent: Optional["HTMLNode"] = None
    data: str = ""

    def attr(self, name: str) -> Optional[str]:
        for k, v in self.attrs:
            if k == name:
                return v
        return None


# Tags that don't carry content (mirrors a subset of HTML5 void elements).
_VOID_ELEMENTS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}


class _Builder(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = HTMLNode(type="document")
        self.stack: List[HTMLNode] = [self.root]

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        node = HTMLNode(
            type="element",
            tag=tag,
            attrs=[(k, v or "") for k, v in attrs],
            parent=self.stack[-1],
        )
        self.stack[-1].children.append(node)
        if tag not in _VOID_ELEMENTS:
            self.stack.append(node)

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                self.stack = self.stack[:i]
                return

    def handle_startendtag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        # Treat self-closing as start+end.
        self.handle_starttag(tag, attrs)
        if tag not in _VOID_ELEMENTS:
            self.handle_endtag(tag)

    def handle_data(self, data: str) -> None:
        node = HTMLNode(type="text", parent=self.stack[-1], data=data)
        self.stack[-1].children.append(node)


def parse_html(text: str) -> HTMLNode:
    p = _Builder()
    p.feed(text)
    p.close()
    return p.root


# ----------------------------------------------------------------------
# Selector parsing
# ----------------------------------------------------------------------


class SelectorAtom:
    def match(self, n: HTMLNode) -> bool:  # pragma: no cover - abstract
        return False


@dataclasses.dataclass
class _ElementAtom(SelectorAtom):
    name: str

    def match(self, n: HTMLNode) -> bool:
        return n.type == "element" and n.tag == self.name


@dataclasses.dataclass
class _IdAtom(SelectorAtom):
    id: str

    def match(self, n: HTMLNode) -> bool:
        return n.type == "element" and n.attr("id") == self.id


@dataclasses.dataclass
class _ClassAtom(SelectorAtom):
    cls: str

    def match(self, n: HTMLNode) -> bool:
        if n.type != "element":
            return False
        classes = (n.attr("class") or "").split()
        return self.cls in classes


@dataclasses.dataclass
class _AttrAtom(SelectorAtom):
    name: str
    value: str

    def match(self, n: HTMLNode) -> bool:
        return n.type == "element" and n.attr(self.name) == self.value


@dataclasses.dataclass
class _NthOfType(SelectorAtom):
    n: int

    def match(self, n: HTMLNode) -> bool:
        if n.type != "element" or n.parent is None:
            return False
        i = 0
        for child in n.parent.children:
            if child.type == "element" and child.tag == n.tag:
                i += 1
                if i == self.n:
                    return child is n
        return False


@dataclasses.dataclass
class _NthChild(SelectorAtom):
    n: int

    def match(self, n: HTMLNode) -> bool:
        if n.type != "element" or n.parent is None:
            return False
        i = 0
        for child in n.parent.children:
            if child.type != "element":
                continue
            i += 1
            if i == self.n:
                return child is n
        return False


@dataclasses.dataclass
class Selector:
    atoms: List[SelectorAtom] = dataclasses.field(default_factory=list)
    next: Optional["Selector"] = None

    def __bool__(self) -> bool:
        return bool(self.atoms) or self.next is not None


def _is_letter(c: str) -> bool:
    return c.isalpha()


def _consume_identifier(s: str) -> Tuple[str, str]:
    i = 0
    while i < len(s):
        c = s[i]
        if i == 0:
            if not (_is_letter(c) or c in "-_"):
                break
        else:
            if not (_is_letter(c) or c.isdigit() or c in "-_"):
                break
        i += 1
    return s[:i], s[i:]


def _consume_number(s: str) -> Tuple[str, str]:
    i = 0
    while i < len(s) and s[i].isdigit():
        i += 1
    return s[:i], s[i:]


def parse(s: str) -> Selector:
    if not s.isascii():
        raise ValueError("non ascii byte found in selector string")
    sel = Selector()
    while s:
        c = s[0]
        if _is_letter(c):
            ident, s = _consume_identifier(s)
            sel.atoms.append(_ElementAtom(ident))
        elif c == ".":
            ident, s = _consume_identifier(s[1:])
            if not ident:
                raise ValueError("no class name after '.'")
            sel.atoms.append(_ClassAtom(ident))
        elif c == "#":
            ident, s = _consume_identifier(s[1:])
            if not ident:
                raise ValueError("no id name after '#'")
            sel.atoms.append(_IdAtom(ident))
        elif c == "[":
            atom, s = _parse_attribute_selector(s)
            sel.atoms.append(atom)
        elif c == " ":
            s = s.lstrip(" ")
            sel.next = parse(s)
            return sel
        elif c == ":":
            atom, s = _parse_pseudo_class(s)
            sel.atoms.append(atom)
        else:
            raise ValueError(f"unexpected character {c!r} in input")
    return sel


def _parse_pseudo_class(s: str) -> Tuple[SelectorAtom, str]:
    assert s[0] == ":"
    ident, s = _consume_identifier(s[1:])
    if not ident:
        raise ValueError("expected identifier after : in pseudo class")
    if ident not in ("nth-of-type", "nth-child"):
        raise ValueError("only :nth-of-type() and :nth-child() pseudoclasses are supported")
    if not s or s[0] != "(":
        raise ValueError("expected '(' after :nth-of-type or nth-child")
    numstr, s = _consume_number(s[1:])
    if not numstr:
        raise ValueError("only number arguments are supported for :nth-of-type() or :nth-child()")
    if not s or s[0] != ")":
        raise ValueError("expected ')' after number argument")
    s = s[1:]
    n = int(numstr)
    if ident == "nth-of-type":
        return _NthOfType(n), s
    return _NthChild(n), s


def _parse_attribute_selector(s: str) -> Tuple[_AttrAtom, str]:
    assert s[0] == "["
    ident, s = _consume_identifier(s[1:])
    if not ident:
        raise ValueError("expected attribute name after '[' in attribute selector")
    if not s or s[0] != "=":
        raise ValueError("expected '=' after attribute name in attribute selector")
    s = s[1:]
    if not s or s[0] != '"':
        raise ValueError('expected \'"\' after = in attribute selector')
    s = s[1:]
    end = s.find('"')
    if end < 0:
        raise ValueError('expected closing \'"\' in attribute selector')
    value = s[:end]
    s = s[end + 1:]
    if not s or s[0] != "]":
        raise ValueError("expected ']' at end of attribute selector")
    return _AttrAtom(ident, value), s[1:]


def mustParseSelector(s: str) -> Selector:
    return parse(s) if s else Selector()


# ----------------------------------------------------------------------
# Querying
# ----------------------------------------------------------------------


def query(n: HTMLNode, sel: Selector) -> Optional[HTMLNode]:
    if not sel.atoms and sel.next is None:
        return n
    return _query(n, sel)


def _query(n: HTMLNode, sel: Selector) -> Optional[HTMLNode]:
    all_match = all(a.match(n) for a in sel.atoms) if sel.atoms else True
    if all_match:
        if sel.next is not None:
            r = _query_children(n, sel.next)
            if r is not None:
                return r
        else:
            return n
    return _query_children(n, sel)


def _query_children(n: HTMLNode, sel: Selector) -> Optional[HTMLNode]:
    for c in n.children:
        if c.type != "element":
            continue
        r = _query(c, sel)
        if r is not None:
            return r
    return None


__all__ = [
    "HTMLNode",
    "Selector",
    "parse",
    "parse_html",
    "mustParseSelector",
    "query",
]
