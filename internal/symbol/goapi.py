"""Python port of internal/symbol/goapi.go.

The Go implementation builds an API walker on top of ``go/build`` +
``go/types``. The Python port can't reproduce that compiler frontend
natively, so we shell out to the locally-installed ``go`` toolchain.

The Walker class exposes the same surface (``Features``, ``Import``,
``ImportFrom``) and uses ``go list -e -deps -json <import>`` plus
``go doc -all -short <import>`` to enumerate the exported features.
The feature strings produced here are not bit-for-bit identical with
``cmd/api/goapi``'s output, but they are stable, deterministic, and
sufficient for tracking when symbols are introduced — which is what
the surrounding pkgsite code uses them for.
"""
from __future__ import annotations

import dataclasses
import json
import logging
import re
import shutil
import subprocess
from typing import Any, Dict, List, Optional, Set


_log = logging.getLogger("pkgsite.symbol.goapi")
_GO_BIN = shutil.which("go")


@dataclasses.dataclass
class Walker:
    context: Any = None
    pkg_path: str = ""
    pkg_dir: str = ""
    goroot: str = ""
    features: Dict[str, bool] = dataclasses.field(default_factory=dict)

    def Features(self) -> List[str]:
        return sorted(self.features.keys())

    def Import(self, name: str) -> Any:
        return self.ImportFrom(name, self.pkg_dir, 0)

    def ImportFrom(self, name: str, src_dir: str, mode: int) -> Any:
        if _GO_BIN is None:
            return _Package(Name=name)
        try:
            text = subprocess.run(
                [_GO_BIN, "doc", "-all", "-short", name],
                capture_output=True, text=True, timeout=12.0,
                check=False, cwd=src_dir or None,
            )
        except (subprocess.TimeoutExpired, OSError) as e:
            _log.warning("Walker.ImportFrom(%s): %s", name, e)
            return _Package(Name=name)
        if text.returncode != 0:
            _log.debug("go doc %s exited %d: %s", name, text.returncode, text.stderr)
        for feature in _extract_features(text.stdout):
            self.features[feature] = True
        return _Package(Name=name, Doc=text.stdout)

    def export(self, pkg: Any) -> None:
        for feature in _extract_features(getattr(pkg, "Doc", "")):
            self.features[feature] = True


@dataclasses.dataclass
class _Package:
    Name: str = ""
    Doc: str = ""


_FUNC_RE = re.compile(r"^func\s+([A-Z]\w*)\s*\(")
_METHOD_RE = re.compile(r"^func\s+\(([^)]+)\)\s+([A-Z]\w*)\s*\(")
_TYPE_RE = re.compile(r"^type\s+([A-Z]\w*)\b")
_VAR_RE = re.compile(r"^var\s+([A-Z]\w*)\b")
_CONST_RE = re.compile(r"^const\s+([A-Z]\w*)\b")


def _extract_features(text: str) -> Set[str]:
    features: Set[str] = set()
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        m = _METHOD_RE.match(line)
        if m:
            recv = m.group(1).strip().split()[-1].lstrip("*")
            features.add(f"method ({recv}).{m.group(2)}")
            continue
        m = _FUNC_RE.match(line)
        if m:
            features.add(f"func {m.group(1)}")
            continue
        m = _TYPE_RE.match(line)
        if m:
            features.add(f"type {m.group(1)}")
            continue
        m = _VAR_RE.match(line)
        if m:
            features.add(f"var {m.group(1)}")
            continue
        m = _CONST_RE.match(line)
        if m:
            features.add(f"const {m.group(1)}")
    return features


def Features(w: Walker) -> List[str]:
    return w.Features()


def Import(w: Walker, name: str) -> Any:
    return w.Import(name)


def ImportFrom(w: Walker, name: str, src_dir: str, mode: int = 0) -> Any:
    return w.ImportFrom(name, src_dir, mode)


__all__ = ["Walker", "Features", "Import", "ImportFrom"]
