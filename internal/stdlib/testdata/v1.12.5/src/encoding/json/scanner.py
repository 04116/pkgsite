"""Python port of internal/stdlib/testdata/v1.12.5/src/encoding/json/scanner.go.

Auto-scaffolded from the Go source: function and type names mirror
the Go declarations 1:1, but the bodies are placeholders that raise
NotImplementedError. Fill these in incrementally as the port matures.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple

# Go package: json

@dataclass
class SyntaxError:
    """Mirrors the Go struct of the same name."""
    pass

def Valid(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.Valid; not yet implemented in the Python port."""
    raise NotImplementedError("json.Valid is not implemented in the Python port")

def Error(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.Error; not yet implemented in the Python port."""
    raise NotImplementedError("json.Error is not implemented in the Python port")
