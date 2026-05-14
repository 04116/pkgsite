"""Python port of internal/postgres/search/content.go.

Provides ``Content``, the generated source-string mirror used by the
Go tooling for ``gen_query``. We replicate the layout 1:1 so callers
can compare and produce identical output.
"""
from __future__ import annotations

from internal.postgres.search.symbolsearch import SymbolQuery
from internal.postgres.search.type import (
    SearchTypeMultiWordExact,
    SearchTypePackageDotSymbol,
    SearchTypeSymbol,
)


def formatQuery(name: str, query: str) -> str:
    return f"const {name} = `{query}`"


Content = (
    "// Copyright 2021 The Go Authors. All rights reserved.\n"
    "// Use of this source code is governed by a BSD-style\n"
    "// license that can be found in the LICENSE file.\n\n"
    "// Code generated with go generate -run gen_query.go. DO NOT EDIT.\n\n"
    "package search\n\n"
    "// querySearchSymbol is used when the search query is only one word, with no dots.\n"
    "// In this case, the word must match a symbol name and ranking is completely\n"
    "// determined by the path_tokens.\n"
    f"{formatQuery('querySearchSymbol', SymbolQuery(SearchTypeSymbol))}\n\n"
    "// querySearchPackageDotSymbol is used when the search query is one element\n"
    "// containing a dot, where the first part is assumed to be the package name and\n"
    "// the second the symbol name. For example, \"sql.DB\" or \"sql.DB.Begin\".\n"
    f"{formatQuery('querySearchPackageDotSymbol', SymbolQuery(SearchTypePackageDotSymbol))}\n\n"
    "// querySearchMultiWordExact is used when the search query is multiple elements.\n"
    f"{formatQuery('querySearchMultiWordExact', SymbolQuery(SearchTypeMultiWordExact))}\n"
)


__all__ = ["Content", "formatQuery"]
