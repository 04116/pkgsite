"""Python port of internal/postgres/search/symbolsearch.go."""
from __future__ import annotations

import re

from internal.postgres.search.type import (
    SearchType,
    SearchTypeMultiWordExact,
    SearchTypePackageDotSymbol,
    SearchTypeSymbol,
)


SymbolTextSearchConfiguration = "symbols"


_symbolCTE = """
    SELECT
        ssd.unit_id,
        ssd.package_symbol_id,
        ssd.symbol_name_id,
        ssd.goos,
        ssd.goarch,
        ssd.imported_by_count AS score
    FROM symbol_search_documents ssd
    WHERE %s
    ORDER BY
        score DESC,
        package_path
    LIMIT $2
"""

_filterSymbol = """
        lower(symbol_name) = lower($1)"""

_filterPackageDotSymbol = """
        lower(symbol_name) = lower($1)
        AND (
            ssd.uuid_package_name=%[1]s OR
            ssd.uuid_package_path=%[1]s
        )""".replace("%[1]s", "uuid_generate_v5(uuid_nil(), split_part($3, '.', 1))")


_baseQuery = """
WITH ssd AS (%s)
SELECT
    s.name AS symbol_name,
    sd.package_path,
    sd.module_path,
    sd.version,
    sd.name,
    sd.synopsis,
    sd.license_types,
    sd.commit_time,
    sd.imported_by_count,
    ssd.goos,
    ssd.goarch,
    ps.type AS symbol_kind,
    ps.synopsis AS symbol_synopsis
FROM ssd
INNER JOIN symbol_names s ON s.id=ssd.symbol_name_id
INNER JOIN search_documents sd ON sd.unit_id = ssd.unit_id
INNER JOIN package_symbols ps ON ps.id=ssd.package_symbol_id
ORDER BY score DESC;"""


_regexp_postgres_arg = re.compile(r"\$[0-9]+")


def processArg(arg: str) -> str:
    return _regexp_postgres_arg.sub(lambda m: f"replace({m.group(0)}, '_', '-')", arg)


def toTSQuery(arg: str) -> str:
    return f"to_tsquery('{SymbolTextSearchConfiguration}', quote_literal({processArg(arg)}))"


_multiwordCTE = (
    """
    SELECT
        ssd.unit_id,
        ssd.package_symbol_id,
        ssd.symbol_name_id,
        ssd.goos,
        ssd.goarch,
        (
            ts_rank(
                '{0.1, 0.2, 1.0, 1.0}',
                sd.tsv_path_tokens,
                %s
            ) * sd.ln_imported_by_count
        ) AS score
    FROM symbol_search_documents ssd
    INNER JOIN search_documents sd ON sd.package_path_id = ssd.package_path_id
    WHERE
        lower(symbol_name) = lower($1)
        AND sd.tsv_path_tokens @@ %s
    ORDER BY score DESC
    LIMIT $2
"""
    % (toTSQuery("$3"), toTSQuery("$3"))
)


def SymbolQuery(st: SearchType) -> str:
    if st == SearchTypeMultiWordExact:
        return _baseQuery % _multiwordCTE
    if st == SearchTypePackageDotSymbol:
        return _baseQuery % (_symbolCTE % _filterPackageDotSymbol)
    if st == SearchTypeSymbol:
        return _baseQuery % (_symbolCTE % _filterSymbol)
    return ""


__all__ = [
    "SymbolTextSearchConfiguration",
    "SymbolQuery",
    "toTSQuery",
    "processArg",
]
