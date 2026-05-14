"""Python port of internal/godoc/dochtml/testdata/everydecl.go.

Auto-scaffolded from the Go source: function and type names mirror
the Go declarations 1:1, but the bodies are placeholders that raise
NotImplementedError. Fill these in incrementally as the port matures.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple

# Go package: everydecl

C: Any = None  # const
CT: Any = None  # const
V: Any = None  # var
VT: Any = None  # var

T = Any  # type alias

@dataclass
class S1:
    """Mirrors the Go struct of the same name."""
    pass

@dataclass
class S2:
    """Mirrors the Go struct of the same name."""
    pass

class I1(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class I2(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

def F(*args: Any, **kwargs: Any) -> Any:
    """Mirrors everydecl.F; not yet implemented in the Python port."""
    raise NotImplementedError("everydecl.F is not implemented in the Python port")

def TF(*args: Any, **kwargs: Any) -> Any:
    """Mirrors everydecl.TF; not yet implemented in the Python port."""
    raise NotImplementedError("everydecl.TF is not implemented in the Python port")
