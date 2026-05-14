"""Python port of internal/frontend/unit.go.

Renders the package/module detail page (``/<modulepath>[@<version>]``).
The Go service serves dozens of tabs from postgres; the Python port
falls back to the public Go module proxy (``proxy.golang.org``) via
:mod:`internal.proxy` so the page shows real data even without a
populated database.
"""
from __future__ import annotations

import dataclasses
import datetime
import html
from typing import Any, Dict, List, Optional, Tuple

from starlette.responses import HTMLResponse, PlainTextResponse, Response


@dataclasses.dataclass
class UnitPage:
    Title: str = ""
    ModulePath: str = ""
    Version: str = ""
    Path: str = ""
    Synopsis: str = ""
    CommitTime: Optional[datetime.datetime] = None
    GoModSnippet: str = ""
    ReadmeFilepath: str = ""
    ReadmeContents: str = ""
    Packages: List[str] = dataclasses.field(default_factory=list)
    Versions: List[str] = dataclasses.field(default_factory=list)
    DocBody: str = ""
    DocOutline: str = ""
    Error: str = ""


def _parse_path(raw: str) -> Tuple[str, str]:
    """Split a ``/<path>[@<version>]`` URL into (path, version).

    Mirrors the behaviour of the Go frontend's path parser for the common
    case; pseudo-versions and ``latest`` are honoured by callers. Falls
    back to :func:`internal.frontend.urlinfo.ExtractURLPathInfo` for
    canonical "@version" parsing.
    """
    try:
        from internal.frontend.urlinfo import ExtractURLPathInfo
        info = ExtractURLPathInfo("/" + raw.lstrip("/"))
        return info.FullPath, info.RequestedVersion if info.RequestedVersion != "latest" else ""
    except BaseException:
        raw = raw.lstrip("/")
        if "@" in raw:
            path, _, version = raw.partition("@")
        else:
            path, version = raw, ""
        return path, version


def _render_unit_page(p: UnitPage) -> str:
    versions_html = ""
    if p.Versions:
        items = "".join(f"<li>{html.escape(v)}</li>" for v in p.Versions[:30])
        versions_html = f"<section><h2>Versions</h2><ul>{items}</ul></section>"
    gomod_html = ""
    if p.GoModSnippet:
        gomod_html = (
            "<section><h2>go.mod</h2><pre>"
            + html.escape(p.GoModSnippet) + "</pre></section>"
        )
    readme_html = ""
    if p.ReadmeContents:
        try:
            from internal.frontend.markdown import processReadme as _proc
            from internal.frontend.readme import Heading as _Heading  # noqa: F401

            class _R:
                Filepath = p.ReadmeFilepath
                Contents = p.ReadmeContents

            rendered = _proc(None, _R(), None)
            body = rendered.HTML
        except BaseException:
            body = "<pre>" + html.escape(p.ReadmeContents) + "</pre>"
        readme_html = (
            f"<section><h2>README ({html.escape(p.ReadmeFilepath)})</h2>"
            + body + "</section>"
        )
    packages_html = ""
    if p.Packages:
        items = "".join(f"<li><code>{html.escape(name)}</code></li>"
                         for name in p.Packages[:200])
        packages_html = (
            f"<section><h2>Packages ({len(p.Packages)})</h2><ul>{items}</ul></section>"
        )
    commit_html = ""
    if p.CommitTime is not None:
        commit_html = (
            f"<p>Commit time: <time>{p.CommitTime.isoformat()}</time></p>"
        )
    error_html = ""
    if p.Error:
        error_html = (
            f"<p style='color:#a00;'>Error: {html.escape(p.Error)}</p>"
        )
    doc_html = ""
    if p.DocBody:
        doc_outline = (
            f'<aside class="Documentation-outlineWrap">{p.DocOutline}</aside>'
            if p.DocOutline else ""
        )
        doc_html = (
            f'<section class="Documentation">'
            f'<h2 class="Documentation-headerHeader">Documentation</h2>'
            f'{doc_outline}<div class="Documentation-content">{p.DocBody}</div>'
            f'</section>'
        )
    title = html.escape(p.Title or p.Path or "Package")
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>{title} – pkg.go.dev (Python port)</title>
<style>
  body {{ font-family: system-ui, sans-serif; max-width: 960px; margin: 2rem auto; padding: 0 1rem; color: #222; }}
  header {{ display: flex; align-items: baseline; gap: 1rem; border-bottom: 1px solid #ddd; padding-bottom: .5rem; }}
  header h1 {{ font-weight: 600; font-size: 1.25rem; margin: 0; }}
  pre {{ background: #f6f8fa; padding: 1rem; border-radius: 4px; overflow-x: auto; }}
</style>
</head>
<body>
<header>
  <h1><a href="/" style="color: inherit; text-decoration: none;">pkg.go.dev</a></h1>
  <nav><a href="/about">About</a> · <a href="/license-policy">Licenses</a></nav>
</header>

<h2>{html.escape(p.Path)}</h2>
<p>Module: <code>{html.escape(p.ModulePath or p.Path)}</code></p>
<p>Version: <code>{html.escape(p.Version or 'latest')}</code></p>
{commit_html}
{error_html}
{doc_html}
{readme_html}
{packages_html}
{gomod_html}
{versions_html}
</body>
</html>
"""


async def serveUnit(server: Any, request: Any) -> Response:
    raw = request.url.path
    path, version = _parse_path(raw)
    if not path:
        return PlainTextResponse("missing path", status_code=400)
    page = UnitPage(Title=path, Path=path, ModulePath=path, Version=version or "latest")

    client = _proxy_client(server)
    if client is not None:
        info, err = client.Info(None, path, version or "latest")
        if err is None and info is not None:
            page.Version = info.Version
            page.CommitTime = info.Time
            mod_bytes, mod_err = client.Mod(None, path, info.Version)
            if mod_err is None and mod_bytes is not None:
                page.GoModSnippet = mod_bytes.decode("utf-8", errors="replace")[:4096]
            versions, ver_err = client.Versions(None, path)
            if ver_err is None and versions:
                page.Versions = versions
            _populate_zip_details(client, path, info.Version, page)
        elif err is not None:
            page.Error = str(err)
    else:
        page.Error = "module proxy client is not configured"

    _populate_documentation(path, page)
    return HTMLResponse(_render_unit_page_with_chrome(server, page))


def _render_unit_page_with_chrome(server: Any, page: UnitPage) -> str:
    """Render the unit page wrapped in the real pkg.go.dev header + footer."""
    from internal.frontend.templates import get_templates
    inner = _render_unit_page(page)
    ctx = {
        "AppVersionLabel": getattr(server, "app_version_label", "") or "20260514t000000",
        "GoogleTagManagerID": getattr(server, "google_tag_manager_id", ""),
        "LocalMode": bool(getattr(server, "local_mode", False)),
        "DevMode": bool(getattr(server, "dev_mode", False)),
        "AllowWideContent": True,
        "UseResponsiveLayout": True,
        "SearchPrompt": "Search packages or symbols",
        "Query": "",
        "SearchMode": "",
        "HTMLTitle": page.Title or page.Path,
        "PageType": "pkg",
        "_inline_main": inner,
    }
    # Reuse our 'frontend' template with a custom 'main' that emits the
    # pre-rendered unit body. We achieve this by injecting a new define
    # before rendering, but the simplest approach: render frontend with
    # the 'unit-rendered' page key that we register on the fly.
    tmpls = get_templates()
    tmpls._page_overrides.setdefault("__inline_unit__", {})["main"] = "{{ _inline_main|safe|to_safe }}"
    return tmpls.render("frontend", ctx, page="__inline_unit__")


def _populate_documentation(import_path: str, page: UnitPage) -> None:
    """Render Go documentation for ``import_path`` via the local toolchain."""
    if not import_path:
        return
    try:
        from internal.godoc.dochtml.dochtml import Render, RenderOptions

        class _Pkg:
            ImportPath = import_path
            Synopsis = page.Synopsis

        parts, err = Render(None, None, _Pkg(), RenderOptions())
    except BaseException as e:  # noqa: BLE001
        page.Error = (page.Error + "; " if page.Error else "") + f"doc render: {e}"
        return
    if err is not None or parts is None:
        return
    page.DocBody = parts.Body
    page.DocOutline = parts.Outline


def _populate_zip_details(client: Any, module_path: str, version: str,
                           page: UnitPage) -> None:
    """Fetch the .zip from the proxy and pull README + package listing."""
    try:
        zr, err = client.Zip(None, module_path, version)
    except BaseException as e:  # pragma: no cover — defensive
        page.Error = page.Error or f"zip fetch raised: {e}"
        return
    if err is not None or zr is None:
        return
    import os.path as _osp
    import zipfile

    if not isinstance(zr, zipfile.ZipFile):
        return

    from internal.fetch.readme import extractReadme

    directory = f"{module_path}@{version}"
    readme, _ = extractReadme(module_path, directory, version, zr)
    if readme is not None:
        page.ReadmeFilepath = readme.Filepath
        page.ReadmeContents = readme.Contents[:8000]

    packages_set: List[str] = []
    seen = set()
    prefix = directory + "/"
    for info in zr.infolist():
        name = info.filename
        if not name.startswith(prefix) or not name.endswith(".go"):
            continue
        rel = name[len(prefix):]
        # Skip test files.
        if rel.endswith("_test.go"):
            continue
        d = _osp.dirname(rel)
        # Convert to import path under module_path.
        import_path = module_path if not d else f"{module_path}/{d}"
        if import_path not in seen:
            seen.add(import_path)
            packages_set.append(import_path)
    page.Packages = sorted(packages_set)


def _proxy_client(server: Any) -> Any:
    """Return a :class:`internal.proxy.Client` reachable from ``server``."""
    client = getattr(server, "proxyClient", None)
    if client is not None:
        return client
    proxy_url = getattr(server, "proxyURL", None) or "https://proxy.golang.org"
    try:
        from internal.proxy.client import New as _ProxyNew
        c, err = _ProxyNew(proxy_url)
        if err is None:
            server.proxyClient = c
            return c
    except BaseException:  # pragma: no cover — best effort
        return None
    return None


from internal.frontend.server import Server as _Server  # noqa: E402

_Server.serveUnit = staticmethod(serveUnit)
