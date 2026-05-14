"""Python port of internal/frontend/debug.go.

The Go source is gated behind ``//go:build ignore`` so this file is a
development helper only; it provides ``dumpHTML`` for inspecting parsed
HTML trees.
"""
from __future__ import annotations

from typing import Any


def dumpHTML(node: Any, level: int = 0) -> str:
    """Pretty-print an HTML node tree.

    ``node`` may be any object with ``tag``/``attrs``/``text``/``children``
    attributes (for example, an ``ElementTree`` element). Mirrors the
    Go helper closely enough for debugging purposes.
    """
    tab = "\t" * level
    parts = []
    tag = getattr(node, "tag", None) or getattr(node, "name", "")
    parts.append(f"{tab}Type: ElementNode")
    parts.append(f"{tab}DataAtom: {tag}")
    parts.append(f"{tab}Data: {tag}")
    parts.append(f"{tab}Namespace: ")
    attrs = getattr(node, "attrib", None) or getattr(node, "attrs", {}) or {}
    attr_strs = "".join(
        f"{{Namespace: , Key: {k}, Val: {v}}}" for k, v in attrs.items()
    )
    parts.append(f"{tab}Attr: [{attr_strs}]")
    children = getattr(node, "children", None)
    if children is None and hasattr(node, "__iter__"):
        children = list(node)
    for c in children or []:
        parts.append(dumpHTML(c, level + 1))
    return "\n".join(parts)


__all__ = ["dumpHTML"]
