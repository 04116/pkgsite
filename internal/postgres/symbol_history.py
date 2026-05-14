"""Python port of internal/postgres/symbol_history.go.

Reads the ``symbol_history`` and ``package_symbols`` tables. Depends on
``internal.SymbolHistory`` and ``internal.SymbolMeta`` types if they
are available; otherwise returns dicts.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional


def _new_symbol_history() -> Any:
    try:
        from internal import NewSymbolHistory
        return NewSymbolHistory()
    except (ImportError, AttributeError):
        return {"versions": {}}


def _add_symbol(sh: Any, name: str, parent: str, section: str, kind: str,
                synopsis: str, version: str, goos: str, goarch: str) -> None:
    if hasattr(sh, "AddSymbol"):
        try:
            from internal import SymbolMeta, BuildContext  # type: ignore
            meta = SymbolMeta(Name=name, ParentName=parent, Section=section,
                              Kind=kind, Synopsis=synopsis)
            bc = BuildContext(GOOS=goos, GOARCH=goarch)
            sh.AddSymbol(meta, version, bc)
            return
        except (ImportError, AttributeError, TypeError):
            pass
    sh.setdefault("versions", {}).setdefault(version, []).append({
        "name": name,
        "parent": parent,
        "section": section,
        "kind": kind,
        "synopsis": synopsis,
        "goos": goos,
        "goarch": goarch,
    })


_SYMBOL_HISTORY_SQL = """
SELECT
    s1.name AS symbol_name,
    s2.name AS parent_symbol_name,
    ps.section,
    ps.type,
    ps.synopsis,
    sh.since_version,
    sh.goos,
    sh.goarch
FROM symbol_history sh
JOIN package_symbols ps ON ps.id = sh.package_symbol_id
JOIN symbol_names s1 ON ps.symbol_name_id = s1.id
JOIN symbol_names s2 ON ps.parent_symbol_name_id = s2.id
JOIN paths p1 ON sh.package_path_id = p1.id
JOIN paths p2 ON sh.module_path_id = p2.id
WHERE p1.path = $1 AND p2.path = $2
"""


def _collect_symbols(row: Any, sh: Any) -> None:
    if hasattr(row, "scan"):
        vals = row.scan(str, str, str, str, str, str, str, str)
    else:
        vals = tuple(row)
    if not vals:
        return
    name, parent, section, kind, synopsis, since, goos, goarch = vals
    _add_symbol(sh, name, parent or "", section or "", kind or "",
                  synopsis or "", since or "", goos or "", goarch or "")


def GetSymbolHistoryFromTable(ctx: Any, ddb: Any, package_path: str,
                              module_path: str) -> Any:
    sh = _new_symbol_history()
    def _collect(row: Any) -> None:
        _collect_symbols(row, sh)
    ddb.RunQuery(ctx, _SYMBOL_HISTORY_SQL, _collect, package_path, module_path)
    return sh


def GetSymbolHistory(db: Any, ctx: Any, package_path: str, module_path: str) -> Any:
    inner = getattr(db, "db", db)
    return GetSymbolHistoryFromTable(ctx, inner, package_path, module_path)


def GetSymbolHistoryWithPackageSymbols(ctx: Any, ddb: Any, package_path: str,
                                          module_path: str) -> Any:
    """Compute history from package_symbols using ``symbol.IntroducedHistory``."""
    try:
        from internal.postgres.package_symbol import getPackageSymbols
        from internal.symbol import IntroducedHistory
    except ImportError:
        return _new_symbol_history()
    versions = getPackageSymbols(ctx, ddb, package_path, module_path)
    return IntroducedHistory(versions)


_SYMBOL_HISTORY_BC_SQL = """
SELECT s1.name AS symbol_name, sh.since_version
FROM symbol_history sh
JOIN package_symbols ps ON ps.id = sh.package_symbol_id
JOIN symbol_names s1 ON ps.symbol_name_id = s1.id
JOIN symbol_names s2 ON ps.parent_symbol_name_id = s2.id
JOIN paths p2 ON sh.module_path_id = p2.id
WHERE sh.package_path_id=$1 AND p2.path=$2 AND sh.goos=$3 AND sh.goarch=$4
"""


def GetSymbolHistoryForBuildContext(ctx: Any, ddb: Any, path_id: int,
                                       module_path: str, bc: Any) -> Dict[str, str]:
    goos = getattr(bc, "GOOS", "")
    goarch = getattr(bc, "GOARCH", "")
    try:
        from internal import BuildContextAll, BuildContextLinux
        if bc == BuildContextAll:
            goos = BuildContextLinux.GOOS
            goarch = BuildContextLinux.GOARCH
    except ImportError:
        pass
    out: Dict[str, str] = {}

    def _collect(row: Any) -> None:
        if hasattr(row, "scan"):
            name, version = row.scan(str, str)
        else:
            name, version = row[0], row[1]
        out[name] = version

    ddb.RunQuery(ctx, _SYMBOL_HISTORY_BC_SQL, _collect, path_id, module_path,
                  goos, goarch)
    return out


__all__ = [
    "GetSymbolHistory",
    "GetSymbolHistoryFromTable",
    "GetSymbolHistoryWithPackageSymbols",
    "GetSymbolHistoryForBuildContext",
]
