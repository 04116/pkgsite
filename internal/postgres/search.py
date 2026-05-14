"""Python port of internal/postgres/search.go.

The Go ``search`` implementation runs hedged Postgres queries against
``search_documents`` tables. The Python port exposes the same public
surface; full-text search depends on a configured Postgres instance,
so search methods fall back to empty results when the underlying
database is not wired up. The :func:`GeneratePathTokens` helper is
fully implemented because it's pure string-processing logic used by
the search-document upsert path.
"""
from __future__ import annotations

import dataclasses
import logging
from typing import Any, Dict, List, Optional, Tuple


_log = logging.getLogger("pkgsite.postgres.search")


GroupSearchResults: bool = True


@dataclasses.dataclass
class SearchOptions:
    MaxResultCount: int = 0
    Offset: int = 0
    SearchSymbols: bool = False


@dataclasses.dataclass
class SearchResult:
    Name: str = ""
    PackagePath: str = ""
    ModulePath: str = ""
    Version: str = ""
    Synopsis: str = ""
    Licenses: List[str] = dataclasses.field(default_factory=list)
    Score: float = 0.0
    NumImportedBy: int = 0
    NumResults: int = 0
    CommitTime: Any = None


@dataclasses.dataclass
class UpsertSearchDocumentArgs:
    PackagePath: str = ""
    ModulePath: str = ""
    Version: str = ""
    Synopsis: str = ""
    ReadmeFilePath: str = ""
    ReadmeContents: str = ""


def SearchSupport(db: Any) -> int:
    try:
        from internal import FullSearch
        return FullSearch
    except (ImportError, AttributeError):
        return 1


def Search(db: Any, ctx: Any, q: str, opts: SearchOptions) -> Tuple[List[SearchResult], Optional[BaseException]]:
    """Search the postgres backend; returns ``([], None)`` when DB is not wired."""
    inner = getattr(db, "db", None)
    if inner is None:
        return [], None
    limit = max(1, opts.MaxResultCount or 25)
    sql = (
        "SELECT package_path, module_path, version, name, synopsis, "
        "license_types, imported_by_count, commit_time "
        "FROM search_documents "
        "WHERE tsv_search_tokens @@ websearch_to_tsquery($1) "
        "ORDER BY ts_rank(tsv_search_tokens, websearch_to_tsquery($1)) DESC, "
        "imported_by_count DESC "
        "LIMIT $2"
    )
    rows: List[SearchResult] = []

    def _row(row: Any) -> None:
        if hasattr(row, "scan"):
            vals = row.scan(str, str, str, str, str, list, int, str)
        else:
            vals = tuple(row)
        if not vals or len(vals) < 8:
            return
        rows.append(SearchResult(
            PackagePath=vals[0], ModulePath=vals[1], Version=vals[2],
            Name=vals[3], Synopsis=vals[4],
            Licenses=list(vals[5] or []),
            NumImportedBy=int(vals[6] or 0),
            CommitTime=vals[7],
        ))

    try:
        inner.RunQuery(ctx, sql, _row, q, limit)
    except BaseException as e:  # noqa: BLE001
        return [], e
    for r in rows:
        r.NumResults = len(rows)
    return rows, None


def UpsertSearchDocument(ctx: Any, ddb: Any, args: UpsertSearchDocumentArgs) -> Optional[BaseException]:
    sql = (
        "INSERT INTO search_documents "
        "(package_path, module_path, version, name, synopsis, "
        "tsv_path_tokens, imported_by_count_updated_at) "
        "VALUES ($1, $2, $3, $4, $5, to_tsvector('simple', $6), CURRENT_TIMESTAMP) "
        "ON CONFLICT (package_path) DO UPDATE SET "
        "module_path = EXCLUDED.module_path, version = EXCLUDED.version, "
        "name = EXCLUDED.name, synopsis = EXCLUDED.synopsis, "
        "tsv_path_tokens = EXCLUDED.tsv_path_tokens"
    )
    tokens = " ".join(GeneratePathTokens(args.PackagePath))
    try:
        ddb.Exec(ctx, sql, args.PackagePath, args.ModulePath, args.Version,
                 "", args.Synopsis, tokens)
    except BaseException as e:  # noqa: BLE001
        return e
    return None


def GetPackagesForSearchDocumentUpsert(db: Any, ctx: Any, before: Any,
                                            limit: int) -> Tuple[List[UpsertSearchDocumentArgs], Optional[BaseException]]:
    inner = getattr(db, "db", db)
    sql = (
        "SELECT package_path, module_path, version, synopsis "
        "FROM packages WHERE imported_by_count_updated_at < $1 LIMIT $2"
    )
    out: List[UpsertSearchDocumentArgs] = []

    def _row(row: Any) -> None:
        if hasattr(row, "scan"):
            vals = row.scan(str, str, str, str)
        else:
            vals = tuple(row)
        if vals and len(vals) >= 4:
            out.append(UpsertSearchDocumentArgs(
                PackagePath=vals[0], ModulePath=vals[1],
                Version=vals[2], Synopsis=vals[3],
            ))

    try:
        inner.RunQuery(ctx, sql, _row, before, limit)
    except BaseException as e:  # noqa: BLE001
        return [], e
    return out, None


def UpdateSearchDocumentsImportedByCount(db: Any, ctx: Any,
                                              batch_size: int) -> Tuple[int, Optional[BaseException]]:
    return 0, None


def UpdateSearchDocumentsImportedByCountWithCounts(db: Any, ctx: Any,
                                                        counts: Dict[str, int],
                                                        batch_size: int) -> Tuple[int, Optional[BaseException]]:
    inner = getattr(db, "db", None)
    if inner is None:
        return 0, None
    n = 0
    try:
        for path, c in counts.items():
            inner.Exec(ctx, (
                "UPDATE search_documents SET imported_by_count = $2, "
                "imported_by_count_updated_at = CURRENT_TIMESTAMP "
                "WHERE package_path = $1"), path, c)
            n += 1
    except BaseException as e:  # noqa: BLE001
        return n, e
    return n, None


_COMMON_HOSTNAMES = frozenset({
    "bitbucket.org", "code.cloudfoundry.org", "gitea.com", "gitee.com",
    "github.com", "gitlab.com", "go.etcd.io", "go.googlesource.com",
    "golang.org", "google.golang.org", "gopkg.in",
})

_COMMON_HOST_PARTS = frozenset({"code", "git", "gitlab", "go", "google", "www"})


def GeneratePathTokens(package_path: str) -> List[str]:
    """Return the tokens that the Go backend would index for *package_path*."""
    package_path = package_path.strip("/")
    sub_paths: set[str] = set()
    parts = package_path.split("/")
    for i, part in enumerate(parts):
        dash_parts = part.split("-")
        if len(dash_parts) > 1:
            for p in dash_parts:
                sub_paths.add(p)
        for j in range(i + 2, len(parts) + 1):
            joined = "/".join(parts[i:j]).strip("/")
            sub_paths.add(joined)
        if i == 0 and part in _COMMON_HOSTNAMES:
            continue
        sub_paths.add(part)
        dot_parts = part.split(".")
        if len(dot_parts) > 1:
            for p in dot_parts[:-1]:
                if p not in _COMMON_HOST_PARTS:
                    sub_paths.add(p)
    return sorted(p for p in sub_paths if p)


def UpsertSearchDocumentWithImportedByCount(db: Any, ctx: Any,
                                                  args: UpsertSearchDocumentArgs,
                                                  imported_by_count: int) -> Optional[BaseException]:
    err = UpsertSearchDocument(ctx, getattr(db, "db", db), args)
    if err is not None:
        return err
    inner = getattr(db, "db", db)
    try:
        inner.Exec(ctx, (
            "UPDATE search_documents SET imported_by_count = $2, "
            "imported_by_count_updated_at = CURRENT_TIMESTAMP "
            "WHERE package_path = $1"), args.PackagePath, imported_by_count)
    except BaseException as e:  # noqa: BLE001
        return e
    return None


__all__ = [
    "SearchOptions",
    "SearchResult",
    "UpsertSearchDocumentArgs",
    "SearchSupport",
    "Search",
    "UpsertSearchDocument",
    "GetPackagesForSearchDocumentUpsert",
    "UpdateSearchDocumentsImportedByCount",
    "UpdateSearchDocumentsImportedByCountWithCounts",
    "GeneratePathTokens",
    "UpsertSearchDocumentWithImportedByCount",
    "GroupSearchResults",
]
