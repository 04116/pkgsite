"""Python port of internal/frontend/readme.go."""
from __future__ import annotations

import dataclasses
from typing import List, Optional

from internal.frontend.breadcrumb import link
from internal.sanitizer import SanitizeBytes


@dataclasses.dataclass
class Heading:
    Level: int = 0
    Text: str = ""
    ID: str = ""
    Children: List["Heading"] = dataclasses.field(default_factory=list)
    parent: Optional["Heading"] = None


@dataclasses.dataclass
class Readme:
    HTML: str = ""
    Outline: List[Heading] = dataclasses.field(default_factory=list)
    Links: List[link] = dataclasses.field(default_factory=list)


def sanitizeHTML(b: bytes) -> str:
    """Sanitize HTML content; returns a UTF-8 decoded string."""
    if hasattr(b, "getvalue"):
        b = b.getvalue()
    if isinstance(b, str):
        b = b.encode("utf-8")
    return SanitizeBytes(b).decode("utf-8", errors="replace")


__all__ = ["Heading", "Readme", "sanitizeHTML"]
