"""Python port of internal/latest.go.

``LatestModuleVersions``, ``NewLatestModuleVersions``, ``PopulateModuleInfo``,
``IsRetracted``. The Go version uses ``golang.org/x/mod/modfile`` to parse
go.mod. The Python port performs a small ad-hoc parse that's sufficient
for ``Deprecated``/``retract`` comments — enough to drive the same data
model.
"""
from __future__ import annotations

import dataclasses
import re
from typing import List, Optional, Tuple


@dataclasses.dataclass
class _Retract:
    Low: str = ""
    High: str = ""
    Rationale: str = ""


@dataclasses.dataclass
class _GoModFile:
    Deprecated: bool = False
    DeprecationComment: str = ""
    Retract: List[_Retract] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class LatestModuleVersions:
    ModulePath: str = ""
    RawVersion: str = ""
    CookedVersion: str = ""
    GoodVersion: str = ""
    GoModFile: Optional[_GoModFile] = None
    Deprecated: bool = False
    deprecationComment: str = ""

    def IsRetracted(self, version: str) -> bool:
        if self.GoModFile is None:
            return False
        r, _ = _is_retracted(self.GoModFile, version)
        return r

    def PopulateModuleInfo(self, mi) -> None:
        mi.LatestVersion = self.GoodVersion
        mi.Deprecated = self.Deprecated
        mi.DeprecationComment = self.deprecationComment
        retracted, rationale = (False, "")
        if self.GoModFile is not None:
            retracted, rationale = _is_retracted(self.GoModFile, mi.Version)
        mi.Retracted = retracted
        mi.RetractionRationale = rationale


def NewLatestModuleVersions(module_path: str, raw: str, cooked: str,
                              good: str, mod_bytes: bytes
                              ) -> Tuple[Optional[LatestModuleVersions], Optional[BaseException]]:
    try:
        mod_file = _parse_go_mod(mod_bytes.decode("utf-8", errors="replace"))
    except BaseException as e:
        return None, e
    return LatestModuleVersions(
        ModulePath=module_path,
        RawVersion=raw,
        CookedVersion=cooked,
        GoodVersion=good,
        GoModFile=mod_file,
        Deprecated=mod_file.Deprecated,
        deprecationComment=mod_file.DeprecationComment,
    ), None


def _parse_go_mod(text: str) -> _GoModFile:
    out = _GoModFile()
    lines = text.splitlines()
    pending_comments: List[str] = []
    in_retract_block = False
    module_line_index = -1
    for i, raw_line in enumerate(lines):
        line = raw_line.strip()
        if line.startswith("//"):
            pending_comments.append(line[2:].strip())
            continue
        if line.startswith("module "):
            module_line_index = i
            comments_to_check = list(pending_comments)
            # Also include the trailing comment on the module line.
            if "//" in raw_line:
                comments_to_check.append(raw_line.split("//", 1)[1].strip())
            for c in comments_to_check:
                if c.startswith("Deprecated:"):
                    out.Deprecated = True
                    out.DeprecationComment = c[len("Deprecated:"):].strip()
            pending_comments.clear()
            continue
        if line.startswith("retract ("):
            in_retract_block = True
            continue
        if in_retract_block:
            if line == ")":
                in_retract_block = False
                continue
            r = _parse_retract_entry(line)
            if r is not None:
                out.Retract.append(r)
            continue
        if line.startswith("retract "):
            r = _parse_retract_entry(line[len("retract "):])
            if r is not None:
                out.Retract.append(r)
        else:
            pending_comments.clear()
    if module_line_index < 0:
        # ParseLax doesn't strictly require module; mirror Go's tolerance.
        pass
    return out


_RETRACT_RANGE = re.compile(r"^\[\s*([^,\]]+)\s*,\s*([^\]]+)\s*\]")


def _parse_retract_entry(text: str) -> Optional[_Retract]:
    rationale = ""
    if "//" in text:
        text, _, rationale = text.partition("//")
        rationale = rationale.strip()
    text = text.strip()
    m = _RETRACT_RANGE.match(text)
    if m:
        return _Retract(Low=m.group(1).strip(), High=m.group(2).strip(),
                         Rationale=rationale)
    # Single-version retract.
    if text:
        return _Retract(Low=text, High=text, Rationale=rationale)
    return None


def _is_retracted(mf: _GoModFile, resolved_version: str) -> Tuple[bool, str]:
    from internal.version import version as _vmod  # type: ignore[attr-defined]
    cmp = _vmod._semver_compare
    for r in mf.Retract:
        if cmp(resolved_version, r.Low) >= 0 and cmp(resolved_version, r.High) <= 0:
            return True, r.Rationale
    return False, ""
