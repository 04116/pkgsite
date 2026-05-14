"""Python port of internal/stdlib/testdata/v1.12.5/src/encoding/json/decode.go.

Auto-scaffolded from the Go source: function and type names mirror
the Go declarations 1:1, but the bodies are placeholders that raise
NotImplementedError. Fill these in incrementally as the port matures.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple

# Go package: json

Number = Any  # type alias

@dataclass
class UnmarshalTypeError:
    """Mirrors the Go struct of the same name."""
    pass

@dataclass
class UnmarshalFieldError:
    """Mirrors the Go struct of the same name."""
    pass

@dataclass
class InvalidUnmarshalError:
    """Mirrors the Go struct of the same name."""
    pass

class Unmarshaler(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

def Unmarshal(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.Unmarshal; not yet implemented in the Python port."""
    raise NotImplementedError("json.Unmarshal is not implemented in the Python port")

def Error(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.Error; not yet implemented in the Python port."""
    raise NotImplementedError("json.Error is not implemented in the Python port")

def String(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.String; not yet implemented in the Python port."""
    raise NotImplementedError("json.String is not implemented in the Python port")

def Float64(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.Float64; not yet implemented in the Python port."""
    raise NotImplementedError("json.Float64 is not implemented in the Python port")

def Int64(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.Int64; not yet implemented in the Python port."""
    raise NotImplementedError("json.Int64 is not implemented in the Python port")
