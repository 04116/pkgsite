"""Python port of internal/frontend/paginate.go."""
from __future__ import annotations

import dataclasses
import logging
import urllib.parse
from typing import Any, List, Optional


_log = logging.getLogger("pkgsite.frontend.paginate")
defaultNumPagesToLink = 5


@dataclasses.dataclass
class _Pagination:
    baseURL: str = ""
    Limit: int = 0
    DefaultLimit: int = 0
    MaxLimit: int = 0
    ResultCount: int = 0
    TotalCount: int = 0
    Page: int = 1
    PrevPage: int = 0
    NextPage: int = 0
    Offset: int = 0
    Pages: List[int] = dataclasses.field(default_factory=list)
    Limits: List[int] = dataclasses.field(default_factory=list)

    def PageURL(self, page: int) -> str:
        return _replace_query(self.baseURL, {"page": str(page)})

    def URL(self, limit: int, mode: str, q: str) -> str:
        params = {}
        if limit:
            params["limit"] = str(limit)
        if mode:
            params["m"] = mode
        if q:
            params["q"] = q
        return _replace_query(self.baseURL, params)


pagination = _Pagination


@dataclasses.dataclass
class paginationParams:
    baseURL: str = ""
    page: int = 1
    limit: int = 0

    def offset(self) -> int:
        return offset(self.page, self.limit)


def newPagination(params: paginationParams, resultCount: int, totalCount: int,
                     default_limit: int = 25, max_limit: int = 100) -> _Pagination:
    return _Pagination(
        baseURL=params.baseURL,
        TotalCount=totalCount,
        ResultCount=resultCount,
        Offset=params.offset(),
        Limit=params.limit,
        DefaultLimit=default_limit,
        MaxLimit=max_limit,
        Page=params.page,
        PrevPage=prev(params.page),
        NextPage=next(params.page, params.limit, totalCount),
        Pages=pagesToLink(params.page,
                            numPages(params.limit, totalCount),
                            defaultNumPagesToLink),
    )


def newPaginationParams(request: Any, defaultLimit: int) -> paginationParams:
    base = ""
    try:
        base = str(request.url)
    except BaseException:
        pass
    try:
        qp = request.query_params
        page = _positive_param(qp.get("page", ""), 1)
        limit = _positive_param(qp.get("limit", ""), defaultLimit)
    except BaseException:
        page, limit = 1, defaultLimit
    return paginationParams(baseURL=base, page=page, limit=limit)


def _positive_param(value: str, default: int) -> int:
    if not value:
        return default
    try:
        v = int(value)
    except ValueError:
        _log.error("invalid pagination param %r", value)
        return default
    return v if v >= 1 else default


def _replace_query(url: str, new_params: dict) -> str:
    if not url:
        from urllib.parse import urlencode
        return "?" + urlencode(new_params)
    parsed = urllib.parse.urlparse(url)
    query = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    qd = dict(query)
    qd.update(new_params)
    return urllib.parse.urlunparse(parsed._replace(query=urllib.parse.urlencode(qd)))


def pagesToLink(page: int, total_pages: int, n: int) -> List[int]:
    pages: List[int] = []
    start = page - (n // 2)
    if (total_pages - start) < n:
        start = total_pages - n + 1
    if start < 1:
        start = 1
    i = start
    while (i < start + n) and (i <= total_pages):
        pages.append(i)
        i += 1
    return pages


def numPages(page_size: int, total_count: int) -> int:
    if page_size <= 0:
        return 0
    return (total_count + page_size - 1) // page_size


def offset(page: int, limit: int) -> int:
    if page <= 1:
        return 0
    return (page - 1) * limit


def prev(page: int) -> int:
    if page <= 1:
        return 0
    return page - 1


def next(page: int, limit: int, total_count: int) -> int:
    if page >= numPages(limit, total_count):
        return 0
    return page + 1


# Public functions matching the Go method signatures.
def PageURL(p: _Pagination, page: int) -> str:
    return p.PageURL(page)


def URL(p: _Pagination, limit: int, mode: str, q: str) -> str:
    return p.URL(limit, mode, q)


__all__ = [
    "_Pagination",
    "pagination",
    "paginationParams",
    "newPagination",
    "newPaginationParams",
    "pagesToLink",
    "numPages",
    "offset",
    "prev",
    "next",
    "PageURL",
    "URL",
    "defaultNumPagesToLink",
]
