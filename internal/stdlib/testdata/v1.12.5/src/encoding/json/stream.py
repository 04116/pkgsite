"""Python port of internal/stdlib/testdata/v1.12.5/src/encoding/json/stream.go.

Auto-scaffolded from the Go source: function and type names mirror
the Go declarations 1:1, but the bodies are placeholders that raise
NotImplementedError. Fill these in incrementally as the port matures.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple

# Go package: json

RawMessage = Any  # type alias
Delim = Any  # type alias

@dataclass
class Decoder:
    """Mirrors the Go struct of the same name."""
    pass

@dataclass
class Encoder:
    """Mirrors the Go struct of the same name."""
    pass

class Token(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

def NewDecoder(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.NewDecoder; not yet implemented in the Python port."""
    raise NotImplementedError("json.NewDecoder is not implemented in the Python port")

def UseNumber(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.UseNumber; not yet implemented in the Python port."""
    raise NotImplementedError("json.UseNumber is not implemented in the Python port")

def DisallowUnknownFields(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.DisallowUnknownFields; not yet implemented in the Python port."""
    raise NotImplementedError("json.DisallowUnknownFields is not implemented in the Python port")

def Decode(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.Decode; not yet implemented in the Python port."""
    raise NotImplementedError("json.Decode is not implemented in the Python port")

def Buffered(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.Buffered; not yet implemented in the Python port."""
    raise NotImplementedError("json.Buffered is not implemented in the Python port")

def NewEncoder(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.NewEncoder; not yet implemented in the Python port."""
    raise NotImplementedError("json.NewEncoder is not implemented in the Python port")

def Encode(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.Encode; not yet implemented in the Python port."""
    raise NotImplementedError("json.Encode is not implemented in the Python port")

def SetIndent(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.SetIndent; not yet implemented in the Python port."""
    raise NotImplementedError("json.SetIndent is not implemented in the Python port")

def SetEscapeHTML(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.SetEscapeHTML; not yet implemented in the Python port."""
    raise NotImplementedError("json.SetEscapeHTML is not implemented in the Python port")

def MarshalJSON(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.MarshalJSON; not yet implemented in the Python port."""
    raise NotImplementedError("json.MarshalJSON is not implemented in the Python port")

def UnmarshalJSON(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.UnmarshalJSON; not yet implemented in the Python port."""
    raise NotImplementedError("json.UnmarshalJSON is not implemented in the Python port")

def String(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.String; not yet implemented in the Python port."""
    raise NotImplementedError("json.String is not implemented in the Python port")

def Token(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.Token; not yet implemented in the Python port."""
    raise NotImplementedError("json.Token is not implemented in the Python port")

def More(*args: Any, **kwargs: Any) -> Any:
    """Mirrors json.More; not yet implemented in the Python port."""
    raise NotImplementedError("json.More is not implemented in the Python port")
