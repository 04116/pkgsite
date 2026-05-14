"""Python port of internal/fetch/readme.go.

Helpers for locating and extracting README files from a module's zip-
backed content directory. The Go ``extractReadme`` is implemented; the
``isReadme`` predicate is implemented unchanged.
"""
from __future__ import annotations

import os.path
from typing import Optional

from internal.unit import Readme


_EXCLUDED_README_EXTS = {".go": True, ".vendor": True}


def isReadme(file: str) -> bool:
    base = os.path.basename(file)
    ext = os.path.splitext(base)[1].lower()
    if _EXCLUDED_README_EXTS.get(ext):
        return False
    name_no_ext = base[: -len(ext)] if ext else base
    return name_no_ext.lower() == "readme"


def extractReadme(module_path: str, directory: str, resolved_version: str,
                   content_dir) -> tuple[Optional[Readme], Optional[BaseException]]:
    """Find the README under ``directory`` inside ``content_dir``.

    ``content_dir`` may be either a filesystem path string or a
    ``zipfile.ZipFile`` open for read. ``directory`` is prefixed with the
    module path the same way the Go implementation expects.
    """
    inner = directory
    if directory.startswith(module_path):
        inner = directory[len(module_path):].lstrip("/")
    if inner.startswith("_"):
        return None, None
    import zipfile
    readme: Optional[Readme] = None
    if isinstance(content_dir, str):
        if not os.path.isdir(content_dir):
            return None, FileNotFoundError(content_dir)
        full = os.path.join(content_dir, inner) if inner else content_dir
        if not os.path.isdir(full):
            return None, None
        for entry in sorted(os.listdir(full)):
            entry_path = os.path.join(full, entry)
            if not os.path.isfile(entry_path) or not isReadme(entry):
                continue
            with open(entry_path, "rb") as fh:
                data = fh.read()
            cand = Readme(Filepath=os.path.join(inner, entry).replace("\\", "/"),
                          Contents=data.decode("utf-8", errors="replace"))
            readme = _prefer_markdown(readme, cand)
        return readme, None

    if isinstance(content_dir, zipfile.ZipFile):
        # Proxy zips are rooted at ``<module>@<version>/``.
        root = f"{module_path}@{resolved_version}"
        prefix = root + "/"
        # ``inner`` is the unit path beneath the module. If the caller
        # passed the version-suffixed module identifier (``module@v…``),
        # ``inner`` will begin with ``@`` — treat that as "at module root".
        if inner and not inner.startswith("@"):
            prefix = prefix + inner.lstrip("/") + "/"
        for info in content_dir.infolist():
            name = info.filename
            if not name.startswith(prefix):
                continue
            rel = name[len(prefix):]
            if "/" in rel or not rel:
                continue
            if not isReadme(rel):
                continue
            data = content_dir.read(info)
            cand = Readme(Filepath=name,
                          Contents=data.decode("utf-8", errors="replace"))
            readme = _prefer_markdown(readme, cand)
        return readme, None

    return None, RuntimeError(
        "extractReadme: content_dir must be a path or zipfile.ZipFile"
    )


def _prefer_markdown(current: Optional[Readme], candidate: Readme) -> Readme:
    if current is None:
        return candidate
    cur_ext = os.path.splitext(current.Filepath)[1].lower()
    if cur_ext in (".md", ".markdown"):
        return current
    return candidate
