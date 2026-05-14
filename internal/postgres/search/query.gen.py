"""Python port of internal/postgres/search/query.gen.go.

The Go file is generated; we mirror the resulting query strings so
Python callers can use the same constants.
"""
from __future__ import annotations

from internal.postgres.search.symbolsearch import SymbolQuery
from internal.postgres.search.type import (
    SearchTypeMultiWordExact,
    SearchTypePackageDotSymbol,
    SearchTypeSymbol,
)


querySearchSymbol = SymbolQuery(SearchTypeSymbol)
querySearchPackageDotSymbol = SymbolQuery(SearchTypePackageDotSymbol)
querySearchMultiWordExact = SymbolQuery(SearchTypeMultiWordExact)


__all__ = [
    "querySearchSymbol",
    "querySearchPackageDotSymbol",
    "querySearchMultiWordExact",
]
