"""Python port of internal/symbol/intro.go.

Builds a "first-version-introduced" mapping from a SymbolHistory-like
object. Mirrors Go's ``IntroducedHistory``. The SymbolHistory is treated
duck-typed (``Versions()``, ``SymbolsAtVersion``, ``GetSymbol``,
``AddSymbol``) so this works against any compatible port.
"""
from __future__ import annotations

from typing import Any, Dict, Optional, Tuple


def IntroducedHistory(sh: Any) -> Tuple[Any, Optional[BaseException]]:
    """Return a SymbolHistory recording first-introduction version per build."""
    try:
        build_to_name_to_version: Dict[Any, Dict[str, str]] = {}
        for v in sh.Versions():
            sv = sh.SymbolsAtVersion(v)
            for su in sv.values() if hasattr(sv, "values") else sv:
                for sm, us in (su.items() if hasattr(su, "items") else su):
                    for build in us.BuildContexts():
                        build_to_name_to_version.setdefault(build, {})
                        build_to_name_to_version[build].setdefault(sm.Name, v)

        # Build the output history using whatever constructor the SymbolHistory
        # type exposes. ``internal.NewSymbolHistory`` is preferred; we fall back
        # to ``type(sh)()`` if needed.
        try:
            from internal import NewSymbolHistory  # type: ignore[attr-defined]
            out = NewSymbolHistory()
        except Exception:
            out = type(sh)()
        for build, name_to_version in build_to_name_to_version.items():
            for name, version in name_to_version.items():
                sm, err = sh.GetSymbol(name, version, build)
                if err is not None:
                    return None, err
                out.AddSymbol(sm, version, build)
        return out, None
    except BaseException as e:
        return None, RuntimeError(f"IntroducedHistory: {e}")
