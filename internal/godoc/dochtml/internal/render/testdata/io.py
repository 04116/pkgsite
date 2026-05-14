"""Python port of internal/godoc/dochtml/internal/render/testdata/io.go.

Auto-scaffolded from the Go source: function and type names mirror
the Go declarations 1:1, but the bodies are placeholders that raise
NotImplementedError. Fill these in incrementally as the port matures.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple

# Go package: io

ErrShortWrite: Any = None  # var
ErrShortBuffer: Any = None  # var
EOF: Any = None  # var
ErrUnexpectedEOF: Any = None  # var
ErrNoProgress: Any = None  # var
ErrClosedPipe: Any = None  # var

@dataclass
class LimitedReader:
    """Mirrors the Go struct of the same name."""
    pass

@dataclass
class SectionReader:
    """Mirrors the Go struct of the same name."""
    pass

@dataclass
class PipeReader:
    """Mirrors the Go struct of the same name."""
    pass

@dataclass
class PipeWriter:
    """Mirrors the Go struct of the same name."""
    pass

class Reader(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class Writer(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class Closer(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class Seeker(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class ReadWriter(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class ReadCloser(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class WriteCloser(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class ReadWriteCloser(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class ReadSeeker(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class WriteSeeker(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class ReadWriteSeeker(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class ReaderFrom(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class WriterTo(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class ReaderAt(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class WriterAt(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class ByteReader(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class ByteScanner(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class ByteWriter(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class RuneReader(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class RuneScanner(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

def WriteString(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.WriteString; not yet implemented in the Python port."""
    raise NotImplementedError("io.WriteString is not implemented in the Python port")

def ReadAtLeast(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.ReadAtLeast; not yet implemented in the Python port."""
    raise NotImplementedError("io.ReadAtLeast is not implemented in the Python port")

def ReadFull(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.ReadFull; not yet implemented in the Python port."""
    raise NotImplementedError("io.ReadFull is not implemented in the Python port")

def CopyN(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.CopyN; not yet implemented in the Python port."""
    raise NotImplementedError("io.CopyN is not implemented in the Python port")

def Copy(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.Copy; not yet implemented in the Python port."""
    raise NotImplementedError("io.Copy is not implemented in the Python port")

def CopyBuffer(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.CopyBuffer; not yet implemented in the Python port."""
    raise NotImplementedError("io.CopyBuffer is not implemented in the Python port")

def LimitReader(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.LimitReader; not yet implemented in the Python port."""
    raise NotImplementedError("io.LimitReader is not implemented in the Python port")

def Read(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.Read; not yet implemented in the Python port."""
    raise NotImplementedError("io.Read is not implemented in the Python port")

def NewSectionReader(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.NewSectionReader; not yet implemented in the Python port."""
    raise NotImplementedError("io.NewSectionReader is not implemented in the Python port")

def Seek(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.Seek; not yet implemented in the Python port."""
    raise NotImplementedError("io.Seek is not implemented in the Python port")

def ReadAt(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.ReadAt; not yet implemented in the Python port."""
    raise NotImplementedError("io.ReadAt is not implemented in the Python port")

def Size(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.Size; not yet implemented in the Python port."""
    raise NotImplementedError("io.Size is not implemented in the Python port")

def TeeReader(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.TeeReader; not yet implemented in the Python port."""
    raise NotImplementedError("io.TeeReader is not implemented in the Python port")

def MultiReader(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.MultiReader; not yet implemented in the Python port."""
    raise NotImplementedError("io.MultiReader is not implemented in the Python port")

def MultiWriter(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.MultiWriter; not yet implemented in the Python port."""
    raise NotImplementedError("io.MultiWriter is not implemented in the Python port")

def Close(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.Close; not yet implemented in the Python port."""
    raise NotImplementedError("io.Close is not implemented in the Python port")

def CloseWithError(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.CloseWithError; not yet implemented in the Python port."""
    raise NotImplementedError("io.CloseWithError is not implemented in the Python port")

def Write(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.Write; not yet implemented in the Python port."""
    raise NotImplementedError("io.Write is not implemented in the Python port")

def Pipe(*args: Any, **kwargs: Any) -> Any:
    """Mirrors io.Pipe; not yet implemented in the Python port."""
    raise NotImplementedError("io.Pipe is not implemented in the Python port")
