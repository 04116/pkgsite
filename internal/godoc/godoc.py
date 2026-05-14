"""Python port of internal/godoc/godoc.go.

Auto-scaffolded from the Go source: function and type names mirror
the Go declarations 1:1, but the bodies are placeholders that raise
NotImplementedError. Fill these in incrementally as the port matures.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple

# Go package: godoc

ErrTooLarge: Any = None  # var

ModuleInfo = Any  # type alias

@dataclass
class Package:
    """Mirrors the Go struct of the same name."""
    pass

@dataclass
class File:
    """Mirrors the Go struct of the same name."""
    pass

def NewPackage(*args: Any, **kwargs: Any) -> Any:
    """Mirrors godoc.NewPackage; not yet implemented in the Python port."""
    raise NotImplementedError("godoc.NewPackage is not implemented in the Python port")

def AddFile(*args: Any, **kwargs: Any) -> Any:
    """Mirrors godoc.AddFile; not yet implemented in the Python port."""
    raise NotImplementedError("godoc.AddFile is not implemented in the Python port")
