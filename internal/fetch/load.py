"""Python port of internal/fetch/load.go.

The Go ``load.go`` file uses ``go/build`` and ``go/parser`` to assemble
``godoc`` packages. Those passes are not portable to Python; we mirror
only the ``BadPackageError`` shape so other modules in this package
(and tests) can construct and compare it.
"""
from __future__ import annotations

import dataclasses
from typing import Optional


@dataclasses.dataclass
class BadPackageError(Exception):
    Err: Optional[BaseException] = None

    def __post_init__(self) -> None:
        Exception.__init__(self, str(self.Err) if self.Err else "bad package")

    def Error(self) -> str:
        return str(self.Err) if self.Err is not None else "bad package"

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.Error()


__all__ = ["BadPackageError"]
