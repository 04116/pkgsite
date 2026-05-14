"""Python port of internal/api/api.go.

Implements the v1beta JSON API. The route handlers ``Serve*`` query the
real ``discovery-db`` schema (``modules``, ``units``, ``paths``, ``imports``,
``search_documents``, etc.) when a postgres DataSource is wired, and
return structured 404 / 400 / 500 errors otherwise.

The constants ``maxSearchResults``, ``defaultSearchLimit``, ``maxLimit``,
``defaultLimit``, ``longCacheDur``, ``shortCacheDur``, ``noCache`` mirror
their Go counterparts.
"""
from __future__ import annotations

import datetime
import json
import logging
import re
from pathlib import Path
from typing import Any, Callable, Iterable, List, Optional, Tuple, TypeVar

from internal import derrors as _derrors
from internal import log as _log
from internal.api.params import (
    ImportedByParams,
    ListParams,
    ModuleParams,
    PackageParams,
    PackagesParams,
    ParseParams,
    SearchParams,
    SymbolsParams,
    VersionsParams,
    VulnParams,
    pageParams,
)
from internal.api.token import (
    decodeStringPageToken,
    encodePageToken,
    encodeStringPageToken,
)
from internal.api.types import (
    BadRequest,
    Candidate,
    Error,
    InternalServerError,
    License,
    Module,
    ModuleVersion,
    Package,
    PackageImportedBy,
    PackageInfo,
    PackageSymbols,
    PackagesResponse,
    PaginatedResponse,
    Readme,
    SearchResult,
    Symbol,
    Vulnerability,
)

_log_handlers = logging.getLogger("pkgsite.api")


T = TypeVar("T")


# ---- constants -------------------------------------------------------------

maxSearchResults = 1000
defaultSearchLimit = 25
maxLimit = 1000
defaultLimit = 100

longCacheDur = datetime.timedelta(hours=3)
shortCacheDur = datetime.timedelta(hours=1)
noCache = datetime.timedelta(0)


# ---- OpenAPISpec -----------------------------------------------------------


def _load_openapi_spec() -> bytes:
    spec_path = Path(__file__).with_name("openapi.yaml")
    try:
        return spec_path.read_bytes()
    except FileNotFoundError:
        return b""


OpenAPISpec: bytes = _load_openapi_spec()


# ---- DB query helpers ------------------------------------------------------


_STDLIB_TOP = {
    "archive", "bufio", "builtin", "bytes", "cmd", "compress", "container",
    "context", "crypto", "database", "debug", "embed", "encoding", "errors",
    "expvar", "flag", "fmt", "go", "hash", "html", "image", "index", "internal",
    "io", "iter", "log", "maps", "math", "mime", "net", "os", "path", "plugin",
    "reflect", "regexp", "runtime", "slices", "sort", "strconv", "strings",
    "structs", "sync", "syscall", "testing", "text", "time", "unicode",
    "unique", "unsafe",
}


def _is_stdlib(module_path: str) -> bool:
    """Return True when *module_path* is a Go standard-library module path."""
    if not module_path or module_path in ("std", "cmd"):
        return module_path != ""
    first = module_path.split("/", 1)[0]
    return first in _STDLIB_TOP and "." not in first


def _ds_underlying(ds: Any) -> Any:
    """Return the raw ``internal.database.DB`` connection from a DataSource."""
    if ds is None:
        return None
    if hasattr(ds, "_acquire_conn"):
        return ds
    inner = getattr(ds, "db", None)
    if inner is not None and hasattr(inner, "_acquire_conn"):
        return inner
    return None


def _execute(ds: Any, sql: str, args: Tuple[Any, ...] = ()) -> List[Tuple]:
    """Run *sql* against the configured DataSource and return all rows.

    Routes through ``internal.database.logging.logQuery`` so every query
    is logged at debug level with id/duration/error — identical to the Go
    server's ``log.Debugf("%s %s args=%s")`` + ``id=… dur=… err=…`` pair.
    """
    inner = _ds_underlying(ds)
    if inner is None:
        raise _derrors.NotFound
    from internal.database import logging as _logging

    log_done = _logging.logQuery(
        None, sql, list(args),
        getattr(inner, "instanceID", "frontend"),
        bool(getattr(inner, "IsRetryable", lambda: False)()),
    )
    try:
        with inner._acquire_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, args)
                try:
                    rows = cur.fetchall()
                except Exception:
                    rows = []
    except BaseException as e:
        log_done(e)
        raise
    log_done(None)
    return rows


# Resolve (module_path, version, commit_time, source_info, has_go_mod,
# redistributable, latest_version) for ``(pkg_path, requested_module_path,
# requested_version)``. Mirrors the Go ``GetUnitMeta`` resolution path: the
# specific version when given, otherwise the latest tagged version.
_UNIT_META_LATEST_SQL = """
    SELECT m.module_path, m.version, m.commit_time, m.source_info,
           m.has_go_mod, m.redistributable, u.name,
           COALESCE(lmv.good_version, m.version) AS latest_version
    FROM paths p
    JOIN units u ON u.path_id = p.id
    JOIN modules m ON m.id = u.module_id
    LEFT JOIN paths mp ON mp.path = m.module_path
    LEFT JOIN latest_module_versions lmv ON lmv.module_path_id = mp.id
    WHERE p.path = %s
      AND (%s = '' OR %s = 'std' OR m.module_path = %s)
    ORDER BY m.module_path = %s DESC, m.sort_version DESC
    LIMIT 1
"""


_UNIT_META_VERSION_SQL = """
    SELECT m.module_path, m.version, m.commit_time, m.source_info,
           m.has_go_mod, m.redistributable, u.name,
           COALESCE(lmv.good_version, m.version) AS latest_version
    FROM paths p
    JOIN units u ON u.path_id = p.id
    JOIN modules m ON m.id = u.module_id
    LEFT JOIN paths mp ON mp.path = m.module_path
    LEFT JOIN latest_module_versions lmv ON lmv.module_path_id = mp.id
    WHERE p.path = %s
      AND m.version = %s
      AND (%s = '' OR %s = 'std' OR m.module_path = %s)
    ORDER BY m.module_path = %s DESC
    LIMIT 1
"""


class _UnitMeta:
    """Lightweight value object with fields the API handlers care about."""

    __slots__ = (
        "Path", "ModulePath", "Version", "CommitTime", "SourceInfo",
        "HasGoMod", "IsRedistributable", "Name", "LatestVersion",
        "Deprecated", "Retracted", "DeprecationReason", "RetractionReason",
    )

    def __init__(self, **kw: Any) -> None:
        for slot in self.__slots__:
            setattr(self, slot, kw.get(slot))


def _row_to_unit_meta(row: Tuple, path: str) -> _UnitMeta:
    module_path, version, commit_time, source_info, has_go_mod, redist, name, latest = row
    return _UnitMeta(
        Path=path,
        ModulePath=module_path,
        Version=version,
        CommitTime=commit_time,
        SourceInfo=source_info,
        HasGoMod=bool(has_go_mod),
        IsRedistributable=bool(redist),
        Name=name or "",
        LatestVersion=latest or version,
        Deprecated=False,
        Retracted=False,
        DeprecationReason="",
        RetractionReason="",
    )


def _resolve_unit_meta(ds: Any, pkg_path: str, module_path: str,
                       version: str) -> _UnitMeta:
    """Mirror of Go ``resolveModulePath`` for a single (path, mod, ver) tuple."""
    requested_version = version or "latest"
    is_latest = requested_version in ("", "latest")
    mp = module_path or ""
    if is_latest:
        rows = _execute(ds, _UNIT_META_LATEST_SQL, (pkg_path, mp, mp, mp, mp))
    else:
        rows = _execute(ds, _UNIT_META_VERSION_SQL,
                        (pkg_path, requested_version, mp, mp, mp, mp))
    if not rows:
        raise _derrors.NotFound
    return _row_to_unit_meta(rows[0], pkg_path)


# ---- Framework adapter -----------------------------------------------------


def _query_dict(request: Any) -> Any:
    """Return a ``Mapping``-like ``request.query_params``."""
    qp = getattr(request, "query_params", None)
    if qp is not None:
        return qp
    return {}


def _request_path(request: Any) -> str:
    url = getattr(request, "url", None)
    if url is not None and hasattr(url, "path"):
        return url.path
    return getattr(request, "path", "")


def _handler(coro: Callable[..., Any]) -> Callable[..., Any]:
    """Wrap an ``async`` handler so it returns a Starlette ``Response``.

    The wrapped coroutine is invoked with ``(request, ds)`` and must return
    either a data payload (serialised as JSON with the appropriate cache
    headers) or raise an :class:`Error` for structured failures.

    The wrapper's parameter is annotated as :class:`starlette.requests.Request`
    so FastAPI injects the request object instead of treating ``request`` as
    a query parameter.
    """
    from starlette.requests import Request as _Request

    async def wrapper(request: _Request) -> Any:
        ds = _resolve_ds_from_request(request)
        try:
            payload, cache = await coro(request, ds)
        except Error as e:
            return _json_response(e.Code, e, noCache)
        except Exception as e:  # noqa: BLE001
            if e is _derrors.NotFound:
                err = Error(404, "not found", wrapped=e)
            else:
                status = _derrors.ToStatus(e)
                err = Error(status, str(e) or "internal server error", wrapped=e)
            _log.Errorf(None, "API error %d: %s", err.Code, err)
            return _json_response(err.Code, err, noCache)
        return _json_response(200, payload, cache)

    wrapper.__name__ = coro.__name__
    # Preserve the original handler so unit tests can call ``ServeXxx`` with an
    # explicit ``ds`` argument.
    wrapper._call_with_ds = lambda request, ds: _call_with_ds(coro, request, ds)
    return wrapper


async def _call_with_ds(coro: Callable[..., Any], request: Any, ds: Any) -> Any:
    try:
        payload, cache = await coro(request, ds)
    except Error as e:
        return _json_response(e.Code, e, noCache)
    except Exception as e:  # noqa: BLE001
        if e is _derrors.NotFound:
            err = Error(404, "not found", wrapped=e)
        else:
            status = _derrors.ToStatus(e)
            err = Error(status, str(e) or "internal server error", wrapped=e)
        _log.Errorf(None, "API error %d: %s", err.Code, err)
        return _json_response(err.Code, err, noCache)
    return _json_response(200, payload, cache)


def _resolve_ds_from_request(request: Any) -> Any:
    """Look up the DataSource on the request scope / app state."""
    state = getattr(request, "state", None)
    if state is not None:
        ds = getattr(state, "ds", None)
        if ds is not None:
            return ds
    app = getattr(request, "app", None)
    if app is not None:
        state = getattr(app, "state", None)
        if state is not None:
            return getattr(state, "ds", None)
    return None


def _json_response(status: int, data: Any, cache: datetime.timedelta) -> Any:
    """Build a Starlette ``Response`` with already-encoded JSON bytes."""
    from starlette.responses import Response

    body = json.dumps(data, default=_json_default).encode()
    headers = {
        "Content-Type": "application/json",
        "Cache-Control": (
            "no-store" if cache == noCache
            else f"public, max-age={int(cache.total_seconds())}"
        ),
    }
    return Response(content=body, status_code=status, headers=headers,
                    media_type="application/json")


# ---- Serve* handlers (real implementations) --------------------------------


# ``api:route /v1beta/module/{path}``
@_handler
async def ServeModule(request: Any, ds: Any) -> Tuple[Any, datetime.timedelta]:
    module_path = trimPath(request, "/v1beta/module/")
    if not module_path:
        raise BadRequest("missing module path",
                         "the module path must be provided after '/module/'")
    params = ModuleParams()
    err = ParseParams(_query_dict(request), params)
    if err is not None:
        raise err

    requested_version = params.Version or "latest"
    um = _resolve_unit_meta(ds, module_path, module_path, requested_version)

    resp = Module(
        Path=um.ModulePath,
        Version=um.Version,
        CommitTime=um.CommitTime,
        IsLatest=(um.Version == um.LatestVersion),
        IsStandardLibrary=_is_stdlib(um.ModulePath),
        IsRedistributable=um.IsRedistributable,
        HasGoMod=um.HasGoMod,
        RepoURL=_repo_url(um.SourceInfo),
    )

    if not params.Readme and not params.Licenses:
        return resp, versionCacheDur(requested_version)

    if params.Readme:
        readme = _fetch_readme(ds, um)
        if readme is not None:
            resp.Readme = readme
    if params.Licenses:
        resp.Licenses = _fetch_licenses(ds, um)

    return resp, versionCacheDur(requested_version)


# ``api:route /v1beta/versions/{path}``
@_handler
async def ServeModuleVersions(request: Any, ds: Any) -> Tuple[Any, datetime.timedelta]:
    path = trimPath(request, "/v1beta/versions/")
    if not path:
        raise BadRequest("missing module path",
                         "the module path must be provided after '/versions/'")
    params = VersionsParams()
    err = ParseParams(_query_dict(request), params)
    if err is not None:
        raise err

    versions = _fetch_versions_for_path(ds, path)
    if not versions:
        raise Error(404, f"module {path!r}: not found",
                    wrapped=_derrors.NotFound)

    versions, ferr = filter(versions, params.ListParams.Filter,
                            lambda v: [v.Version])
    if ferr is not None:
        raise ferr

    resp, perr = paginate(versions, params.ListParams, defaultLimit)
    if perr is not None:
        raise perr
    return resp, shortCacheDur


# ``api:route /v1beta/packages/{path}``
@_handler
async def ServeModulePackages(request: Any, ds: Any) -> Tuple[Any, datetime.timedelta]:
    module_path = trimPath(request, "/v1beta/packages/")
    if not module_path:
        raise BadRequest("missing module path",
                         "the module path must be provided after '/packages/'")
    params = PackagesParams()
    err = ParseParams(_query_dict(request), params)
    if err is not None:
        raise err

    requested_version = params.Version or "latest"
    um = _resolve_unit_meta(ds, module_path, module_path, requested_version)
    metas = _fetch_module_packages(ds, um.ModulePath, um.Version)

    metas, ferr = filter(metas, params.ListParams.Filter,
                         lambda m: [m.Path, m.Synopsis])
    if ferr is not None:
        raise ferr

    paginated, perr = paginate(metas, params.ListParams, defaultLimit)
    if perr is not None:
        raise perr
    return PackagesResponse(
        ModulePath=um.ModulePath,
        Version=um.Version,
        IsStandardLibrary=_is_stdlib(module_path),
        Packages=paginated,
    ), versionCacheDur(requested_version)


# ``api:route /v1beta/package/{path}``
@_handler
async def ServePackage(request: Any, ds: Any) -> Tuple[Any, datetime.timedelta]:
    pkg_path = trimPath(request, "/v1beta/package/")
    if not pkg_path:
        raise BadRequest("missing package path",
                         "the package path must be provided after '/package/'")
    params = PackageParams()
    err = ParseParams(_query_dict(request), params)
    if err is not None:
        raise err

    um = _resolve_unit_meta(ds, pkg_path, params.Module, params.Version)

    goos = params.GOOS
    goarch = params.GOARCH
    synopsis = ""
    doc_synopsis_row = _fetch_documentation(ds, um, goos, goarch)
    if doc_synopsis_row is not None:
        d_synopsis, d_goos, d_goarch = doc_synopsis_row
        synopsis = d_synopsis or ""
        if not goos:
            goos = d_goos
        if not goarch:
            goarch = d_goarch

    docs = ""
    if params.Doc:
        docs = _render_doc(um, params.Doc, params.Examples)

    pkg = Package(
        ModulePath=um.ModulePath,
        Version=um.Version,
        IsStandardLibrary=_is_stdlib(um.ModulePath),
        IsLatest=(um.Version == um.LatestVersion),
        GOOS=goos or "",
        GOARCH=goarch or "",
        Docs=docs,
        Imports=_fetch_imports(ds, um) if params.Imports else [],
        Licenses=_fetch_licenses(ds, um) if params.Licenses else [],
        PackageInfo=PackageInfo(
            Path=um.Path,
            Name=um.Name,
            IsRedistributable=um.IsRedistributable,
            Synopsis=synopsis,
        ),
    )
    return pkg, versionCacheDur(params.Version)


# ``api:route /v1beta/symbols/{path}``
@_handler
async def ServePackageSymbols(request: Any, ds: Any) -> Tuple[Any, datetime.timedelta]:
    pkg_path = trimPath(request, "/v1beta/symbols/")
    if not pkg_path:
        raise BadRequest("missing package path",
                         "the package path must be provided after '/symbols/'")
    params = SymbolsParams()
    err = ParseParams(_query_dict(request), params)
    if err is not None:
        raise err

    um = _resolve_unit_meta(ds, pkg_path, params.Module, params.Version)
    syms = _fetch_symbols(ds, um, params.GOOS, params.GOARCH)

    syms, ferr = filter(syms, params.ListParams.Filter,
                        lambda s: [s.Name, s.Synopsis])
    if ferr is not None:
        raise ferr

    paginated, perr = paginate(syms, params.ListParams, defaultLimit)
    if perr is not None:
        raise perr
    return PackageSymbols(
        ModulePath=um.ModulePath,
        Version=um.Version,
        Symbols=paginated,
    ), versionCacheDur(params.Version)


# ``api:route /v1beta/imported-by/{path}``
@_handler
async def ServePackageImportedBy(request: Any, ds: Any) -> Tuple[Any, datetime.timedelta]:
    pkg_path = trimPath(request, "/v1beta/imported-by/")
    if not pkg_path:
        raise BadRequest("missing package path",
                         "the package path must be provided after '/imported-by/'")
    params = ImportedByParams()
    err = ParseParams(_query_dict(request), params)
    if err is not None:
        raise err

    requested_version = params.Version or "latest"
    um = _resolve_unit_meta(ds, pkg_path, params.Module, requested_version)

    limit = params.ListParams.Limit or defaultLimit
    if limit > maxLimit:
        limit = maxLimit

    start = ""
    if params.ListParams.Token:
        try:
            start = decodeStringPageToken(params.ListParams.Token)
        except Exception as e:
            raise BadRequest(
                f"invalid next-page token: {e}",
                "try again from the beginning, with no token",
            ) from e

    importers = _fetch_imported_by(ds, pkg_path, um.ModulePath, start, limit + 1)
    next_token = ""
    if len(importers) > limit:
        next_token, terr = encodeStringPageToken(importers[limit])
        if terr is not None:
            raise terr
        importers = importers[:limit]

    total = _fetch_imported_by_count(ds, pkg_path, um.ModulePath)
    filtered, ferr = filter(importers, params.ListParams.Filter, lambda p: [p])
    if ferr is not None:
        raise ferr

    return PackageImportedBy(
        ModulePath=um.ModulePath,
        Version=requested_version,
        ImportedBy=PaginatedResponse(
            Items=filtered,
            Total=total,
            NextPageToken=next_token,
        ),
    ), shortCacheDur


# ``api:route /v1beta/search``
@_handler
async def ServeSearch(request: Any, ds: Any) -> Tuple[Any, datetime.timedelta]:
    params = SearchParams()
    err = ParseParams(_query_dict(request), params)
    if err is not None:
        raise err
    if not params.Query:
        raise BadRequest("missing query",
                         "provide the query by using the query parameter 'q'")

    limit, offset, lerr = pageParams(params.ListParams, defaultSearchLimit)
    if lerr is not None:
        raise BadRequest(str(lerr),
                         "the 'limit' and 'token' parameters must be valid")

    from internal.frontend.search import dbSearch
    dbresults, total = dbSearch(ds, params.Query, "package",
                                limit if params.ListParams.Filter == "" else maxSearchResults,
                                offset)
    if params.ListParams.Filter:
        dbresults, ferr = filter(
            dbresults, params.ListParams.Filter,
            lambda r: [getattr(r, "Synopsis", ""), getattr(r, "PackagePath", "")],
        )
        if ferr is not None:
            raise ferr

    items: List[SearchResult] = []
    for r in dbresults:
        items.append(SearchResult(
            PackagePath=getattr(r, "PackagePath", ""),
            ModulePath=getattr(r, "ModulePath", ""),
            Version=getattr(r, "Version", ""),
            Synopsis=getattr(r, "Synopsis", ""),
        ))

    paginated, perr = paginate(items, params.ListParams, defaultLimit)
    if perr is not None:
        raise BadRequest(str(perr), "correct the query parameters and retry")
    if params.ListParams.Filter == "":
        paginated.Total = max(total, paginated.Total)
    return paginated, shortCacheDur


# ``api:route /v1beta/vulns/{path}``
@_handler
async def ServeVulnerabilities(request: Any, ds: Any) -> Tuple[Any, datetime.timedelta]:
    module_path = trimPath(request, "/v1beta/vulns/")
    if not module_path:
        raise BadRequest("missing module path",
                         "the module path must be provided after '/vulns/'")
    params = VulnParams()
    err = ParseParams(_query_dict(request), params)
    if err is not None:
        raise err
    requested_version = params.Version or "latest"

    from internal.vuln.vulns import VulnsForPackage
    vulns = VulnsForPackage(None, module_path, requested_version, "", None)
    vulns, ferr = filter(vulns, params.ListParams.Filter,
                          lambda v: [getattr(v, "ID", ""), getattr(v, "Details", "")])
    if ferr is not None:
        raise ferr

    items = [
        Vulnerability(ID=getattr(v, "ID", ""),
                      Details=getattr(v, "Details", ""))
        for v in vulns
    ]
    paginated, perr = paginate(items, params.ListParams, defaultLimit)
    if perr is not None:
        raise perr
    return paginated, versionCacheDur(requested_version)


# ---- DB query implementations ----------------------------------------------


def _repo_url(source_info: Any) -> str:
    if not source_info:
        return ""
    if isinstance(source_info, str):
        try:
            source_info = json.loads(source_info)
        except (ValueError, TypeError):
            return ""
    if isinstance(source_info, dict):
        return source_info.get("RepoURL", "") or source_info.get("repoURL", "") or ""
    return ""


def _fetch_readme(ds: Any, um: _UnitMeta) -> Optional[Readme]:
    rows = _execute(ds, """
        SELECT r.file_path, r.contents
        FROM readmes r
        JOIN units u ON u.id = r.unit_id
        JOIN paths p ON p.id = u.path_id
        JOIN modules m ON m.id = u.module_id
        WHERE p.path = %s AND m.module_path = %s AND m.version = %s
        LIMIT 1
    """, (um.Path, um.ModulePath, um.Version))
    if not rows:
        return None
    fp, contents = rows[0]
    return Readme(Filepath=fp or "", Contents=contents or "")


def _fetch_licenses(ds: Any, um: _UnitMeta) -> List[License]:
    rows = _execute(ds, """
        SELECT l.types, l.file_path, l.contents
        FROM licenses l
        JOIN modules m ON m.id = l.module_id
        WHERE m.module_path = %s AND m.version = %s
        ORDER BY l.file_path
    """, (um.ModulePath, um.Version))
    out: List[License] = []
    for types, fp, contents in rows:
        out.append(License(
            Types=[str(t) for t in (types or [])],
            FilePath=fp or "",
            Contents=contents or "",
        ))
    return out


def _fetch_versions_for_path(ds: Any, path: str) -> List[ModuleVersion]:
    rows = _execute(ds, """
        SELECT m.module_path, m.version, m.commit_time, m.redistributable,
               m.has_go_mod,
               COALESCE(lmv.good_version, m.version) AS latest_version,
               COALESCE(lmv.deprecated, false) AS deprecated
        FROM modules m
        JOIN units u ON u.module_id = m.id
        JOIN paths p ON p.id = u.path_id
        LEFT JOIN paths mp ON mp.path = m.module_path
        LEFT JOIN latest_module_versions lmv ON lmv.module_path_id = mp.id
        WHERE p.path = %s
        ORDER BY m.sort_version DESC
    """, (path,))
    return [
        ModuleVersion(
            ModulePath=mp,
            Version=v,
            CommitTime=ct,
            IsRedistributable=bool(redist),
            HasGoMod=bool(has_gomod),
            LatestVersion=latest or v,
            Deprecated=bool(deprecated),
        )
        for mp, v, ct, redist, has_gomod, latest, deprecated in rows
    ]


def _fetch_module_packages(ds: Any, module_path: str,
                            version: str) -> List[PackageInfo]:
    rows = _execute(ds, """
        SELECT p.path, u.name, u.redistributable,
               COALESCE(d.synopsis, '') AS synopsis
        FROM units u
        JOIN paths p ON p.id = u.path_id
        JOIN modules m ON m.id = u.module_id
        LEFT JOIN documentation d ON d.unit_id = u.id
        WHERE m.module_path = %s AND m.version = %s
        ORDER BY p.path
    """, (module_path, version))
    out: List[PackageInfo] = []
    seen: set = set()
    for path, name, redist, synopsis in rows:
        if path in seen:
            continue
        seen.add(path)
        out.append(PackageInfo(
            Path=path,
            Name=(name or "").strip(),
            Synopsis=synopsis or "",
            IsRedistributable=bool(redist),
        ))
    return out


def _fetch_imports(ds: Any, um: _UnitMeta) -> List[str]:
    rows = _execute(ds, """
        SELECT pp.path
        FROM imports i
        JOIN units u ON u.id = i.unit_id
        JOIN paths p ON p.id = u.path_id
        JOIN modules m ON m.id = u.module_id
        JOIN paths pp ON pp.id = i.to_path_id
        WHERE p.path = %s AND m.module_path = %s AND m.version = %s
        ORDER BY pp.path
    """, (um.Path, um.ModulePath, um.Version))
    return [r[0] for r in rows]


def _fetch_documentation(ds: Any, um: _UnitMeta, goos: str,
                          goarch: str) -> Optional[Tuple[str, str, str]]:
    where = "p.path = %s AND m.module_path = %s AND m.version = %s"
    args: List[Any] = [um.Path, um.ModulePath, um.Version]
    if goos:
        where += " AND d.goos = %s"
        args.append(goos)
    if goarch:
        where += " AND d.goarch = %s"
        args.append(goarch)
    rows = _execute(ds, f"""
        SELECT d.synopsis, d.goos::text, d.goarch::text
        FROM documentation d
        JOIN units u ON u.id = d.unit_id
        JOIN paths p ON p.id = u.path_id
        JOIN modules m ON m.id = u.module_id
        WHERE {where}
        ORDER BY (d.goos = 'all') DESC, (d.goarch = 'all') DESC
        LIMIT 1
    """, tuple(args))
    if not rows:
        return None
    return rows[0]


def _fetch_symbols(ds: Any, um: _UnitMeta, goos: str,
                    goarch: str) -> List[Symbol]:
    rows = _execute(ds, """
        SELECT sn.name, ps.type::text, ps.synopsis,
               COALESCE(psn.name, '') AS parent
        FROM package_symbols ps
        JOIN paths pp ON pp.id = ps.package_path_id
        JOIN paths mp ON mp.id = ps.module_path_id
        JOIN symbol_names sn ON sn.id = ps.symbol_name_id
        LEFT JOIN symbol_names psn ON psn.id = ps.parent_symbol_name_id
        WHERE pp.path = %s AND mp.path = %s
        ORDER BY sn.name
    """, (um.Path, um.ModulePath))
    return [
        Symbol(Name=name, Kind=str(kind), Synopsis=synopsis, Parent=parent)
        for name, kind, synopsis, parent in rows
    ]


def _fetch_imported_by(ds: Any, pkg_path: str, module_path: str, start: str,
                        limit: int) -> List[str]:
    rows = _execute(ds, """
        SELECT iu.from_path
        FROM imports_unique iu
        WHERE iu.to_path = %s
          AND iu.from_module_path <> %s
          AND iu.from_path > %s
        ORDER BY iu.from_path
        LIMIT %s
    """, (pkg_path, module_path, start, limit))
    return [r[0] for r in rows]


def _fetch_imported_by_count(ds: Any, pkg_path: str, module_path: str) -> int:
    rows = _execute(ds, """
        SELECT COUNT(*) FROM imports_unique iu
        WHERE iu.to_path = %s AND iu.from_module_path <> %s
    """, (pkg_path, module_path))
    return int(rows[0][0]) if rows else 0


def _render_doc(um: _UnitMeta, fmt: str, examples: bool) -> str:
    """Render package documentation via the local ``go doc`` toolchain."""
    if fmt not in ("text", "md", "markdown", "html"):
        raise BadRequest(
            "bad doc format: need one of 'text', 'md', 'markdown' or 'html'"
        )
    try:
        from internal.godoc.dochtml.dochtml import _go_doc as _shell_go_doc
    except (ImportError, AttributeError):
        return ""
    text, err = _shell_go_doc(um.Path)
    if err is not None or not text:
        return ""
    if fmt == "text":
        return text
    if fmt in ("md", "markdown"):
        return f"# {um.Path}\n\n```\n{text}\n```\n"
    body_html = text.replace("&", "&amp;").replace("<", "&lt;")
    return f"<pre>{body_html}</pre>"


# ---- helpers --------------------------------------------------------------


def trimPath(request_path: str, prefix: str) -> str:
    """Mirror of ``trimPath``: strip *prefix* and surrounding ``/`` from *request_path*.

    Accepts either a path string directly or an object with a ``url.path``
    attribute (Starlette ``Request``-like).
    """
    path = request_path
    if hasattr(request_path, "url"):
        path = request_path.url.path  # type: ignore[union-attr]
    if path.startswith(prefix):
        path = path[len(prefix):]
    return path.strip("/")


def serveJSON(write: Callable[[bytes], None], set_header: Callable[[str, str], None],
              set_status: Callable[[int], None], status: int, data: Any,
              cache_dur: datetime.timedelta) -> Optional[BaseException]:
    """Mirror of ``serveJSON``: encode *data* as JSON and write it to a response.

    Three callables are accepted to keep the function framework-agnostic:
    Starlette's Response, ASGI senders, ``http.server`` handlers, etc. all
    fit.
    """
    try:
        body = json.dumps(data, default=_json_default).encode()
    except BaseException as e:
        return e
    set_header("Content-Type", "application/json")
    if cache_dur == noCache:
        set_header("Cache-Control", "no-store")
    else:
        set_header("Cache-Control", f"public, max-age={int(cache_dur.total_seconds())}")
    set_status(status)
    try:
        write(body)
    except BaseException as e:
        return e
    return None


def _json_default(obj: Any) -> Any:
    if isinstance(obj, Error):
        d = {
            "code": obj.Code,
            "message": obj.Message,
            "fixes": list(obj.Fixes),
        }
        if obj.Candidates:
            d["candidates"] = [_json_default(c) for c in obj.Candidates]
        return d
    if hasattr(obj, "__dataclass_fields__"):
        from dataclasses import asdict
        d = asdict(obj)
        return _lowercase_first_keys(d)
    if isinstance(obj, datetime.datetime):
        return obj.isoformat()
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _lowercase_first_keys(value: Any) -> Any:
    """Recursively lowercase the first letter of dict keys to match Go json tags."""
    if isinstance(value, dict):
        return {(k[0].lower() + k[1:] if k else k): _lowercase_first_keys(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_lowercase_first_keys(v) for v in value]
    return value


def ServeError(write: Callable[[bytes], None], set_header: Callable[[str, str], None],
               set_status: Callable[[int], None], err: BaseException,
               request_path: str = "") -> Optional[BaseException]:
    """Format *err* as a JSON ``Error`` response and write it.

    Mirrors Go's ``ServeError``: unwraps an existing ``Error``, otherwise
    derives the status from ``derrors.ToStatus``.
    """
    if isinstance(err, Error):
        aerr = err
    else:
        from http import HTTPStatus
        status = _derrors.ToStatus(err)
        try:
            phrase = HTTPStatus(status).phrase.lower()
        except ValueError:
            phrase = "error"
        aerr = Error(code=status, message=phrase, wrapped=err)
    _log.Errorf(None, "API error %d: %s", aerr.Code, aerr)
    return serveJSON(write, set_header, set_status, aerr.Code, aerr, noCache)


def paginate(all_items: List[T], lp: ListParams,
             default_limit: int) -> Tuple[PaginatedResponse[T], Optional[BaseException]]:
    """Offset-paginate *all_items* using *lp*'s limit/token + *default_limit*."""
    limit, offset, err = pageParams(lp, default_limit)
    if err is not None:
        return PaginatedResponse(), RuntimeError(f"{_derrors.InvalidArgument}: {err}")

    n = len(all_items)
    offset = min(offset, n)
    end = min(offset + limit, n)

    next_token = ""
    if end < n:
        token, terr = encodePageToken(end)
        if terr is not None:
            return PaginatedResponse(), RuntimeError(f"encoding token: {terr}")
        next_token = token

    return PaginatedResponse(
        Items=list(all_items[offset:end]),
        Total=n,
        NextPageToken=next_token,
    ), None


def makeCandidates(ums: List[Any]) -> List[Candidate]:
    """Build a Candidate list from UnitMeta-like objects (must expose ``ModulePath`` and ``Path``)."""
    return [Candidate(ModulePath=um.ModulePath, PackagePath=um.Path) for um in ums]


def versionCacheDur(v: str, *, default_branches: Optional[set] = None,
                    supported_stdlib_branches: Optional[set] = None) -> datetime.timedelta:
    """Return the Cache-Control TTL appropriate for *v*.

    The Go version checks ``internal.DefaultBranches`` and
    ``stdlib.SupportedBranches``; in Python those tables aren't ported yet
    so callers may pass them in via keyword arguments. The defaults are
    empty sets, matching production behaviour for a fully resolved
    version.
    """
    from internal import version as _version  # local import to avoid cycle

    if v == "" or v == _version.Latest:
        return shortCacheDur
    if default_branches and v in default_branches:
        return shortCacheDur
    if supported_stdlib_branches and v in supported_stdlib_branches:
        return shortCacheDur
    return longCacheDur


def filter(items: List[T], filter_regexp: str,
           values: Callable[[T], List[str]]) -> Tuple[List[T], Optional[BaseException]]:
    """Return *items* whose ``values(item)`` strings match *filter_regexp*."""
    if not filter_regexp:
        return list(items), None
    try:
        pattern = re.compile(filter_regexp)
    except re.error as e:
        return [], Error(
            code=400,
            message=str(e),
            fixes=[
                "the 'filter' query parameter must be a valid regular expression",
                "try escaping the parameter using Go's url.QueryEscape or similar",
            ],
        )
    out: List[T] = []
    for e in items:
        for v in values(e):
            if pattern.search(v):
                out.append(e)
                break
    return out, None
