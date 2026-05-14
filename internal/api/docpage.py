"""Python port of internal/api/docpage.go.

Mirrors the Go ``QueryParam`` / ``Example`` / ``RouteInfo`` structs and
exposes ``RouteInfos`` plus the underlying ``parseParamsFile``,
``readRouteInfo`` and ``executeExamples`` helpers.

The original Go code parses two embedded ``.go`` files: ``api.go`` for
``// api:...`` comments and ``params.go`` to build the query-parameter
map. The Python port does the same with regular expressions because the
data we need is contained in line-level comments and simple struct field
tags — no real AST is required.
"""
from __future__ import annotations

import dataclasses
import json
import logging
import os
import re
import threading
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

import httpx


_log = logging.getLogger("pkgsite.api.docpage")


@dataclasses.dataclass
class QueryParam:
    Name: str = ""
    Type: str = ""
    Doc: str = ""


@dataclasses.dataclass
class Example:
    Request: str = ""
    Response: str = ""


@dataclasses.dataclass
class RouteInfo:
    Route: str = ""
    Desc: str = ""
    Params: str = ""
    Response: str = ""
    ResponsePaginatedType: str = ""
    LinkPaginatedType: bool = False
    QueryParams: List[QueryParam] = dataclasses.field(default_factory=list)
    Examples: List[Example] = dataclasses.field(default_factory=list)


# ----------------------------------------------------------------------
# params.go parsing
# ----------------------------------------------------------------------


_STRUCT_RE = re.compile(
    r"type\s+(\w+Params)\s+struct\s*\{(.+?)\n\}",
    re.DOTALL,
)
_FORM_TAG_RE = re.compile(r"`[^`]*form:\"([^,\"]+)[^\"]*\"[^`]*`")


def _extract_form_name(tag: str) -> str:
    m = _FORM_TAG_RE.search(tag)
    if not m:
        return ""
    return m.group(1)


def parseParamsFile(data: bytes) -> Tuple[Dict[str, List[QueryParam]], Optional[BaseException]]:
    """Parse ``params.go``-style source data into a struct-name → query-params map."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        return {}, e

    structs: Dict[str, str] = {
        m.group(1): m.group(2) for m in _STRUCT_RE.finditer(text)
    }

    params_map: Dict[str, List[QueryParam]] = {}

    def process(name: str, body: str) -> None:
        params: List[QueryParam] = []
        pending_doc: List[str] = []
        for raw in body.splitlines():
            line = raw.strip()
            if not line:
                pending_doc = []
                continue
            if line.startswith("//"):
                pending_doc.append(line.lstrip("/").strip())
                continue
            # Embedded field e.g. `ListParams`.
            embedded = re.match(r"^(\w+)\s*(`[^`]*`)?\s*$", line)
            tag_present = embedded and embedded.group(2)
            if embedded and not tag_present:
                typeName = embedded.group(1)
                if typeName not in params_map:
                    est = structs.get(typeName)
                    if est is None:
                        raise ValueError(f"unknown embedded type {typeName!r}")
                    process(typeName, est)
                params.extend(params_map[typeName])
                pending_doc = []
                continue

            m = re.match(r"^(\w+)\s+([^`]+?)\s*(`[^`]*`)?\s*$", line)
            if not m:
                pending_doc = []
                continue
            _ident, field_type, raw_tag = m.group(1), m.group(2).strip(), m.group(3) or ""
            form_name = _extract_form_name(raw_tag)
            if not form_name:
                pending_doc = []
                continue
            params.append(QueryParam(
                Name=form_name,
                Type=field_type,
                Doc=" ".join(pending_doc),
            ))
            pending_doc = []
        params_map[name] = params

    try:
        for name, body in structs.items():
            if name not in params_map:
                process(name, body)
    except ValueError as e:
        return {}, e
    return params_map, None


# ----------------------------------------------------------------------
# api.go parsing
# ----------------------------------------------------------------------


_API_RE = re.compile(r"//\s*api:(\S+)\s+(.*)")


def readRouteInfo(data: bytes, params_map: Dict[str, List[QueryParam]]
                    ) -> Tuple[List[RouteInfo], Optional[BaseException]]:
    routes: List[RouteInfo] = []
    current: Optional[RouteInfo] = None

    def _finalize(r: Optional[RouteInfo]) -> Optional[BaseException]:
        if r is None:
            return None
        if not r.Route:
            return ValueError("missing api:route")
        if not r.Desc:
            return ValueError(f"missing api:desc field in route {r.Route!r}")
        if not r.Params:
            return ValueError(f"missing api:params field in route {r.Route!r}")
        if not r.Response:
            return ValueError(f"missing api:response field in route {r.Route!r}")
        routes.append(r)
        return None

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as e:
        return [], e
    for line in text.splitlines():
        line = line.strip()
        m = _API_RE.match(line)
        if m is None:
            continue
        key, val = m.group(1), m.group(2).strip()
        if not val:
            return [], ValueError(f"missing value for key {key!r}")
        if key == "route":
            err = _finalize(current)
            if err is not None:
                return [], err
            current = RouteInfo(Route=val)
        elif key == "desc":
            if current is None:
                return [], ValueError("saw api:desc before api:route")
            current.Desc = (current.Desc + "\n" + val) if current.Desc else val
        elif key == "params":
            if current is None:
                return [], ValueError("saw api:params before api:route")
            if current.Params:
                return [], ValueError(f"duplicate api:params in route {current.Route!r}")
            current.Params = val
            if val in params_map:
                current.QueryParams = list(params_map[val])
        elif key == "response":
            if current is None:
                return [], ValueError("saw api:response before api:route")
            if current.Response:
                return [], ValueError(f"duplicate api:response in route {current.Route!r}")
            current.Response = val
            before, sep, after = val.partition("[")
            if before == "PaginatedResponse" and sep and after.endswith("]"):
                current.ResponsePaginatedType = after[:-1]
                first = current.ResponsePaginatedType[:1]
                current.LinkPaginatedType = first.isupper() if first else False
        elif key == "example":
            if current is None:
                return [], ValueError("saw api:example before api:route")
            current.Examples.append(Example(Request=val))
        else:
            route = current.Route if current is not None else "(unknown route)"
            return [], ValueError(f"unknown api key {key!r} in route {route}")
    err = _finalize(current)
    if err is not None:
        return [], err
    if not routes:
        return [], ValueError("no routes found")
    return routes, None


def executeExamples(ctx: Any, base_url: str, routes: List[RouteInfo]) -> Optional[BaseException]:
    try:
        client = httpx.Client(timeout=5.0)
    except Exception as e:  # pragma: no cover
        return e
    try:
        for r in routes:
            for ex in r.Examples:
                url = urljoin(base_url + "/", ex.Request.lstrip("/"))
                try:
                    resp = client.get(url)
                    body = resp.content
                except httpx.HTTPError as e:
                    ex.Response = f"getting response: {e}"
                    continue
                try:
                    formatted = json.dumps(json.loads(body), indent=2)
                except (json.JSONDecodeError, UnicodeDecodeError) as e:
                    ex.Response = f"indenting response: {e}"
                    continue
                ex.Response = formatted
    finally:
        client.close()
    return None


# ----------------------------------------------------------------------
# Public entry points
# ----------------------------------------------------------------------


_routes_mu = threading.Lock()
_routes: Optional[List[RouteInfo]] = None
_route_err: Optional[BaseException] = None


def _load_embedded(name: str) -> bytes:
    here = os.path.dirname(__file__)
    path = os.path.join(here, name)
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except FileNotFoundError:
        return b""


def calculateRoutes(ctx: Any, base_url: str) -> Tuple[List[RouteInfo], Optional[BaseException]]:
    params_data = _load_embedded("params.go")
    params_map, err = parseParamsFile(params_data)
    if err is not None:
        return [], err
    api_data = _load_embedded("api.go")
    routes, err = readRouteInfo(api_data, params_map)
    if err is not None:
        return [], err
    if base_url:
        err = executeExamples(ctx, base_url, routes)
        if err is not None:
            return [], err
    return routes, None


def RouteInfos(ctx: Any, base_url: str) -> Tuple[List[RouteInfo], Optional[BaseException]]:
    """Return the cached route documentation; lazily computes on first call."""
    global _routes, _route_err
    with _routes_mu:
        if _routes is None and _route_err is None:
            _routes, _route_err = calculateRoutes(ctx, base_url)
        return list(_routes or []), _route_err


__all__ = [
    "QueryParam",
    "Example",
    "RouteInfo",
    "parseParamsFile",
    "readRouteInfo",
    "executeExamples",
    "calculateRoutes",
    "RouteInfos",
]
