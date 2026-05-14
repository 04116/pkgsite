"""Python port of internal/postgres/package_symbol.go.

Fetches symbol metadata for a package from the database.
"""
from __future__ import annotations

import logging
from typing import Any, List, Optional, Tuple


_log = logging.getLogger("pkgsite.postgres.package_symbol")


_PACKAGE_SYMBOLS_BY_DOC_ID_SQL = (
    "SELECT s1.name AS symbol_name, s2.name AS parent_symbol_name, "
    "ps.section, ps.type, ps.synopsis "
    "FROM documentation_symbols ds "
    "JOIN package_symbols ps ON ps.id = ds.package_symbol_id "
    "JOIN symbol_names s1 ON ps.symbol_name_id = s1.id "
    "JOIN symbol_names s2 ON ps.parent_symbol_name_id = s2.id "
    "WHERE ds.documentation_id = $1 "
    "ORDER BY CASE WHEN ps.type='Type' THEN 0 ELSE 1 END, s1.name"
)


_PACKAGE_SYMBOLS_BY_PATH_SQL = (
    "SELECT s1.name AS symbol_name, s2.name AS parent_symbol_name, "
    "ps.section, ps.type, ps.synopsis, m.version, d.goos, d.goarch "
    "FROM documentation_symbols ds "
    "JOIN package_symbols ps ON ps.id = ds.package_symbol_id "
    "JOIN symbol_names s1 ON ps.symbol_name_id = s1.id "
    "JOIN symbol_names s2 ON ps.parent_symbol_name_id = s2.id "
    "JOIN documentation d ON d.id = ds.documentation_id "
    "JOIN units u ON u.id = d.unit_id "
    "JOIN modules m ON m.id = u.module_id "
    "JOIN paths p1 ON u.path_id = p1.id "
    "WHERE p1.path = $1 AND m.module_path = $2 "
    "AND NOT m.incompatible AND m.version_type = 'release' "
    "ORDER BY CASE WHEN ps.type='Type' THEN 0 ELSE 1 END, s1.name"
)


def _make_symbol(name: str, parent: str, section: str, kind: str,
                  synopsis: str, goos: str, goarch: str) -> Any:
    try:
        from internal import Symbol, SymbolMeta
        return Symbol(
            SymbolMeta=SymbolMeta(
                Name=name, ParentName=parent, Section=section,
                Kind=kind, Synopsis=synopsis,
            ),
            GOOS=goos, GOARCH=goarch,
        )
    except (ImportError, AttributeError, TypeError):
        return {
            "Name": name, "ParentName": parent, "Section": section,
            "Kind": kind, "Synopsis": synopsis,
            "GOOS": goos, "GOARCH": goarch,
            "Children": [],
        }


def GetSymbols(db: Any, ctx: Any, pkg_path: str, module_path: str, version: str,
                   bc: Any) -> Tuple[Optional[List[Any]], Optional[BaseException]]:
    """Fetch symbols for a package; returns ``(symbols, err)``."""
    try:
        get_uc = getattr(db, "getUnitContext", None) or getattr(db, "_get_unit_context", None)
        uc = get_uc(ctx, pkg_path, module_path, version, bc) if get_uc else None
    except BaseException as e:  # noqa: BLE001
        return None, e
    if uc is None:
        return None, KeyError("getUnitContext not available; database not ported")
    doc_id = getattr(uc, "docID", 0)
    if not doc_id:
        return None, KeyError("package has no documentation")
    inner = getattr(db, "db", db)
    rows: List[Any] = []

    def _collect(row: Any) -> None:
        if hasattr(row, "scan"):
            name, parent_name, section, kind, synopsis = row.scan(str, str, str, str, str)
        else:
            name, parent_name, section, kind, synopsis = row
        sym = _make_symbol(
            name, parent_name, section, kind, synopsis,
            getattr(getattr(uc, "bestBC", None), "GOOS", "") or "",
            getattr(getattr(uc, "bestBC", None), "GOARCH", "") or "",
        )
        rows.append(sym)

    try:
        inner.RunQuery(ctx, _PACKAGE_SYMBOLS_BY_DOC_ID_SQL, _collect, doc_id)
    except BaseException as e:  # noqa: BLE001
        return None, e
    if not rows:
        return None, KeyError("not found")
    return rows, None


def getPackageSymbols(ctx: Any, ddb: Any, package_path: str,
                       module_path: str) -> Tuple[Optional[Any], Optional[BaseException]]:
    try:
        from internal import NewSymbolHistory
        sh = NewSymbolHistory()
    except (ImportError, AttributeError):
        sh = {"Symbols": {}}

    def _collect(row: Any) -> None:
        if hasattr(row, "scan"):
            vals = row.scan(str, str, str, str, str, str, str, str)
        else:
            vals = tuple(row)
        if not vals or len(vals) < 8:
            return
        name, parent, section, kind, synopsis, version, goos, goarch = vals[:8]
        add = getattr(sh, "AddSymbol", None)
        meta = _make_symbol(name, parent, section, kind, synopsis, goos, goarch)
        if add is not None:
            try:
                from internal import SymbolMeta, BuildContext
                add(SymbolMeta(Name=name, ParentName=parent, Section=section, Kind=kind, Synopsis=synopsis),
                    version, BuildContext(GOOS=goos, GOARCH=goarch))
            except (ImportError, AttributeError, TypeError):
                pass
        else:
            sh.setdefault("Symbols", {}).setdefault(name, []).append(meta)

    try:
        ddb.RunQuery(ctx, _PACKAGE_SYMBOLS_BY_PATH_SQL, _collect, package_path, module_path)
    except BaseException as e:  # noqa: BLE001
        return None, e
    return sh, None


__all__ = ["GetSymbols", "getPackageSymbols"]
