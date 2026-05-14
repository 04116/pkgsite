"""Python port of internal/frontend/search.go.

Pure helpers for the ``/search`` route: query parsing, mode detection,
result formatting, time strings. The DB-backed ``fetchSearchPage``
needs a real PostgresDB data source and is therefore a thin wrapper
that raises :class:`NotImplementedError` until one is wired in.
"""
from __future__ import annotations

import dataclasses
import datetime
import logging
from typing import Any, Dict, List, Optional

import internal as _internal
from internal import stdlib as _stdlib
from internal import vuln as _vuln
from internal.frontend.breadcrumb import link
from internal.frontend.header import absoluteTime as _absolute_time, effectiveName
from internal.frontend.serrors import DatasourceNotSupportedError, ServerError
from internal.frontend.versions import DisplayVersion


_log = logging.getLogger("pkgsite.frontend.search")


defaultSearchLimit = 25
maxSearchQueryLength = 500
maxSearchOffset = 100
maxSearchPageSize = 100

searchModePackage = "package"
searchModeSymbol = "symbol"
searchModeVuln = "vuln"
symbolSearchFilter = "#"


@dataclasses.dataclass
class subResult:
    Heading: str = ""
    Links: List[link] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class SearchResult:
    Name: str = ""
    PackagePath: str = ""
    ModulePath: str = ""
    Version: str = ""
    ChipText: str = ""
    Synopsis: str = ""
    DisplayVersion: str = ""
    Licenses: List[str] = dataclasses.field(default_factory=list)
    CommitTime: str = ""
    NumImportedBy: str = ""
    Score: float = 0.0
    Symbols: Optional[subResult] = None
    SameModule: Optional[subResult] = None
    OtherMajor: Optional[subResult] = None
    SymbolName: str = ""
    SymbolKind: str = ""
    SymbolSynopsis: str = ""
    SymbolGOOS: str = ""
    SymbolGOARCH: str = ""
    SymbolLink: str = ""
    Vulns: List[Any] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class SearchPage:
    PackageTabQuery: str = ""
    Pagination: Any = None
    Results: List[SearchResult] = dataclasses.field(default_factory=list)
    SearchMode: str = ""


def rawSearchQuery(request: Any) -> str:
    q = ""
    try:
        q = (request.query_params or {}).get("q", "")
    except BaseException:
        pass
    return (q or "").strip()


def rawSearchMode(request: Any) -> str:
    m = ""
    try:
        m = (request.query_params or {}).get("m", "")
    except BaseException:
        pass
    return (m or "").strip()


def searchQueryAndFilters(request: Any):
    words = rawSearchQuery(request).split()
    filters: List[str] = []
    for i, w in enumerate(words):
        if w.startswith(symbolSearchFilter):
            stripped = w.lstrip(symbolSearchFilter)
            words[i] = stripped
            filters.append(stripped)
    return " ".join(words), filters


def isCapitalized(s: str) -> bool:
    return bool(s) and s[0].isupper()


def shouldDefaultToSymbolSearch(q: str) -> bool:
    if len(q.split()) != 1:
        return False
    if _internal.IsGoPkgInPathElement(q):
        return False
    parts = q.split(".")
    if len(parts) > 1:
        if len(parts) == 2 and _is_valid_semver(parts[1]):
            return False
        tlds = getattr(_internal, "TopLevelDomains", {})
        return not tlds.get(parts[-1], False)
    return isCapitalized(q)


_SEMVER_RE = __import__("re").compile(r"^v?\d+(\.\d+){0,2}([-+].+)?$")


def _is_valid_semver(v: str) -> bool:
    return bool(_SEMVER_RE.match(v))


def searchMode(request: Any) -> str:
    q, filters = searchQueryAndFilters(request)
    if filters:
        return searchModeSymbol
    raw = rawSearchMode(request)
    if raw in (searchModePackage, searchModeSymbol, searchModeVuln):
        return raw
    try:
        _, ok = _vuln.CanonicalAlias(q)
        if ok:
            return searchModeVuln
    except BaseException:
        pass
    if shouldDefaultToSymbolSearch(q):
        return searchModeSymbol
    return searchModePackage


def symbolSynopsis(r: Any) -> str:
    kind = getattr(r, "SymbolKind", "")
    name = getattr(r, "SymbolName", "")
    synopsis = getattr(r, "SymbolSynopsis", "")
    if kind == getattr(_internal, "SymbolKindField", "Field"):
        return f"\ntype {name.split('.', 1)[0]} struct {{\n\t{synopsis}\n}}\n"
    if kind == getattr(_internal, "SymbolKindMethod", "Method"):
        if not synopsis.startswith("func ("):
            return f"\ntype {name.split('.', 1)[0]} interface {{\n\t{synopsis}\n}}\n"
    return synopsis


def packagePaths(heading: str, rs: List[Any]) -> Optional[subResult]:
    if not rs:
        return None
    suffix_fn = getattr(_internal, "Suffix", lambda p, r: p)
    return subResult(
        Heading=heading,
        Links=[link(Href=r.PackagePath,
                     Body=suffix_fn(r.PackagePath, r.ModulePath))
                for r in rs],
    )


def modulePaths(heading: str, modulePathToMajor: Dict[str, int]
                  ) -> Optional[subResult]:
    if not modulePathToMajor:
        return None
    pairs = sorted(modulePathToMajor.items(), key=lambda kv: -kv[1])
    return subResult(
        Heading=heading,
        Links=[link(Href=p, Body=f"v{m}") for p, m in pairs],
    )


def elapsedTime(date: Optional[datetime.datetime]) -> str:
    if date is None:
        return "unknown"
    now = datetime.datetime.now(getattr(date, "tzinfo", None) or datetime.timezone.utc)
    if getattr(date, "tzinfo", None) is None:
        date = date.replace(tzinfo=now.tzinfo)
    delta = now - date
    hours = int(delta.total_seconds() // 3600)
    if hours == 1:
        return "1 hour ago"
    if hours < 6:
        return f"{hours} hours ago"
    days = hours // 24
    if days < 1:
        return "today"
    if days == 1:
        return "1 day ago"
    if days < 6:
        return f"{days} days ago"
    return _absolute_time(date)


def newSearchResult(r: Any, searchSymbols: bool) -> SearchResult:
    name = getattr(r, "Name", "")
    chip = ""
    if name == "main":
        chip = "command"
        name = effectiveName(getattr(r, "PackagePath", ""), getattr(r, "Name", ""))
    module_desc = "Other packages in module " + getattr(r, "ModulePath", "")
    if getattr(r, "ModulePath", "") == _stdlib.ModulePath:
        module_desc = "Related packages in the standard library"
        chip = "standard library"
    sr = SearchResult(
        Name=name,
        PackagePath=getattr(r, "PackagePath", ""),
        ModulePath=getattr(r, "ModulePath", ""),
        Version=getattr(r, "Version", ""),
        ChipText=chip,
        Synopsis=getattr(r, "Synopsis", ""),
        DisplayVersion=DisplayVersion(
            getattr(r, "ModulePath", ""),
            getattr(r, "Version", ""),
            getattr(r, "Version", ""),
        ),
        Licenses=list(getattr(r, "Licenses", []) or []),
        CommitTime=elapsedTime(getattr(r, "CommitTime", None)),
        NumImportedBy=str(getattr(r, "NumImportedBy", 0)),
        SameModule=packagePaths(module_desc + ":", list(getattr(r, "SameModule", []) or [])),
        OtherMajor=modulePaths("Other major versions:", dict(getattr(r, "OtherMajor", {}) or {})),
    )
    if searchSymbols:
        sr.SymbolName = getattr(r, "SymbolName", "")
        sr.SymbolKind = str(getattr(r, "SymbolKind", "")).lower()
        sr.SymbolSynopsis = symbolSynopsis(r)
        sr.SymbolGOOS = getattr(r, "SymbolGOOS", "")
        sr.SymbolGOARCH = getattr(r, "SymbolGOARCH", "")
        if sr.SymbolGOOS in (getattr(_internal, "All", "all"), "linux"):
            sr.SymbolLink = f"/{sr.PackagePath}#{sr.SymbolName}"
        else:
            sr.SymbolLink = f"/{sr.PackagePath}?GOOS={sr.SymbolGOOS}#{sr.SymbolName}"
    return sr


def searchRequestRedirectPath(ctx: Any, ds: Any, query: str, mode: str,
                                  vulnSupport: bool) -> str:
    """Return the redirect target for a search query, or empty string."""
    if "://" in query:
        query = query.split("://", 1)[1]
    try:
        id_, ok = _vuln.CanonicalGoID(query)
        if vulnSupport and ok:
            return f"/vuln/{id_}?q"
    except BaseException:
        pass
    requested = query.strip("/")
    if "/" not in requested or mode == searchModeVuln:
        return ""
    if requested.startswith("std/"):
        rest = requested[len("std/"):]
        if _stdlib.Contains(rest):
            requested = rest
    if not hasattr(ds, "GetUnitMeta"):
        return ""
    try:
        unknown_mod = getattr(_internal, "UnknownModulePath", "unknownModulePath")
        latest = "latest"
        meta = ds.GetUnitMeta(ctx, requested, unknown_mod, latest)
        if meta is None:
            return ""
    except BaseException:
        return ""
    return "/" + requested


_PROXY_INDEX_URL = "https://index.golang.org/index"
_proxy_index_cache: List[dict] = []


def _fetch_proxy_index(limit: int = 2000) -> List[dict]:
    """Return a cached snapshot of the most recent modules in the public proxy."""
    global _proxy_index_cache
    if _proxy_index_cache:
        return _proxy_index_cache
    try:
        import httpx
        r = httpx.get(
            _PROXY_INDEX_URL, params={"limit": limit},
            timeout=15.0,
        )
        if r.status_code != 200:
            return []
        out: List[dict] = []
        import json as _json
        for line in r.text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                out.append(_json.loads(line))
            except _json.JSONDecodeError:
                continue
        _proxy_index_cache = out
        return out
    except BaseException as e:
        _log.debug("searchProxy: index fetch failed: %s", e)
        return []


# Mirrors the Go server's "popular" search path (see
# ``internal/postgres/search.go``): the migration ships a ``popular_search``
# SQL function that wraps the ranking heuristics used by pkg.go.dev.
_DB_SEARCH_SQL = """
    SELECT
        ps.package_path,
        ps.module_path,
        ps.version,
        ps.commit_time,
        ps.imported_by_count,
        ps.score
    FROM popular_search(%s::text, %s::integer, %s::integer,
                        %s::real, %s::real) AS ps
"""

# Per-package follow-up to fetch ``name``, ``synopsis``, ``license_types``
# (the ``popular_search`` SETOF type does not include them).
_DB_SEARCH_DETAILS_SQL = """
    SELECT
        sd.package_path,
        sd.name,
        COALESCE(sd.synopsis, ''),
        COALESCE(sd.license_types, ARRAY[]::text[])
    FROM search_documents sd
    WHERE sd.package_path = ANY(%s::text[])
"""

_NON_REDISTRIBUTABLE_PENALTY = 0.5
_NO_GO_MOD_PENALTY = 0.5


def _ds_underlying(ds: Any) -> Any:
    """Return the raw ``internal.database.DB`` connection from a DataSource.

    ``postgres.DB`` exposes its embedded ``internal.database.DB`` as the
    ``db`` attribute; if a raw ``internal.database.DB`` is passed in
    directly it is returned unchanged.
    """
    if ds is None:
        return None
    # Already a raw database.DB?
    if hasattr(ds, "_acquire_conn"):
        return ds
    # Otherwise, unwrap a ``postgres.DB`` (or anything else with a ``db`` attr).
    inner = getattr(ds, "db", None)
    if inner is not None and hasattr(inner, "_acquire_conn"):
        return inner
    return None


def dbSearch(ds: Any, query: str, mode: str, limit: int = 25,
                 offset: int = 0) -> tuple:
    """Query the real ``search_documents`` table.

    Mirrors the Go server's behaviour: full-text rank against
    ``tsv_search_tokens`` and ``tsv_path_tokens``, then order by
    ``imported_by_count``.

    Returns ``(results, total_count)``.
    """
    inner = _ds_underlying(ds)
    if inner is None or not hasattr(inner, "_acquire_conn"):
        return [], 0
    q = (query or "").strip()
    if not q:
        return [], 0
    from internal.database import logging as _db_logging

    instance_id = getattr(inner, "instanceID", "frontend")
    is_retryable = bool(getattr(inner, "IsRetryable", lambda: False)())

    search_args = (
        q, max(limit, 1), max(offset, 0),
        _NON_REDISTRIBUTABLE_PENALTY, _NO_GO_MOD_PENALTY,
    )
    log_search_done = _db_logging.logQuery(
        None, _DB_SEARCH_SQL, list(search_args), instance_id, is_retryable,
    )
    log_details_done = None
    try:
        with inner._acquire_conn() as conn:
            with conn.cursor() as cur:
                cur.execute(_DB_SEARCH_SQL, search_args)
                rows = cur.fetchall()
                log_search_done(None)
                paths = [
                    r[0].decode("utf-8", errors="replace")
                    if isinstance(r[0], (bytes, bytearray)) else r[0]
                    for r in rows
                ]
                details: dict = {}
                if paths:
                    log_details_done = _db_logging.logQuery(
                        None, _DB_SEARCH_DETAILS_SQL, [paths],
                        instance_id, is_retryable,
                    )
                    cur.execute(_DB_SEARCH_DETAILS_SQL, (paths,))
                    for path, name, synopsis, license_types in cur.fetchall():
                        details[path] = (name, synopsis, license_types)
                    log_details_done(None)
    except BaseException as e:  # noqa: BLE001
        # logQuery's done() emits the canonical "id=… dur=… err=…" line.
        if log_details_done is not None:
            log_details_done(e)
        else:
            log_search_done(e)
        _log.warning("dbSearch failed: %s", e)
        return [], 0
    def _s(v: Any) -> str:
        if v is None:
            return ""
        if isinstance(v, bytes):
            return v.decode("utf-8", errors="replace")
        return str(v)

    out: List[SearchResult] = []
    for package_path, module_path, version, commit_time, n_imported, score in rows:
        path = _s(package_path)
        name, synopsis, license_types = details.get(path, ("", "", []))
        out.append(SearchResult(
            Name=_s(name) or path.rsplit("/", 1)[-1],
            PackagePath=path,
            ModulePath=_s(module_path),
            Version=_s(version),
            DisplayVersion=_s(version),
            Synopsis=_s(synopsis),
            Licenses=[_s(x) for x in (license_types or [])],
            Score=float(score or 0.0),
            NumImportedBy=str(n_imported or 0),
            CommitTime=_format_commit_time(commit_time),
        ))
    # popular_search returns ``limit`` rows max; we don't have an exact total
    # without a second count query. When the page is full, signal "at least
    # one more page exists" by reporting offset+len+1, matching the Go server.
    if len(out) >= limit:
        total = offset + len(out) + 1
    else:
        total = offset + len(out)
    return out, total


def _format_commit_time(t: Any) -> str:
    if t is None:
        return ""
    try:
        import datetime as _dt
        if isinstance(t, _dt.datetime):
            return t.strftime("%b %d, %Y")
    except BaseException:
        pass
    return str(t)


def searchProxy(query: str, limit: int = 25, offset: int = 0) -> List[SearchResult]:
    """Search the live Go module index for *query* and return results.

    Mirrors the behaviour of the Go server's database-backed search by
    matching against module paths from ``index.golang.org``. Used when no
    DataSource is configured (i.e. running standalone without postgres).
    """
    q = (query or "").strip().lower()
    if not q:
        return []
    seen: Dict[str, dict] = {}
    for m in _fetch_proxy_index():
        path = m.get("Path", "")
        if q in path.lower():
            # Prefer the most recent version we've seen.
            existing = seen.get(path)
            if existing is None or m.get("Timestamp", "") > existing.get("Timestamp", ""):
                seen[path] = m
    matches = sorted(
        seen.values(),
        key=lambda m: (-len(m.get("Timestamp", "")), m.get("Path", "")),
    )
    end = min(len(matches), offset + max(limit, 1))
    matches = matches[offset:end]
    return [
        SearchResult(
            Name=m.get("Path", "").rsplit("/", 1)[-1],
            PackagePath=m.get("Path", ""),
            ModulePath=m.get("Path", ""),
            Version=m.get("Version", ""),
            DisplayVersion=m.get("Version", ""),
            Synopsis="",
            CommitTime=m.get("Timestamp", ""),
            NumImportedBy="0",
        )
        for m in matches
    ]


def fetchSearchPage(ctx: Any, ds: Any, cq: str, symbol: str,
                       pageParams: Any, searchSymbols: bool,
                       vulnClient: Any) -> SearchPage:
    """Fetch a search page.

    Requires a real ``ds.Search`` implementation; without one the Python
    port returns an empty :class:`SearchPage` so the route still renders.
    """
    if not hasattr(ds, "Search"):
        return SearchPage(PackageTabQuery=cq, Results=[],
                           SearchMode=searchModePackage)
    options = _internal.SearchOptions(
        MaxResults=getattr(pageParams, "limit", defaultSearchLimit),
        Offset=0,
        MaxResultCount=maxSearchOffset + getattr(pageParams, "limit", defaultSearchLimit),
        SearchSymbols=searchSymbols,
        SymbolFilter=symbol,
    )
    db_results = list(ds.Search(ctx, cq, options) or [])
    results = [newSearchResult(r, searchSymbols) for r in db_results]
    return SearchPage(
        PackageTabQuery=cq,
        Results=results,
        SearchMode=searchModePackage,
    )


__all__ = [
    "defaultSearchLimit",
    "maxSearchQueryLength",
    "maxSearchOffset",
    "maxSearchPageSize",
    "searchModePackage",
    "searchModeSymbol",
    "searchModeVuln",
    "symbolSearchFilter",
    "subResult",
    "SearchResult",
    "SearchPage",
    "rawSearchQuery",
    "rawSearchMode",
    "searchQueryAndFilters",
    "searchMode",
    "shouldDefaultToSymbolSearch",
    "isCapitalized",
    "symbolSynopsis",
    "packagePaths",
    "modulePaths",
    "elapsedTime",
    "newSearchResult",
    "searchRequestRedirectPath",
    "fetchSearchPage",
    "searchProxy",
    "dbSearch",
]
