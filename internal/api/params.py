"""Python port of internal/api/params.go.

Defines query-parameter dataclasses for the v1beta API and ``ParseParams``
which populates them from a ``MultiDict``-like mapping (Go's ``url.Values``).
Each ``Params`` dataclass carries ``__form_tags__`` mapping field name ->
form key, mirroring the Go ``form:"..."`` struct tag.
"""
from __future__ import annotations

import dataclasses
from typing import Any, ClassVar, Dict, Iterable, List, Mapping, Optional, Tuple, Type

from internal.api.types import BadRequest, InternalServerError


# ---- ListParams + per-route param dataclasses ------------------------------


@dataclasses.dataclass
class ListParams:
    Limit: int = 0
    Token: str = ""
    Filter: str = ""

    __form_tags__: ClassVar[Dict[str, str]] = {
        "Limit": "limit",
        "Token": "token",
        "Filter": "filter",
    }


@dataclasses.dataclass
class PackageParams:
    Module: str = ""
    Version: str = ""
    GOOS: str = ""
    GOARCH: str = ""
    Doc: str = ""
    Examples: bool = False
    Imports: bool = False
    Licenses: bool = False

    __form_tags__: ClassVar[Dict[str, str]] = {
        "Module": "module",
        "Version": "version",
        "GOOS": "goos",
        "GOARCH": "goarch",
        "Doc": "doc",
        "Examples": "examples",
        "Imports": "imports",
        "Licenses": "licenses",
    }


@dataclasses.dataclass
class SymbolsParams:
    Module: str = ""
    Version: str = ""
    GOOS: str = ""
    GOARCH: str = ""
    ListParams: ListParams = dataclasses.field(default_factory=ListParams)

    __form_tags__: ClassVar[Dict[str, str]] = {
        "Module": "module",
        "Version": "version",
        "GOOS": "goos",
        "GOARCH": "goarch",
    }


@dataclasses.dataclass
class ImportedByParams:
    Module: str = ""
    Version: str = ""
    ListParams: ListParams = dataclasses.field(default_factory=ListParams)

    __form_tags__: ClassVar[Dict[str, str]] = {
        "Module": "module",
        "Version": "version",
    }


@dataclasses.dataclass
class ModuleParams:
    Version: str = ""
    Licenses: bool = False
    Readme: bool = False

    __form_tags__: ClassVar[Dict[str, str]] = {
        "Version": "version",
        "Licenses": "licenses",
        "Readme": "readme",
    }


@dataclasses.dataclass
class VersionsParams:
    ListParams: ListParams = dataclasses.field(default_factory=ListParams)
    __form_tags__: ClassVar[Dict[str, str]] = {}


@dataclasses.dataclass
class PackagesParams:
    Version: str = ""
    ListParams: ListParams = dataclasses.field(default_factory=ListParams)

    __form_tags__: ClassVar[Dict[str, str]] = {"Version": "version"}


@dataclasses.dataclass
class SearchParams:
    Query: str = ""
    Symbol: str = ""
    ListParams: ListParams = dataclasses.field(default_factory=ListParams)

    __form_tags__: ClassVar[Dict[str, str]] = {
        "Query": "q",
        "Symbol": "symbol",
    }


@dataclasses.dataclass
class VulnParams:
    Version: str = ""
    ListParams: ListParams = dataclasses.field(default_factory=ListParams)

    __form_tags__: ClassVar[Dict[str, str]] = {"Version": "version"}


# ---- ParseParams -----------------------------------------------------------


def _values_for(v: Mapping[str, Any], key: str) -> Optional[List[str]]:
    """Return all values for *key* from a ``url.Values``-like mapping or ``None``.

    Accepts ``MultiDict`` (Starlette's ``QueryParams``) and plain dicts whose
    values may be a single string or a list of strings.
    """
    has = False
    raw: List[str] = []
    if hasattr(v, "getlist"):
        raw = list(v.getlist(key))
        has = key in v
    elif hasattr(v, "get_all"):
        raw = list(v.get_all(key)) if key in v else []
        has = key in v
    else:
        if key in v:
            has = True
            val = v[key]
            raw = list(val) if isinstance(val, (list, tuple)) else [str(val)]
    return raw if has else None


def ParseParams(v: Mapping[str, Any], dst: Any) -> Optional[Exception]:
    """Populate *dst* (a dataclass instance) from query-parameter mapping *v*."""
    if not dataclasses.is_dataclass(dst):
        return InternalServerError("dst must be a dataclass instance")
    return _parse_value(v, dst)


def _parse_value(v: Mapping[str, Any], dst: Any) -> Optional[Exception]:
    tags = getattr(dst, "__form_tags__", {})
    for f in dataclasses.fields(dst):
        current = getattr(dst, f.name)
        if dataclasses.is_dataclass(current):
            err = _parse_value(v, current)
            if err is not None:
                return err
            continue
        tag = tags.get(f.name)
        if not tag:
            continue
        vals = _values_for(v, tag)
        if vals is None:
            continue
        err = _set_field(dst, f, tag, vals)
        if err is not None:
            return BadRequest(str(err), "correct the query parameter and retry")
    return None


def _set_field(dst: Any, f: dataclasses.Field, tag: str, vals: List[str]) -> Optional[Exception]:
    if not vals:
        return None
    annotation = f.type
    annotation_str = annotation if isinstance(annotation, str) else getattr(annotation, "__name__", str(annotation))

    if "List[" in annotation_str or annotation_str == "list":
        out: List[Any] = []
        for raw in vals:
            v, err = _coerce_scalar(annotation_str, tag, raw, list_inner=True)
            if err is not None:
                return err
            out.append(v)
        setattr(dst, f.name, out)
        return None

    coerced, err = _coerce_scalar(annotation_str, tag, vals[0], list_inner=False)
    if err is not None:
        return err
    setattr(dst, f.name, coerced)
    return None


def _coerce_scalar(annotation_str: str, tag: str, raw: str, *, list_inner: bool) -> Tuple[Any, Optional[Exception]]:
    if "bool" in annotation_str and not list_inner:
        if raw == "":
            return False, None
        try:
            return _parse_bool(raw), None
        except ValueError:
            return None, ValueError(f"invalid boolean value {raw!r} for {tag}")
    if "int" in annotation_str and not list_inner:
        if raw == "":
            return None, ValueError(f"empty value for {tag}")
        try:
            return int(raw), None
        except ValueError:
            return None, ValueError(f"invalid integer value {raw!r} for {tag}")
    return raw, None


def _parse_bool(s: str) -> bool:
    """Mimic Go ``strconv.ParseBool``."""
    if s in ("1", "t", "T", "TRUE", "true", "True"):
        return True
    if s in ("0", "f", "F", "FALSE", "false", "False"):
        return False
    raise ValueError(s)


# ---- pageParams ------------------------------------------------------------


def pageParams(lp: ListParams, default_limit: int) -> Tuple[int, int, Optional[Exception]]:
    """Resolve (limit, offset) from a ListParams and a default page size."""
    from internal.api.token import decodePageToken

    limit = lp.Limit
    if limit <= 0:
        limit = default_limit
    offset = 0
    if lp.Token:
        try:
            offset = decodePageToken(lp.Token)
        except Exception as e:
            return 0, 0, RuntimeError(f"invalid next-page token: {e}")
    return limit, offset, None
