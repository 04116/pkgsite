"""Python port of internal/stdlib/testdata/v1.12.5/src/encoding/json/encode.go.

Auto-scaffolded from the Go source: function and type names mirror
the Go declarations 1:1, but the bodies are placeholders that raise
NotImplementedError. Fill these in incrementally as the port matures.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple

# Go package: json

@dataclass
class UnsupportedTypeError:
    """Mirrors the Go struct of the same name."""
    pass

@dataclass
class UnsupportedValueError:
    """Mirrors the Go struct of the same name."""
    pass

@dataclass
class InvalidUTF8Error:
    """Mirrors the Go struct of the same name."""
    pass

@dataclass
class MarshalerError:
    """Mirrors the Go struct of the same name."""
    pass

class Marshaler(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

def Marshal(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.Marshal; not yet implemented in the Python port."""
    raise NotImplementedError("json.Marshal is not implemented in the Python port")

def MarshalIndent(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.MarshalIndent; not yet implemented in the Python port."""
    raise NotImplementedError("json.MarshalIndent is not implemented in the Python port")

def HTMLEscape(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.HTMLEscape; not yet implemented in the Python port."""
    raise NotImplementedError("json.HTMLEscape is not implemented in the Python port")

def Error(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.Error; not yet implemented in the Python port."""
    raise NotImplementedError("json.Error is not implemented in the Python port")

def Len(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.Len; not yet implemented in the Python port."""
    raise NotImplementedError("json.Len is not implemented in the Python port")

def Swap(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.Swap; not yet implemented in the Python port."""
    raise NotImplementedError("json.Swap is not implemented in the Python port")

def Less(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.Less; not yet implemented in the Python port."""
    raise NotImplementedError("json.Less is not implemented in the Python port")
