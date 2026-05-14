"""Python port of internal/static/static.go.

Walks the entry point and collects ``.ts`` (and bundled ``.css``) entry
files.  The actual ``Build`` step in Go shells out to esbuild; the
Python port still walks the tree (so callers can introspect inputs) but
``Build`` raises ``NotImplementedError`` because esbuild has no Python
binding shipped with this repo.
"""
from __future__ import annotations

import os
from typing import List, Optional, Tuple

from internal.static.config import Config


def Build(config: Config) -> Optional[BaseException]:
    """Build static assets via ``esbuild`` if available.

    Mirrors the Go ``static.Build`` flow. When the ``esbuild`` binary is
    not on ``$PATH`` we return ``FileNotFoundError`` rather than raising,
    matching the Go convention of returning errors.
    """
    import shutil
    import subprocess

    files, err = _get_entry(config.EntryPoint, config.Bundle)
    if err is not None:
        return err
    if not files:
        return None
    binary = shutil.which("esbuild")
    if binary is None:
        return FileNotFoundError(
            "static.Build: 'esbuild' binary not found in $PATH; "
            "install with 'npm i -g esbuild' or skip static rebuilds."
        )
    args = [binary, "--bundle" if config.Bundle else "--no-bundle",
                  f"--outdir={config.EntryPoint}",
                  "--platform=browser", "--format=esm",
                  "--out-extension:.css=.min.css",
                  "--external:*.svg",
                  "--minify", "--sourcemap=linked"]
    if config.Watch:
        args.append("--watch")
    args.extend(files)
    try:
        subprocess.run(args, check=True)
    except subprocess.CalledProcessError as e:
        return RuntimeError(f"error building static files: esbuild exited {e.returncode}")
    return None


def _get_entry(directory: str, bundle: bool) -> Tuple[List[str], Optional[BaseException]]:
    matches: List[str] = []
    if not os.path.isdir(directory):
        return [], FileNotFoundError(directory)
    for root, _dirs, files in os.walk(directory):
        for name in files:
            not_partial = not name.startswith("_")
            not_test = not name.endswith(".test.ts")
            is_ts = name.endswith(".ts")
            is_css = name.endswith(".css") and not name.endswith(".min.css")
            if not_partial and not_test and (is_ts or (bundle and is_css)):
                matches.append(os.path.join(root, name))
    return matches, None
