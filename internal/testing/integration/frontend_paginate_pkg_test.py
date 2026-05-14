"""Happy-path tests for internal/frontend/paginate.py."""
from __future__ import annotations

from internal.frontend.paginate import (
    _Pagination,
    newPagination,
    next,
    numPages,
    offset,
    pagesToLink,
    paginationParams,
    prev,
)


def test_offset_returns_zero_for_first_page():
    assert offset(1, 25) == 0


def test_offset_grows_with_page_index_at_fixed_limit():
    assert offset(2, 25) == 25
    assert offset(3, 25) == 50


def test_prev_returns_zero_on_first_page_and_decrements_otherwise():
    assert prev(1) == 0 and prev(0) == 0
    assert prev(5) == 4


def test_next_returns_zero_when_on_or_past_last_page():
    assert next(4, 25, 100) == 0


def test_next_returns_following_page_when_more_pages_exist():
    assert next(2, 25, 100) == 3


def test_numPages_rounds_total_count_up_to_full_pages():
    assert numPages(25, 50) == 2
    assert numPages(25, 51) == 3


def test_pagesToLink_returns_centered_range_around_current_page():
    assert pagesToLink(5, 10, 5) == [3, 4, 5, 6, 7]


def test_pagesToLink_starts_at_one_when_near_beginning():
    assert pagesToLink(1, 10, 5) == [1, 2, 3, 4, 5]


def test_pagesToLink_caps_at_total_pages_near_end():
    assert pagesToLink(10, 10, 5) == [6, 7, 8, 9, 10]


def test_paginationParams_offset_uses_page_and_limit():
    p = paginationParams(page=3, limit=10)
    assert p.offset() == 20


def test_newPagination_computes_navigation_metadata():
    p = newPagination(paginationParams(baseURL="/search?q=foo", page=2, limit=25),
                        resultCount=25, totalCount=200)
    assert p.PrevPage == 1 and p.NextPage == 3
    assert p.Pages == [1, 2, 3, 4, 5]
    assert "page=3" in p.PageURL(3)


def test_pagination_URL_serializes_limit_mode_and_query():
    p = _Pagination(baseURL="/search?q=foo")
    url = p.URL(50, "symbol", "bar")
    assert "limit=50" in url and "m=symbol" in url and "q=bar" in url
