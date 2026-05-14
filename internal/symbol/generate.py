"""Python port of internal/symbol/generate.go.

The Go implementation enumerates a package's exported API across all
``internal.BuildContexts`` using ``go/build`` + ``go/types``. The
Python port reuses :class:`internal.symbol.goapi.Walker`, which shells
out to the local ``go doc`` toolchain, and runs one Walker per build
context to compute the ``feature → contexts`` map.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Set, Tuple

from internal.symbol.goapi import Walker


_log = logging.getLogger("pkgsite.symbol.generate")


# Defaults if internal.BuildContexts isn't populated by the runtime.
_DEFAULT_BUILD_CONTEXTS: List[Tuple[str, str]] = [
    ("linux", "amd64"),
    ("darwin", "amd64"),
    ("windows", "amd64"),
    ("linux", "arm64"),
    ("darwin", "arm64"),
    ("js", "wasm"),
]


def _build_contexts() -> List[Tuple[str, str]]:
    try:
        from internal import BuildContexts
        if BuildContexts:
            return [(bc.GOOS, bc.GOARCH) for bc in BuildContexts]
    except (ImportError, AttributeError):
        pass
    return _DEFAULT_BUILD_CONTEXTS


def _ctx_name(goos: str, goarch: str) -> str:
    return f"{goos}-{goarch}"


def NewWalker(context: Any, pkg_path: str, pkg_dir: str, root: str) -> Walker:
    return Walker(context=context, pkg_path=pkg_path, pkg_dir=pkg_dir, goroot=root)


def GenerateFeatureContexts(ctx: Any, pkg_path: str, pkg_dir: str) -> Tuple[Dict[str, Dict[str, bool]], Optional[BaseException]]:
    """Compute ``{feature: {context_name: True}}`` for ``pkg_path``."""
    feature_ctx: Dict[str, Dict[str, bool]] = {}
    contexts = _build_contexts()
    for goos, goarch in contexts:

        class _Ctx:
            GOOS = goos
            GOARCH = goarch

        w = NewWalker(_Ctx(), pkg_path, pkg_dir, "")
        try:
            pkg = w.Import(pkg_path)
        except BaseException as e:  # noqa: BLE001
            _log.warning("GenerateFeatureContexts: import %s for %s: %s", pkg_path, _ctx_name(goos, goarch), e)
            continue
        if pkg is not None:
            try:
                w.export(pkg)
            except BaseException as e:  # noqa: BLE001
                _log.warning("GenerateFeatureContexts: export %s for %s: %s", pkg_path, _ctx_name(goos, goarch), e)
        name = _ctx_name(goos, goarch)
        for f in w.Features():
            feature_ctx.setdefault(f, {})[name] = True
    return feature_ctx, None


def FeaturesForVersion(feature_ctx: Dict[str, Dict[str, bool]],
                            prev_feature_set: Optional[Set[str]] = None) -> Tuple[List[str], Set[str]]:
    """Diff *feature_ctx* against *prev_feature_set* to derive new features."""
    prev_feature_set = prev_feature_set or set()
    feature_set: Set[str] = set()
    new_features: List[str] = []
    all_ctxs = _build_contexts()
    n_ctxs = len(all_ctxs)
    for f, cmap in feature_ctx.items():
        if len(cmap) == n_ctxs:
            if f not in prev_feature_set:
                new_features.append(f)
            feature_set.add(f)
            continue
        comma = f.find(",")
        for cname in cmap:
            if comma >= 0:
                f2 = f"{f[:comma]} ({cname}){f[comma:]}"
            else:
                f2 = f"{f} ({cname})"
            if f2 not in prev_feature_set:
                new_features.append(f2)
            feature_set.add(f2)
    new_features.sort()
    return new_features, feature_set


__all__ = ["NewWalker", "GenerateFeatureContexts", "FeaturesForVersion", "Walker"]
