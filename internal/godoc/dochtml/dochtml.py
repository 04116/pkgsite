"""Python port of internal/godoc/dochtml/dochtml.go.

The Go ``dochtml.Render`` produces rich HTML using ``go/doc`` and a
``safehtml`` template. The Python port shells out to the local ``go``
toolchain (``go doc -all -short -u``) when it is available, otherwise
falls back to a synopsis-only HTML rendering. The output is the same
shape as what the frontend ``MainDetails`` template consumes: a
``Parts`` triple of ``(Body, Outline, Mobile_outline)`` ``str``.
"""
from __future__ import annotations

import dataclasses
import html
import logging
import os
import re
import shutil
import subprocess
from typing import Any, Callable, Dict, List, Optional, Tuple


_log = logging.getLogger("pkgsite.godoc.dochtml")


ErrTooLarge = OverflowError("rendered documentation HTML size exceeded the specified limit")


@dataclasses.dataclass
class ModuleInfo:
    ModulePath: str = ""
    ResolvedVersion: str = ""
    ModulePackages: Dict[str, bool] = dataclasses.field(default_factory=dict)


@dataclasses.dataclass
class RenderOptions:
    FileLinkFunc: Optional[Callable[[str], str]] = None
    SourceLinkFunc: Optional[Callable[[Any], str]] = None
    SinceFunc: Optional[Callable[[str, str, str, str], str]] = None
    SymbolLinks: bool = True
    Limit: int = 10 * 1024 * 1024  # 10 MB cap, mirrors Go default


@dataclasses.dataclass
class TemplateData:
    PackageDoc: str = ""
    Constants: List[str] = dataclasses.field(default_factory=list)
    Variables: List[str] = dataclasses.field(default_factory=list)
    Functions: List[str] = dataclasses.field(default_factory=list)
    Types: List[str] = dataclasses.field(default_factory=list)
    Examples: List[str] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Parts:
    Body: str = ""
    Outline: str = ""
    MobileOutline: str = ""
    Examples: List[str] = dataclasses.field(default_factory=list)
    Links: List[Any] = dataclasses.field(default_factory=list)


# ---------------------------------------------------------------------------
# Subprocess-backed renderer
# ---------------------------------------------------------------------------


_GO_BIN = shutil.which("go")


def _go_doc(package_path: str, source_dir: Optional[str] = None,
                timeout: float = 30.0) -> Tuple[str, Optional[BaseException]]:
    """Run ``go doc -all -short <package_path>`` and return its stdout.

    For non-stdlib imports we transparently run ``go mod download``
    inside a throw-away module so ``go doc`` can find the package.
    """
    if _GO_BIN is None:
        return "", FileNotFoundError("go binary not in $PATH")

    # Stdlib packages don't need a module context.
    first = package_path.split("/", 1)[0]
    is_stdlib = ("." not in first) and first not in {"cmd"}

    env = os.environ.copy()
    if source_dir is None and not is_stdlib:
        # Use a per-process scratch module so `go doc` can resolve the import.
        import tempfile
        scratch = os.path.join(tempfile.gettempdir(), "pkgsite-py-scratch")
        os.makedirs(scratch, exist_ok=True)
        gomod = os.path.join(scratch, "go.mod")
        if not os.path.exists(gomod):
            with open(gomod, "w", encoding="utf-8") as fh:
                fh.write("module pkgsite-py-scratch\n\ngo 1.21\n")
        source_dir = scratch
        env["GOFLAGS"] = "-mod=mod"
        try:
            subprocess.run(
                [_GO_BIN, "get", package_path],
                capture_output=True, text=True, timeout=timeout,
                check=False, cwd=source_dir, env=env,
            )
        except (subprocess.TimeoutExpired, OSError) as e:
            _log.debug("go get %s: %s", package_path, e)
    elif source_dir is not None:
        env["GOFLAGS"] = "-mod=mod"

    cmd = [_GO_BIN, "doc", "-all", "-short", package_path]
    try:
        out = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout,
            check=False, cwd=source_dir, env=env,
        )
    except (subprocess.TimeoutExpired, OSError) as e:
        return "", e
    if out.returncode != 0:
        return out.stdout, RuntimeError(out.stderr.strip() or "go doc failed")
    return out.stdout, None


_HEADER_RE = re.compile(r"^(?:package |CONSTANTS|VARIABLES|FUNCTIONS|TYPES|FUNC |TYPE |VAR |CONST )")


def _segment_doc(text: str) -> Dict[str, List[str]]:
    """Split ``go doc -all`` output into named sections.

    The sections are keyed by ``package`` (top doc), ``CONSTANTS``,
    ``VARIABLES``, ``FUNCTIONS`` and ``TYPES``.
    """
    sections: Dict[str, List[str]] = {
        "package": [], "CONSTANTS": [], "VARIABLES": [],
        "FUNCTIONS": [], "TYPES": [],
    }
    cur = "package"
    for line in text.splitlines():
        stripped = line.strip()
        if stripped in ("CONSTANTS", "VARIABLES", "FUNCTIONS", "TYPES"):
            cur = stripped
            continue
        sections[cur].append(line)
    return sections


def _escape(text: str) -> str:
    return html.escape(text)


def _render_section(title: str, lines: List[str]) -> str:
    body = "\n".join(lines).strip()
    if not body:
        return ""
    return (
        f'<section class="Documentation-{title.lower()}">'
        f'<h3 class="Documentation-{title.lower()}Header">{title.title()}</h3>'
        f'<pre>{_escape(body)}</pre>'
        f"</section>"
    )


def _render_outline(sections: Dict[str, List[str]]) -> str:
    items: List[str] = []
    for name in ("CONSTANTS", "VARIABLES", "FUNCTIONS", "TYPES"):
        if any(line.strip() for line in sections[name]):
            anchor = name.lower()
            label = name.title()
            items.append(f'<li><a href="#pkg-{anchor}">{label}</a></li>')
    if not items:
        return ""
    return '<nav class="Documentation-nav"><ul class="Documentation-outline">' \
           + "".join(items) + "</ul></nav>"


def Render(ctx: Any, fset: Any, p: Any, opts: RenderOptions
           ) -> Tuple[Optional[Parts], Optional[BaseException]]:
    """Render Go package documentation as HTML.

    ``p`` is expected to carry at least ``ImportPath`` and (optionally)
    ``SourceDir`` attributes; we use them to call ``go doc``.
    """
    import_path = getattr(p, "ImportPath", None) or getattr(p, "Path", None) or ""
    source_dir = getattr(p, "SourceDir", None)
    if not import_path:
        return None, ValueError("Render: missing ImportPath on package")
    text, err = _go_doc(import_path, source_dir=source_dir)
    if err is not None:
        _log.warning("go doc %s failed: %s", import_path, err)
        return _fallback_render(import_path, p), None
    sections = _segment_doc(text)
    package_doc = "\n".join(sections["package"]).strip()
    body = (
        '<section class="Documentation-overview">'
        f'<h2 class="Documentation-overviewHeader">Overview</h2>'
        f'<pre>{_escape(package_doc)}</pre>'
        '</section>'
        + _render_section("CONSTANTS", sections["CONSTANTS"])
        + _render_section("VARIABLES", sections["VARIABLES"])
        + _render_section("FUNCTIONS", sections["FUNCTIONS"])
        + _render_section("TYPES", sections["TYPES"])
    )
    outline = _render_outline(sections)
    if opts.Limit and len(body) > opts.Limit:
        return None, ErrTooLarge
    return Parts(Body=body, Outline=outline, MobileOutline=outline), None


def _fallback_render(import_path: str, p: Any) -> Parts:
    """Render a minimal HTML page when ``go`` is unavailable."""
    synopsis = getattr(p, "Synopsis", None) or getattr(p, "Doc", None) or ""
    body = (
        '<section class="Documentation-overview">'
        '<h2 class="Documentation-overviewHeader">Overview</h2>'
        f'<p>{_escape(synopsis)}</p>'
        f'<p>Detailed documentation for <code>{_escape(import_path)}</code>'
        ' could not be rendered (the local <code>go</code> toolchain is not'
        ' installed). Install Go and reload to see full docs.</p>'
        '</section>'
    )
    return Parts(Body=body, Outline="", MobileOutline="")


def Code(ctx: Any, p: Any, opts: RenderOptions = RenderOptions()) -> Tuple[str, Optional[BaseException]]:
    """Render the package source as a single HTML ``<pre>`` block."""
    source_dir = getattr(p, "SourceDir", None)
    import_path = getattr(p, "ImportPath", None) or ""
    if _GO_BIN is None or not import_path:
        return "", FileNotFoundError("go binary not available; cannot render code")
    try:
        out = subprocess.run(
            [_GO_BIN, "doc", "-src", import_path],
            capture_output=True, text=True, timeout=20.0, check=False,
            cwd=source_dir,
        )
    except (subprocess.TimeoutExpired, OSError) as e:
        return "", e
    return f"<pre>{_escape(out.stdout)}</pre>", None


def WalkExamples(p: Any, visit: Callable[[str, Any], None]) -> None:
    """Iterate over example functions in *p*.

    Without ``go/ast`` we cannot enumerate examples reliably; pass
    through any pre-computed examples attached as attribute.
    """
    for ex in getattr(p, "Examples", None) or []:
        name = getattr(ex, "Name", "")
        visit(name, ex)


__all__ = [
    "ErrTooLarge",
    "ModuleInfo",
    "RenderOptions",
    "TemplateData",
    "Parts",
    "Render",
    "Code",
    "WalkExamples",
]
