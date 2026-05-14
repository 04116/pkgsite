#!/usr/bin/env python3
"""One-off scaffolder: for every non-test .go file under cmd/frontend,
cmd/internal/cmdconfig, and internal/, emit a same-named .py sibling with
top-level Go declarations translated to Python placeholder declarations
(``def name(...): raise NotImplementedError`` etc.).

This is intentionally regex-based and deliberately conservative: it
preserves identifier casing 1:1, so callers can later swap the placeholder
bodies for real translations without renaming anything.

Usage:  python devtools/cmd/scaffold_py/scaffold_py.py
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

# Files we have already hand-translated and do not want to overwrite.
HANDWRITTEN: set[Path] = {
    ROOT / "cmd/frontend/main.py",
    ROOT / "cmd/internal/cmdconfig/cmdconfig.py",
    ROOT / "internal/log/log.py",
    ROOT / "internal/derrors/derrors.py",
    ROOT / "internal/experiment/experiment.py",
    ROOT / "internal/config/config.py",
    ROOT / "internal/config/serverconfig/config.py",
    ROOT / "internal/config/dynconfig/dynconfig.py",
    ROOT / "internal/middleware/middleware.py",
    ROOT / "internal/middleware/requestlog.py",
    ROOT / "internal/middleware/experiment.py",
    ROOT / "internal/frontend/server.py",
}


GO_KEYWORDS_TO_PY: dict[str, str] = {
    "string": "str",
    "int": "int",
    "int32": "int",
    "int64": "int",
    "uint": "int",
    "uint8": "int",
    "uint16": "int",
    "uint32": "int",
    "uint64": "int",
    "float32": "float",
    "float64": "float",
    "bool": "bool",
    "byte": "int",
    "rune": "int",
    "error": "Optional[BaseException]",
    "any": "Any",
    "interface{}": "Any",
    "[]byte": "bytes",
}


def go_type_to_py(t: str) -> str:
    t = t.strip()
    if not t:
        return "Any"
    if t in GO_KEYWORDS_TO_PY:
        return GO_KEYWORDS_TO_PY[t]
    if t.startswith("*"):
        inner = go_type_to_py(t[1:])
        return f"Optional[{inner}]"
    if t.startswith("[]"):
        inner = go_type_to_py(t[2:])
        return f"List[{inner}]"
    if t.startswith("map["):
        # map[K]V
        depth = 0
        for i, c in enumerate(t):
            if c == "[":
                depth += 1
            elif c == "]":
                depth -= 1
                if depth == 0:
                    k = t[4:i]
                    v = t[i + 1:]
                    return f"Dict[{go_type_to_py(k)}, {go_type_to_py(v)}]"
        return "Dict[Any, Any]"
    if t.startswith("chan ") or t.startswith("<-chan ") or t.startswith("chan<- "):
        return "Any"
    if t.startswith("func"):
        return "Callable[..., Any]"
    return "Any"


_FUNC_RE = re.compile(
    r"^func\s+(?:\(\s*[\w*]+\s+[\w\[\]\*\.]+\s*\)\s+)?(?P<name>[A-Za-z_][\w]*)\s*"
    r"(?:\[[^\]]*\]\s*)?\((?P<args>[^)]*)\)\s*(?P<ret>[^{]*)\s*\{?",
    re.MULTILINE,
)
_TYPE_RE = re.compile(
    r"^type\s+(?P<name>[A-Z][\w]*)\s+(?P<kind>struct|interface)\s*\{",
    re.MULTILINE,
)
_TYPE_ALIAS_RE = re.compile(
    r"^type\s+(?P<name>[A-Z][\w]*)\s+(?P<rhs>[^{][^\n]*)$",
    re.MULTILINE,
)
_VAR_RE = re.compile(r"^var\s+(?P<name>[A-Z][\w]*)\b", re.MULTILINE)
_CONST_RE = re.compile(r"^const\s+(?P<name>[A-Z][\w]*)\b", re.MULTILINE)
_PACKAGE_RE = re.compile(r"^package\s+([\w]+)", re.MULTILINE)


def parse_go(src: str) -> dict:
    # Strip block comments (rough) and line comments to reduce false positives.
    cleaned = re.sub(r"/\*.*?\*/", "", src, flags=re.DOTALL)
    cleaned = re.sub(r"//[^\n]*", "", cleaned)

    pkg_m = _PACKAGE_RE.search(cleaned)
    pkg = pkg_m.group(1) if pkg_m else ""

    funcs: list[str] = []
    for m in _FUNC_RE.finditer(cleaned):
        name = m.group("name")
        if name.startswith("_"):
            continue
        # Keep only exported (Go convention: starts with uppercase).
        if not name[0].isupper():
            continue
        funcs.append(name)

    structs: list[str] = []
    interfaces: list[str] = []
    for m in _TYPE_RE.finditer(cleaned):
        name = m.group("name")
        kind = m.group("kind")
        if kind == "struct":
            structs.append(name)
        else:
            interfaces.append(name)

    declared = set(structs) | set(interfaces)
    aliases: list[str] = []
    for m in _TYPE_ALIAS_RE.finditer(cleaned):
        nm = m.group("name")
        rhs = m.group("rhs").strip()
        # Skip names already declared as structs/interfaces and skip lines that
        # are actually struct/interface definitions wrapped to one regex line.
        if nm in declared:
            continue
        if rhs.startswith("struct") or rhs.startswith("interface"):
            continue
        aliases.append(nm)
    vars_: list[str] = [m.group("name") for m in _VAR_RE.finditer(cleaned)]
    consts: list[str] = [m.group("name") for m in _CONST_RE.finditer(cleaned)]

    return {
        "package": pkg,
        "funcs": list(dict.fromkeys(funcs)),
        "structs": list(dict.fromkeys(structs)),
        "interfaces": list(dict.fromkeys(interfaces)),
        "aliases": list(dict.fromkeys(aliases)),
        "vars": list(dict.fromkeys(vars_)),
        "consts": list(dict.fromkeys(consts)),
    }


def emit_py(go_path: Path, parsed: dict) -> str:
    rel = go_path.relative_to(ROOT).with_suffix(".go")
    package = parsed["package"]
    lines: list[str] = []
    lines.append(f'"""Python port of {rel.as_posix()}.')
    lines.append("")
    lines.append("Auto-scaffolded from the Go source: function and type names mirror")
    lines.append("the Go declarations 1:1, but the bodies are placeholders that raise")
    lines.append("NotImplementedError. Fill these in incrementally as the port matures.")
    lines.append('"""')
    lines.append("from __future__ import annotations")
    lines.append("")
    lines.append("from dataclasses import dataclass, field")
    lines.append("from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple")
    lines.append("")
    lines.append(f"# Go package: {package}")
    lines.append("")

    # Constants and variables: declare as None placeholders, named to match Go.
    for name in parsed["consts"]:
        lines.append(f"{name}: Any = None  # const")
    for name in parsed["vars"]:
        lines.append(f"{name}: Any = None  # var")
    if parsed["consts"] or parsed["vars"]:
        lines.append("")

    # Type aliases.
    for name in parsed["aliases"]:
        lines.append(f"{name} = Any  # type alias")
    if parsed["aliases"]:
        lines.append("")

    # Structs as dataclasses (no fields known without deeper parsing).
    for name in parsed["structs"]:
        lines.append("@dataclass")
        lines.append(f"class {name}:")
        lines.append('    """Mirrors the Go struct of the same name."""')
        lines.append("    pass")
        lines.append("")

    # Interfaces as Protocols.
    for name in parsed["interfaces"]:
        lines.append(f"class {name}(Protocol):")
        lines.append('    """Mirrors the Go interface of the same name."""')
        lines.append("    pass")
        lines.append("")

    # Funcs as placeholders.
    for name in parsed["funcs"]:
        lines.append(f"def {name}(*args: Any, **kwargs: Any) -> Any:")
        lines.append(f'    """Mirrors {package}.{name}; not yet implemented in the Python port."""')
        lines.append(f'    raise NotImplementedError("{package}.{name} is not implemented in the Python port")')
        lines.append("")

    if not (parsed["consts"] or parsed["vars"] or parsed["aliases"]
            or parsed["structs"] or parsed["interfaces"] or parsed["funcs"]):
        lines.append("# (no exported declarations detected in the Go source)")
        lines.append("")

    return "\n".join(lines)


def should_scaffold(go_path: Path) -> bool:
    if go_path.name.endswith("_test.go"):
        return False
    rel = go_path.relative_to(ROOT)
    parts = rel.parts
    if parts[0] == "cmd" and parts[1] in ("pkgsite", "worker", "prober"):
        return False  # other binaries are out of scope for this port.
    if parts[0] == "cmd" and parts[1] == "internal" and parts[2] != "cmdconfig":
        return False
    return True


def main() -> int:
    force = "--force" in sys.argv
    target_dirs = [ROOT / "cmd/frontend", ROOT / "cmd/internal/cmdconfig", ROOT / "internal"]
    written = 0
    skipped = 0
    for base in target_dirs:
        for go_path in sorted(base.rglob("*.go")):
            if not should_scaffold(go_path):
                continue
            py_path = go_path.with_suffix(".py")
            if py_path in HANDWRITTEN:
                skipped += 1
                continue
            if py_path.exists() and not force:
                skipped += 1
                continue
            src = go_path.read_text(encoding="utf-8", errors="replace")
            parsed = parse_go(src)
            content = emit_py(go_path, parsed)
            py_path.write_text(content, encoding="utf-8")
            written += 1
    print(f"scaffolded: {written} .py files, skipped: {skipped} (use --force to overwrite)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
