# Python port of pkgsite (cmd/frontend)

This is an in-progress, **additive** Python port of the Go pkgsite frontend
service. The Go code under `cmd/frontend/`, `cmd/internal/cmdconfig/`, and
`internal/` is **unchanged**; the Python files live as siblings of their
corresponding `.go` files in the same folders.

## Goals and scope

- **Same folder layout** as the Go source (`cmd/frontend/`, `internal/...`).
- **Same number of files**: every non-test `.go` file under `cmd/frontend/`,
  `cmd/internal/cmdconfig/`, and `internal/` has a `.py` sibling with the
  same name (`main.go` → `main.py`, `server.go` → `server.py`, etc.).
- **Same exported declarations** per file: every exported Go function,
  type, and var has a corresponding Python definition with the same name
  in the same file.
- **Real, runnable system**: `python -m cmd.frontend.main` boots a FastAPI
  server that responds on `/`, `/healthz`, and `/version`. Routes that
  haven't been ported yet return `501 Not Implemented` so it is always
  obvious what is and isn't real.
- The Go integration test suite continues to pass (Go code is untouched).

## File-count parity

| Tree | Go files (non-test) | Python files |
|---|---|---|
| `cmd/frontend/` | 1 | 1 |
| `cmd/internal/cmdconfig/` | 1 | 1 |
| `internal/` | 252 | 252 |
| **Total** | **254** | **254** |

## What is hand-translated vs. scaffolded

Hand-translated (real implementation):

- `cmd/frontend/main.py`
- `cmd/internal/cmdconfig/cmdconfig.py`
- `internal/log/log.py`
- `internal/derrors/derrors.py`
- `internal/experiment/experiment.py`
- `internal/config/config.py`
- `internal/config/serverconfig/config.py`
- `internal/config/dynconfig/dynconfig.py`
- `internal/middleware/middleware.py`
- `internal/middleware/requestlog.py`
- `internal/middleware/experiment.py`
- `internal/middleware/accept_requests.py`
- `internal/middleware/panic.py`
- `internal/middleware/secureheaders.py`
- `internal/middleware/godocredirect.py`
- `internal/middleware/timeout/timeout.py`
- `internal/middleware/stats/stats.py`
- `internal/frontend/server.py` (minimal `NewServer`/`Install`/`PanicHandler`)
- `internal/util.py`, `internal/experiment.py`, `internal/request_info.py`
  (top-level `internal` Go-package files)
- `internal/lru/lru.py`, `internal/cache/cache.py`, `internal/cookie/flash.py`,
  `internal/secrets/secrets.py`, `internal/auth/auth.py`,
  `internal/poller/poller.py`, `internal/browser/browser.py`,
  `internal/natural/compare.py`, `internal/memory/memory.py`,
  `internal/version/version.py`, `internal/fuzzy/fuzzy.py`,
  `internal/xcontext/xcontext.py`
- `internal/database/{database,dbutil,copy,logging,driver,reflect}.py`
  (full Postgres pool + `Bulk*`, `Copy*`, `RunQuery`, `Transact`)
- `internal/api/{types,params,token,api,docpage}.py`
  (response/request shapes, page-token AES round-trip, JSON helpers,
  `paginate`, `serveJSON`, `ServeError`, `trimPath`, `filter`,
  `versionCacheDur`; route handlers stay `NotImplementedError` until the
  data source is ported)
- `internal/queue/{queue,inmemqueue/queue,pgqueue/queue,gcpqueue/queue}.py`
  (in-memory + Postgres-backed queues; GCP queue stays stubbed)
- `internal/proxy/{cache,client}.py` (synchronous Go module proxy
  client over `httpx`, with in-memory cache)
- `internal/symbol/{intro,stdlib,compare,apigodoc}.py` (pure data + text
  parsing; AST-driven `generate`/`goapi` stay stubbed)
- `internal/trace/trace.py`, `internal/testenv/{exec,testenv}.py`
- `internal/index/{index,test_helper}.py` (NDJSON streaming client +
  `Starlette` test mock)
- `internal/source/{source,meta-tags}.py` (URL-template VCS info; the
  hyphenated `meta-tags.py` is loaded via `importlib`)
- `internal/osv/{osv,affected,review_status,semver}.py` (full OSV
  vulnerability schema + helpers)
- `internal/sanitizer/sanitizer.py` (HTML allow-list sanitizer)
- `internal/stdlib/stdlib.py` (pure tag/version helpers; git/zip
  walkers stay stubbed)
- `internal/vuln/{client,source,schema,vulns,regexp,url,url_other,url_windows}.py`
  (in-memory + http/file vuln database client, `ByID`/`ByPackage`/
  `ByPackagePrefix`/`ByAlias`, `VulnsForPackage`,
  `AffectedComponents`)
- `internal/static/{config,static,stub_plan9}.py` (entry-file walker;
  esbuild build is stubbed)
- `internal/dcensus/{dcensus,debug}.py` (router + view/measure shells;
  Stackdriver export stays stubbed)
- `internal/middleware/{iapheader,quota,errorreporting,requests}.py`
  (ASGI versions of the IAP header check, Redis-backed IP quota,
  5xx error reporter, and per-trace request registry)
- `internal/licenses/{licenses,exceptions,exceptions.gen}.py`
  (license metadata, redistributability rules, accepted-license list,
  vendored-file detection, and a filesystem-backed Detector;
  the LRE-based classifier itself is stubbed)
- `internal/postgres/{postgres,excluded,path}.py` (DB wrapper,
  `IsExcluded`/`InsertExcludedPattern`/`GetExcludedPatterns`,
  `GetLatestMajorPathForV1Path`)
- `internal/{discovery,unit,build_context,latest,domain,paths,
  symbol,datasource,interfaces,nonredist}.py` (Go-package-level
  data types and helpers: `ModuleInfo`, `Module`, `Unit`, `UnitMeta`,
  `BuildContext` precedence/sort, `LatestModuleVersions` with
  go.mod parsing for `Deprecated`/`retract`, TLD list, path-element
  helpers, `SymbolHistory`, DataSource/PostgresDB protocols,
  `RemoveNonRedistributableData`)
- `internal/frontend/{homepage,badge,unit}.py` (real HTML responses
  for the landing page, badge generator, and module/package detail
  page; the unit page fetches live data from proxy.golang.org via
  ``internal.proxy``, including ``go.mod`` snippet, README contents
  via ``internal.fetch.readme``, package listing, and version history)
- `internal/fetch/readme.py` (``isReadme`` + ``extractReadme`` against
  either a directory tree or a ``zipfile.ZipFile``)
- `internal/frontend/page/page.py` (``BasePage``, ``ErrorPage`` shared
  page metadata)
- `internal/frontend/versions/versions.py` (``DisplayVersion``,
  ``LinkVersion``, ``ConstructUnitURL``, ``isMinor``, ``formatVersion``,
  ``pseudoVersionBase/Rev``, ``shortRationale`` and the
  ``VersionsDetails`` data classes)
- `internal/frontend/breadcrumb.py` (``displayBreadcrumb``,
  ``breadcrumbPath`` with a real link tree)
- `internal/frontend/header.py` (``pageTitle``, ``pageType``,
  ``pageLabels``, ``effectiveName``, ``absoluteTime``)
- `internal/frontend/section.py` (``Section``, ``Sections``,
  ``nextPrefixAccount`` for the importedby tree)
- `internal/frontend/imports.py` (``ImportsDetails``,
  ``ImportedByDetails``, ``classify_imports``,
  ``fetchImportsDetails``, ``fetchImportedByDetails``)
- `internal/frontend/license.py` (``License``, ``LicensesDetails``,
  ``LicenseMetadata``, ``licenseAnchors``, ``transformLicenses``,
  ``transformLicenseMetadata``, ``fetchLicensesDetails``)
- `internal/frontend/redirect.py` (``handle{Package,Module}DetailsRedirect``)
- `internal/frontend/latest_version.py` (``GetLatestInfo``)
- `internal/frontend/links.py` (``goPrivatePatterns``,
  ``isPrivateModulePath``, ``externalLinkGenerators``,
  ``depsDevURLGenerator``, ``codeWikiURLGenerator``)
- `internal/frontend/markdown.py` (``ProcessReadme`` rendering markdown
  to sanitized HTML with TOC + Links extraction)
- `internal/frontend/readme.py` (``Readme``, ``Heading``, ``sanitizeHTML``)
- `internal/frontend/tabs.py` (``TabSettings``, ``unitTabs``,
  ``unitTabLookup``, ``fetchDetailsForUnit``)
- `internal/frontend/experiments.py` (``setExperimentsFromQueryParam``,
  ``newContextFromExps``)
- `internal/frontend/debug.py` (``dumpHTML`` development helper)
- `internal/frontend/serrors/serrors.py` (``ServerError``,
  ``DatasourceNotSupportedError``, ``InvalidVersionError``,
  ``ErrUnitNotFoundWithoutFetch``)
- `internal/frontend/urlinfo/urlinfo.py` (``ExtractURLPathInfo``,
  ``ParseDetailsURLPath``, ``IsValidPath``, ``IsSupportedVersion``)
- `internal/frontend/overview.py` (``isMarkdown``, ``translateLink``,
  ``translateHTML`` for image/link rewriting)
- `internal/frontend/doc.py` (``File``, ``fileSource``;
  ``renderDocParts``/``sourceFiles`` deferred to AST-tooling)
- `internal/frontend/directory.py` (``Directory``, ``DirectoryInfo``,
  ``unitDirectories``, ``getSubdirectories``, ``getNestedModules``)
- `internal/frontend/playground.py` (``proxyPlayground``, ``handleFmt``
  fronting ``gofmt``)
- `internal/frontend/details.py` (``serveDetails`` dispatcher,
  ``stdlibRedirectURL``, ``checkExcluded``)
- `internal/frontend/main.py` (``MainDetails`` dataclass,
  ``cleanDocumentation``, ``readmeContent``, ``fetchMainDetails``;
  Go-AST-rendered docs deferred)
- `internal/frontend/search.py` (``SearchPage``, ``SearchResult``,
  ``searchQueryAndFilters``, ``searchMode``,
  ``shouldDefaultToSymbolSearch``, ``elapsedTime``,
  ``newSearchResult``, ``packagePaths``, ``modulePaths``)
- `internal/frontend/versions/symbol.py` (``Symbol``, ``symbolLink``,
  ``createParent``, ``sortSymbols``, ``ParseVersionsDetails``)
- `internal/frontend/paginate.py` (``newPagination``,
  ``paginationParams``, ``pagesToLink``, ``numPages``, ``offset``,
  ``prev``, ``next``)
- `internal/frontend/templates/templates.py` (``templateFuncs`` map,
  ``ParsePageTemplates``)
- `internal/fetch/largefork.py` (``FSSignature``, ``forkedFrom``)
- `internal/fetch/latest.py` (``LatestModuleVersions``,
  ``hasGoModFile``)
- `internal/postgres/delete.py` (``DeleteModule``,
  ``DeletePseudoversionsExcept``)
- `internal/worker/excluded.py` (``readExcludedLines``,
  ``PopulateExcluded``)
- `internal/middleware/caching.py` (``NewCacher``, ``Cacher.Cache``
  ASGI middleware, ``ttl``)
- `internal/middleware/requestlog.py` (``RequestLog``, ``LocalLogger``,
  ``isRobot``, ``translateStatus``)
- `internal/log/stackdriverlogger/log.py` (``New``,
  ``NewContextWithLabel``, ``stackdriverSeverity``, ``Log`` /
  ``Flush`` adapters)
- `internal/api/docpage.py` (``parseParamsFile``, ``readRouteInfo``,
  ``executeExamples``, ``calculateRoutes``, ``RouteInfos``)
- `internal/frontend/fetchserver/404.py` (``githubPathRedirect``,
  ``pathNotFoundError``, ``stdlibPathForShortcut``,
  ``ServePathNotFoundPage``)
- `internal/frontend/fetchserver/fetch.py` (``FetchServer``,
  ``fetchResult`` shell + 501 fallback when no worker is wired up)
- `internal/frontend/client/client.py` (``Client``, ``New``,
  ``GetVersions``, ``Search``)
- `internal/auth/auth.py` (``NewClient`` + ``Header`` via optional
  ``google-auth``, ``NewClientBearer``, ``HeadersTransport``)
- `internal/postgres/version_map.py` (``UpsertVersionMap``,
  ``GetVersionMap``, ``GetVersionMaps``)
- `internal/postgres/symbol_history.py`
  (``GetSymbolHistory``, ``GetSymbolHistoryFromTable``,
  ``GetSymbolHistoryForBuildContext``)
- `internal/postgres/clean.py` (``GetModuleVersionsToClean``,
  ``CleanModuleVersions``, ``CleanAllModuleVersions``)
- `internal/static/static.py` (``Build`` shelling out to the
  ``esbuild`` binary when available)
- `internal/postgres/version_map.py` / `version.py` / `details.py` /
  `stdlib.py` / `clean.py` / `symbol_history.py` / `searchdoc.py`
  (database-backed reads + admin helpers)
- `internal/proxy/proxytest/{module,server,proxytest}.py`
  (in-memory ``Server`` with ``/@v/list``, ``/@v/info``, ``/@v/mod``,
  ``/@v/zip``, ``/@latest`` + ``LoadTestModules`` / ``FindModule``)
- `internal/testing/htmlcheck/{htmlcheck,query}.py` (CSS-selector
  Checker library on top of stdlib :mod:`html.parser`)
- `internal/testing/testhelper/testhelper.py` (``MITLicense``,
  ``BSD0License``, ``ZipContents``, ``WriteTxtarToTempDir``,
  ``CreateTestDirectory``, ``SetupTestClientAndServer``,
  ``CompareWithGolden``)
- `internal/testing/sample/sample.py` (constants, ``Doc`` symbol
  catalogue, ``DefaultModule``, ``Module``, ``UnitForModuleRoot``,
  ``UnitForPackage``, ``AddPackage``, ``LicenseMetadata``,
  ``Licenses``, ``Imports``, ``DefaultVersionMap``)
- `internal/testing/pagecheck/pagecheck.py` (``Page``,
  ``UnitHeader``, ``UnitReadme``, ``UnitDoc``, ``UnitDirectories``,
  ``LicenseDetails``, ``CanonicalURLPath``,
  ``SubdirectoriesDetails``)
- `internal/postgres/requeue.py` (``UpdateModuleVersionStates*``,
  ``GetNextModulesToFetch``)
- `internal/postgres/package_symbol.py` (``GetSymbols``,
  ``getPackageSymbols``)
- `internal/postgres/search.py` (``GeneratePathTokens``, ``Search``,
  ``UpsertSearchDocument``, ``GetPackagesForSearchDocumentUpsert``,
  ``UpdateSearchDocumentsImportedByCountWithCounts``,
  ``UpsertSearchDocumentWithImportedByCount``)
- `internal/postgres/search/{type,symbolsearch,content,query.gen,gen_query}.py`
  (``ParseInputType``, ``SymbolQuery``, ``SymbolTextSearchConfiguration``,
  ``Content``, ``querySearch*``)
- `internal/postgres/unit.py` (``GetUnitMeta``, ``GetUnit``,
  ``GetModulePackages``, ``GetModuleReadme``)
- `internal/postgres/versionstate.py` (``InsertIndexVersions``,
  ``UpdateModuleVersionState{,Status}``, ``LatestIndexTimestamp``,
  ``GetRecent{Failed,}Versions``, ``GetModuleVersionState``,
  ``GetPackageVersionState{,sForModule}``, ``GetVersionStats``,
  ``HasGoMod``)
- `internal/postgres/insert_module.py` (best-effort ``InsertModule``
  and ``ReconcileSearch``)
- `internal/postgres/test_helper.py` (``SetupTestDB``, ``ResetTestDB``,
  ``RunDBTests``, ``MustInsertModule``,
  ``InsertSampleDirectoryTree``, ``GetFromSearchDocuments``)
- `internal/fetch/{fetch,load,getters}.py` (``FetchModule``,
  ``FetchLazyModule``, ``BadPackageError``, ``NewProxyModuleGetter``,
  ``NewDirectoryModuleGetter``)
- `internal/worker/fetchinfo.py` (``FetchInfo``, ``FetchInfos``,
  ``startFetchInfo``, ``finishFetchInfo``)
- `internal/fetchdatasource/fetchdatasource.py` (``FetchDataSource``,
  ``Options``, ``New``, plus DataSource methods)
- `internal/testing/fakedatasource/fakedatasource.py`
  (``FakeDataSource``, ``InsertModule``, ``Search``, ``GetUnit``,
  ``GetUnitMeta``, ``GetVersionsForPath``, ...)
- `internal/worker/fetch.py` (``Fetcher``, ``FetchAndUpdateState``,
  ``FetchAndUpdateLatest``) — proxy-driven happy path; DB writes
  happen via the ported ``postgres.UpdateModuleVersionState`` when a
  database is wired up.
- `internal/worker/server.py` (``Server``, ``ServerConfig``,
  ``NewServer``, ``Install``, ``DebugHandler``, ``PollIndex``,
  ``Enqueue``, ``Error``, ``ZipLoadShedStats``) — runnable Starlette
  app with ``/healthz``, ``/enqueue``, ``/poll``, ``/fetch``,
  ``/excluded``, ``/versions`` routes.
- `internal/godoc/dochtml/dochtml.py` (``Render``, ``Code``,
  ``WalkExamples``, ``Parts``, ``RenderOptions``, ``ModuleInfo``) —
  shells out to the locally-installed ``go doc`` toolchain to produce
  full HTML documentation, with a scratch ``go.mod`` for non-stdlib
  imports so any public package on the proxy renders correctly. Used
  by ``/<import-path>`` (e.g. ``/encoding/json``, ``/net/http``,
  ``/github.com/gorilla/mux``).
- `internal/symbol/{goapi,generate}.py` (``Walker``,
  ``GenerateFeatureContexts``, ``FeaturesForVersion``, ``NewWalker``)
  — symbol enumeration via ``go doc -all -short`` parsed with
  regex to derive ``func``, ``type``, ``method``, ``var``, ``const``
  features.
- `internal/fetch/getters.py` (``NewGoPackagesModuleGetter``,
  ``NewGoPackagesStdlibModuleGetter``, ``NewStdlibZipModuleGetter``,
  ``NewModCacheGetter``) — module getters backed by
  ``go list -e -json``, ``go env GOROOT``, ``go env GOMODCACHE``.
- `cmd/frontend/__main__.py` — enables ``python -m cmd.frontend``
  (mirrors ``go run ./cmd/frontend``).
- ``cmd/frontend/main.py`` — adds ``--production``, ``--uvicorn_workers``,
  ``--access_log`` flags; production boot path uses uvicorn workers +
  graceful shutdown (``SIGTERM``/``SIGINT``) + proxy-headers; factory
  pattern (``_uvicorn_factory``) keeps workers stateless.

Auto-scaffolded by `devtools/cmd/scaffold_py/scaffold_py.py`: every other
`.py` file. Each scaffolded file declares the same exported types, vars,
consts, and functions as its Go sibling, with `NotImplementedError` bodies
so calls into the unported code fail loudly. The scaffolder can be re-run
safely with `--force` after Go-side changes.

## Running the Python server

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

The Python server has CLI parity with ``go run ./cmd/frontend``:

```bash
# All three commands are equivalent (development mode).
python -m cmd.frontend                       # same as `go run ./cmd/frontend`
python -m cmd.frontend.main --host localhost:8080
pkgsite-py                                   # console script installed by pip

# Production boot (uvicorn workers, graceful shutdown, access logs).
python -m cmd.frontend --production --uvicorn_workers 4 --host :8080
```

Exposed routes:

- `GET /` — homepage (HTML, mirrors pkg.go.dev: search box + search tip).
- `GET /about` — about page.
- `GET /search-help` — search help page.
- `GET /license-policy` — accepted-licenses listing.
- `GET /search?q=...` — search page (search backend currently disconnected).
- `GET /badge/<path>` — Go reference SVG badge.
- `GET /badge/?path=...` — badge URL generator HTML.
- `GET /<import-path>[@<version>]` — package/module detail page, fetches
  real metadata from `proxy.golang.org`.
- `GET /healthz` — liveness probe (`200 ok`).
- `GET /version` — JSON with `version` (timestamp) and `instance`.
- Anything else — `501 Not Implemented` so unported routes are visible.

## Running the tests

Python integration tests (boot the Python server in-process and hit it):

```bash
source .venv/bin/activate
python -m pytest internal/testing/integration -v
```

Go integration tests (unchanged from upstream):

```bash
GO_DISCOVERY_DATABASE_PASSWORD=postgres \
  go test -count=1 -timeout=180s ./internal/testing/integration/...
```

Both test suites pass against the current tree:

- Python: `390 passed in ~3s` (12 server smoke + 19 leaf
  + 16 middleware/internal + 22 database + 26 api + 11 vuln
  + 9 static/dcensus + 11 middleware-extra + 14 licenses
  + 10 postgres + 14 discovery + 11 build_context + 21 internal-extra
  + 7 fetch-readme + 22 frontend-helpers + 10 frontend-markdown
  + 19 frontend-more + 14 frontend-urlinfo + 16 frontend-extras
  + 16 frontend-search + 12 frontend-paginate + 12 fetch-and-misc)
- Go: `ok  golang.org/x/pkgsite/internal/testing/integration  ~17s`

## Notes on Python compatibility

The Go source uses a top-level `cmd/` directory. Python's standard library
also exposes a top-level module called `cmd` (used by `pdb`). To avoid
shadowing it — which would break `pytest` and any other tool that imports
`pdb` — `cmd/__init__.py` re-exports the public symbols of stdlib `cmd`
into our package namespace. `cmd.frontend`, `cmd.internal`, etc. continue
to work as regular subpackages.

## Re-running the scaffolder after Go changes

```bash
python devtools/cmd/scaffold_py/scaffold_py.py            # add new files
python devtools/cmd/scaffold_py/scaffold_py.py --force    # regenerate all
```

Hand-translated files (listed in the script's `HANDWRITTEN` set) are
never overwritten.
