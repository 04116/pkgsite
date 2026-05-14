"""Python port of internal/database/reflect.go.

Provides a Python equivalent of Go's struct-scanning helpers using
``dataclasses``: ``StructScanner``, ``NullPtr``, ``CollectStructs``,
``CollectStructPtrs``.

In Python, scanners take a callable per column that consumes the value;
``StructScanner`` returns a function ``scan_args(p)`` whose result is a
tuple of setters to be passed to ``Rows.Scan(*args)``.
"""
from __future__ import annotations

import dataclasses
from typing import Any, Callable, List, Optional, Tuple, Type

from internal.database import database as _db


def StructScanner(struct_type: Type[Any]) -> Callable[[Any], Tuple[Callable[[Any], Optional[BaseException]], ...]]:
    """Return ``scan_args(p)`` building per-field setter callbacks.

    Only ``dataclass`` types whose fields are public (no leading underscore)
    are supported, matching Go's "exported fields" rule.
    """
    if not dataclasses.is_dataclass(struct_type):
        raise TypeError(f"{struct_type} is not a dataclass")

    fields = [f for f in dataclasses.fields(struct_type)
              if f.name and not f.name.startswith("_")]

    def scan_args(p: Any) -> Tuple[Callable[[Any], Optional[BaseException]], ...]:
        def make_setter(name: str) -> Callable[[Any], Optional[BaseException]]:
            def setter(value: Any) -> Optional[BaseException]:
                setattr(p, name, value)
                return None
            return setter

        return tuple(make_setter(f.name) for f in fields)

    return scan_args


class _NullPtr:
    """Wraps a 1-element list so a None DB value becomes None on the holder."""

    def __init__(self, holder: List[Any]) -> None:
        self._holder = holder

    def __call__(self, value: Any) -> Optional[BaseException]:
        self._holder[0] = value  # may be None
        return None


def NullPtr(holder: List[Any]) -> _NullPtr:
    """Return a setter for nullable columns; *holder* is a single-element list."""
    if not isinstance(holder, list) or len(holder) != 1:
        raise ValueError("NullPtr arg must be a single-element list")
    return _NullPtr(holder)


def CollectStructs(ctx: Any, db: "_db.DB", struct_type: Type[Any], query: str,
                    *args: Any) -> Tuple[List[Any], Optional[BaseException]]:
    scan_args = StructScanner(struct_type)
    out: List[Any] = []

    def f(rows: "_db.Rows") -> Optional[BaseException]:
        s = struct_type()
        err = rows.Scan(*scan_args(s))
        if err is not None:
            return err
        out.append(s)
        return None

    err = db.RunQuery(ctx, query, f, *args)
    if err is not None:
        return [], err
    return out, None


def CollectStructPtrs(ctx: Any, db: "_db.DB", struct_type: Type[Any], query: str,
                       *args: Any) -> Tuple[List[Any], Optional[BaseException]]:
    """Identical to ``CollectStructs`` in Python (no value/pointer distinction)."""
    return CollectStructs(ctx, db, struct_type, query, *args)
