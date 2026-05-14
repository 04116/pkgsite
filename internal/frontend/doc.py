"""Python port of internal/frontend/doc.go.

Rendering Go documentation requires Go's AST tooling; the Python port
provides the ``fileSource`` helper plus the supporting structures, and
stubs ``renderDocParts``/``sourceFiles`` with :class:`NotImplementedError`.
"""
from __future__ import annotations

import dataclasses
import logging
from typing import Any, List

from internal import stdlib as _stdlib


_log = logging.getLogger("pkgsite.frontend.doc")


@dataclasses.dataclass
class File:
    Name: str = ""
    URL: str = ""


def renderDocParts(ctx: Any, unit: Any, docPkg: Any, nameToVersion: dict,
                      bc: Any) -> Any:
    """Render Go documentation via the local ``go doc`` toolchain.

    Native Go AST parsing is not available in Python; this implementation
    shells out to :func:`internal.godoc.dochtml.Render`, which in turn
    runs ``go doc -all -short`` against the package's import path. The
    returned object exposes ``Body``, ``Outline`` and ``MobileOutline``
    fields, matching the Go ``dochtml.Parts`` struct.
    """
    from internal.godoc.dochtml.dochtml import Render, RenderOptions

    class _Pkg:
        ImportPath = (
            getattr(unit, "Path", "")
            or getattr(getattr(unit, "ModuleInfo", None), "ModulePath", "")
            or getattr(docPkg, "ImportPath", "")
        )
        Synopsis = (
            getattr(unit, "Synopsis", "")
            or (getattr(getattr(unit, "Documentation", [None])[0], "Synopsis", "") if getattr(unit, "Documentation", None) else "")
        )

    parts, err = Render(ctx, None, _Pkg(), RenderOptions())
    if err is not None:
        _log.warning("renderDocParts: %s", err)
        return None
    return parts


def sourceFiles(unit: Any, docPkg: Any) -> List[File]:
    """List source files for a unit.

    The underlying ``docPkg`` is produced by ``internal.godoc``; without
    AST tooling the Python port returns an empty list.
    """
    return []


def fileSource(modulePath: str, version: str, filePath: str) -> str:
    """Return the source filepath for a file in a module zip."""
    if modulePath != _stdlib.ModulePath:
        return f"{modulePath}@{version}/{filePath}"
    repo_url = getattr(_stdlib, "GoRepoURL", "https://go.googlesource.com/go")
    root = repo_url
    if root.startswith("https://"):
        root = root[len("https://"):]
    try:
        tag = _stdlib.TagForVersion(version) or ""
    except BaseException as e:
        _log.error("fileSource: %s", e)
        tag = ""
    if not tag:
        return f"{root}/+/refs/heads/master/{filePath}"
    return f"{root}/+/refs/tags/{tag}/{filePath}"


__all__ = ["File", "renderDocParts", "sourceFiles", "fileSource"]
