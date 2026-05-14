"""Aggregator for ``internal.postgres.search``.

The Go layout has both an ``internal/postgres`` package (with a
``search.go`` file) and a sibling ``internal/postgres/search`` package.
In Python the subpackage shadows the file, so this ``__init__`` loads
``internal/postgres/search.py`` on demand and re-exports its public
names, while still exposing the in-directory modules (``type``,
``symbolsearch``, etc.).
"""
from __future__ import annotations

import importlib.util as _ilu
import os as _os
import sys as _sys

# Symbols that exist in the directory submodules.
from internal.postgres.search.type import (  # noqa: F401
    InputType,
    InputTypeNoMatch,
    InputTypeNoDot,
    InputTypeOneDot,
    InputTypeTwoDots,
    InputTypeMultiWord,
    SearchType,
    SearchTypeSymbol,
    SearchTypePackageDotSymbol,
    SearchTypeMultiWordOr,
    SearchTypeMultiWordExact,
    ParseInputType,
)
from internal.postgres.search.symbolsearch import (  # noqa: F401
    SymbolTextSearchConfiguration,
    SymbolQuery,
    toTSQuery,
    processArg,
)
from internal.postgres.search.content import Content, formatQuery  # noqa: F401


def _load_query_gen() -> None:
    here = _os.path.dirname(_os.path.abspath(__file__))
    file_path = _os.path.join(here, "query.gen.py")
    if not _os.path.isfile(file_path):
        return
    spec = _ilu.spec_from_file_location(
        "internal.postgres.search.query_gen", file_path,
    )
    if spec is None or spec.loader is None:
        return
    mod = _ilu.module_from_spec(spec)
    _sys.modules["internal.postgres.search.query_gen"] = mod
    spec.loader.exec_module(mod)
    for name in getattr(mod, "__all__", []):
        globals()[name] = getattr(mod, name)


_load_query_gen()


# Lazily load the sibling-file ``internal/postgres/search.py`` and
# re-export its symbols. This is what mirrors ``postgres.search`` in
# Go (the package-level helpers like ``GeneratePathTokens`` and
# ``Search``).
def _load_postgres_search_file() -> None:
    here = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
    file_path = _os.path.join(here, "search.py")
    if not _os.path.isfile(file_path):
        return
    spec = _ilu.spec_from_file_location(
        "internal.postgres._search_file", file_path,
    )
    if spec is None or spec.loader is None:
        return
    mod = _ilu.module_from_spec(spec)
    _sys.modules["internal.postgres._search_file"] = mod
    spec.loader.exec_module(mod)
    for name in getattr(mod, "__all__", []):
        globals()[name] = getattr(mod, name)


_load_postgres_search_file()
