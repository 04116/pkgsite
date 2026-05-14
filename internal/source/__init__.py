"""Re-export the public API of the ``internal.source`` Python port.

The Go file ``meta-tags.go`` keeps its hyphenated name in Python for 1:1
parity. Because Python's ``import`` statement does not accept hyphens, we
load it dynamically via ``importlib.util`` and re-export its symbols.
"""
from __future__ import annotations

import importlib.util as _il
import sys as _sys
from pathlib import Path as _Path


def _load_hyphenated(stem: str, mod_path: _Path) -> object:
    spec = _il.spec_from_file_location(f"internal.source._{stem}", str(mod_path))
    if spec is None or spec.loader is None:
        raise ImportError(f"could not load {mod_path}")
    mod = _il.module_from_spec(spec)
    _sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


_meta_tags = _load_hyphenated("meta_tags", _Path(__file__).with_name("meta-tags.py"))

parseMeta = _meta_tags.parseMeta  # type: ignore[attr-defined]
attrValue = _meta_tags.attrValue  # type: ignore[attr-defined]
sourceMeta = _meta_tags.sourceMeta  # type: ignore[attr-defined]


from internal.source.source import (  # noqa: E402,F401
    Client,
    FilesInfo,
    Info,
    ModuleInfo,
    NewClient,
    NewClientForTesting,
    NewGitHubInfo,
    NewStdlibInfo,
    NewStdlibInfoForTest,
    bitbucketURLTemplates,
    commitFromVersion,
    csopensourceTemplates,
    fdioURLTemplates,
    giteaURLTemplates,
    githubURLTemplates,
    googlesourceURLTemplates,
    gitlabURLTemplates,
    matchStatic,
    trimVCSSuffix,
    urlTemplates,
    urlTemplatesByKind,
)
