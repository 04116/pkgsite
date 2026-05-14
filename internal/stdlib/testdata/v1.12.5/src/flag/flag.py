"""Python port of internal/stdlib/testdata/v1.12.5/src/flag/flag.go.

Auto-scaffolded from the Go source: function and type names mirror
the Go declarations 1:1, but the bodies are placeholders that raise
NotImplementedError. Fill these in incrementally as the port matures.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple

# Go package: flag

ErrHelp: Any = None  # var
Usage: Any = None  # var
CommandLine: Any = None  # var

ErrorHandling = Any  # type alias

@dataclass
class FlagSet:
    """Mirrors the Go struct of the same name."""
    pass

@dataclass
class Flag:
    """Mirrors the Go struct of the same name."""
    pass

class Value(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

class Getter(Protocol):
    """Mirrors the Go interface of the same name."""
    pass

def Set(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Set; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Set is not implemented in the Python port")

def Get(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Get; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Get is not implemented in the Python port")

def String(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.String; not yet implemented in the Python port."""
    raise NotImplementedError("flag.String is not implemented in the Python port")

def IsBoolFlag(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.IsBoolFlag; not yet implemented in the Python port."""
    raise NotImplementedError("flag.IsBoolFlag is not implemented in the Python port")

def Output(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Output; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Output is not implemented in the Python port")

def Name(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Name; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Name is not implemented in the Python port")

def ErrorHandling(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.ErrorHandling; not yet implemented in the Python port."""
    raise NotImplementedError("flag.ErrorHandling is not implemented in the Python port")

def SetOutput(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.SetOutput; not yet implemented in the Python port."""
    raise NotImplementedError("flag.SetOutput is not implemented in the Python port")

def VisitAll(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.VisitAll; not yet implemented in the Python port."""
    raise NotImplementedError("flag.VisitAll is not implemented in the Python port")

def Visit(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Visit; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Visit is not implemented in the Python port")

def Lookup(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Lookup; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Lookup is not implemented in the Python port")

def UnquoteUsage(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.UnquoteUsage; not yet implemented in the Python port."""
    raise NotImplementedError("flag.UnquoteUsage is not implemented in the Python port")

def PrintDefaults(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.PrintDefaults; not yet implemented in the Python port."""
    raise NotImplementedError("flag.PrintDefaults is not implemented in the Python port")

def NFlag(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.NFlag; not yet implemented in the Python port."""
    raise NotImplementedError("flag.NFlag is not implemented in the Python port")

def Arg(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Arg; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Arg is not implemented in the Python port")

def NArg(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.NArg; not yet implemented in the Python port."""
    raise NotImplementedError("flag.NArg is not implemented in the Python port")

def Args(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Args; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Args is not implemented in the Python port")

def BoolVar(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.BoolVar; not yet implemented in the Python port."""
    raise NotImplementedError("flag.BoolVar is not implemented in the Python port")

def Bool(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Bool; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Bool is not implemented in the Python port")

def IntVar(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.IntVar; not yet implemented in the Python port."""
    raise NotImplementedError("flag.IntVar is not implemented in the Python port")

def Int(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Int; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Int is not implemented in the Python port")

def Int64Var(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Int64Var; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Int64Var is not implemented in the Python port")

def Int64(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Int64; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Int64 is not implemented in the Python port")

def UintVar(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.UintVar; not yet implemented in the Python port."""
    raise NotImplementedError("flag.UintVar is not implemented in the Python port")

def Uint(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Uint; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Uint is not implemented in the Python port")

def Uint64Var(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Uint64Var; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Uint64Var is not implemented in the Python port")

def Uint64(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Uint64; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Uint64 is not implemented in the Python port")

def StringVar(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.StringVar; not yet implemented in the Python port."""
    raise NotImplementedError("flag.StringVar is not implemented in the Python port")

def Float64Var(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Float64Var; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Float64Var is not implemented in the Python port")

def Float64(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Float64; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Float64 is not implemented in the Python port")

def DurationVar(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.DurationVar; not yet implemented in the Python port."""
    raise NotImplementedError("flag.DurationVar is not implemented in the Python port")

def Duration(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Duration; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Duration is not implemented in the Python port")

def Var(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Var; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Var is not implemented in the Python port")

def Parse(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Parse; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Parse is not implemented in the Python port")

def Parsed(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Parsed; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Parsed is not implemented in the Python port")

def NewFlagSet(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.NewFlagSet; not yet implemented in the Python port."""
    raise NotImplementedError("flag.NewFlagSet is not implemented in the Python port")

def Init(*args: Any, **kwargs: Any) -> Any:
    """Mirrors flag.Init; not yet implemented in the Python port."""
    raise NotImplementedError("flag.Init is not implemented in the Python port")
