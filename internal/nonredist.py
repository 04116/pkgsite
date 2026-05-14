"""Python port of internal/nonredist.go.

Attaches ``RemoveNonRedistributableData`` methods to ``Module``, ``Unit``,
and ``PackageMeta``.
"""
from __future__ import annotations


def _module_remove(self) -> None:
    for lic in self.Licenses:
        if hasattr(lic, "RemoveNonRedistributableData"):
            lic.RemoveNonRedistributableData()
    for unit in self.Units:
        if hasattr(unit, "RemoveNonRedistributableData"):
            unit.RemoveNonRedistributableData()


def _unit_remove(self) -> None:
    if not self.IsRedistributable:
        self.Readme = None
        self.Documentation = None


def _packagemeta_remove(self) -> None:
    if not self.IsRedistributable:
        self.Synopsis = ""


def _install() -> None:
    import internal as _internal
    _internal.Module.RemoveNonRedistributableData = _module_remove
    _internal.Unit.RemoveNonRedistributableData = _unit_remove
    _internal.PackageMeta.RemoveNonRedistributableData = _packagemeta_remove


_install()
