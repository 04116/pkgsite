"""Python port of internal/proxy/proxytest/module.go.

Defines ``Module`` and convenience helpers used by tests to build module
fixtures that the proxy test server can serve.
"""
from __future__ import annotations

import copy
import dataclasses
from typing import Dict, Optional


@dataclasses.dataclass
class Module:
    """Represents a module version used by the proxy test server."""

    ModulePath: str = ""
    Version: str = ""
    Files: Dict[str, str] = dataclasses.field(default_factory=dict)
    NotCached: bool = False
    LatestVersion: str = ""
    zip: Optional[bytes] = None

    def TidyVersion(self) -> str:
        return self.Version.strip()

    def ChangePath(self, modulePath: str) -> "Module":
        m2 = copy.copy(self)
        m2.Files = dict(self.Files)
        m2.ModulePath = modulePath
        return m2

    def ChangeVersion(self, version: str) -> "Module":
        m2 = copy.copy(self)
        m2.Files = dict(self.Files)
        m2.Version = version
        return m2

    def AddFile(self, filename: str, contents: str) -> "Module":
        return self._set_file(filename, contents, must_exist=False)

    def DeleteFile(self, filename: str) -> "Module":
        return self._set_file(filename, None, must_exist=True)

    def ReplaceFile(self, filename: str, contents: str) -> "Module":
        return self._set_file(filename, contents, must_exist=True)

    def _set_file(self, filename: str, contents: Optional[str], must_exist: bool) -> "Module":
        present = filename in self.Files
        if must_exist and not present:
            raise KeyError(
                f"{self.ModulePath}@{self.Version} does not have a file named {filename}"
            )
        if not must_exist and present:
            raise KeyError(
                f"{self.ModulePath}@{self.Version} already has a file named {filename}"
            )
        m2 = copy.copy(self)
        m2.Files = dict(self.Files)
        if contents is None:
            m2.Files.pop(filename, None)
        else:
            m2.Files[filename] = contents
        return m2


__all__ = ["Module"]
