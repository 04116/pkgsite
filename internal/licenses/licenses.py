"""Python port of internal/licenses/licenses.go.

Pure parts (constants, ``Metadata``, ``License``, ``Redistributable``,
``AcceptedLicenses``, file-name lists, ``isVendoredFile``,
``WhichFiles``) are implemented. The ``Detector`` reads files from a
filesystem-like object using the ``FileNames`` allow-list, but
``DetectFile`` is a stub because the underlying ``licensecheck``
classifier has no Python equivalent shipped with this repo.
"""
from __future__ import annotations

import dataclasses
import os
from typing import Any, Callable, Dict, List, Optional, Tuple

# ``exceptions.py`` and ``exceptions.gen.py`` cannot be imported with a
# normal ``import`` because the directory ``exceptions/`` shadows
# ``exceptions.py`` (Python prefers packages) and ``exceptions.gen``
# contains a dot. We load them dynamically.
ignoreFiles: Dict[str, bool] = {}
exceptionTypes: Dict[str, List[str]] = {}


def _load_sibling(filename: str, attrs: Dict[str, Any]) -> None:
    import importlib.util
    import os.path
    here = os.path.dirname(__file__)
    spec = importlib.util.spec_from_file_location(
        f"internal.licenses._sibling_{filename.replace('.', '_')}",
        os.path.join(here, filename),
    )
    if spec is None or spec.loader is None:
        return
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    for name, target in attrs.items():
        target.update(getattr(mod, name, {}))


_load_sibling("exceptions.py", {"ignoreFiles": ignoreFiles})
_load_sibling("exceptions.gen.py", {"exceptionTypes": exceptionTypes})


coverageThreshold = 75
unknownLicenseType = "UNKNOWN"

maxLicenseSize = 1 << 20  # 1MB; Go uses modzip.MaxLICENSE


# ---- enums ----------------------------------------------------------------

class WhichFiles(int):
    pass


RootFiles = WhichFiles(0)
NonRootFiles = WhichFiles(1)
AllFiles = WhichFiles(2)


# ---- data ----------------------------------------------------------------


@dataclasses.dataclass
class Coverage:
    """Mirrors ``licensecheck.Coverage`` shape (Percent + Match list)."""
    Percent: float = 0.0
    Match: List[Any] = dataclasses.field(default_factory=list)


@dataclasses.dataclass
class Metadata:
    Types: List[str] = dataclasses.field(default_factory=list)
    FilePath: str = ""
    Coverage: Coverage = dataclasses.field(default_factory=Coverage)


@dataclasses.dataclass
class License:
    Metadata: Optional[Metadata] = None
    Contents: bytes = b""

    def RemoveNonRedistributableData(self) -> None:
        types = self.Metadata.Types if self.Metadata else []
        if not Redistributable(types):
            self.Contents = b""


@dataclasses.dataclass
class AcceptedLicenseInfo:
    Name: str = ""
    URL: str = ""


# ---- constants -----------------------------------------------------------


FileNames: List[str] = [
    "COPYING", "COPYING.md", "COPYING.markdown", "COPYING.txt",
    "COPYING.LESSER", "COPYING.LESSER.md", "COPYING.LESSER.markdown",
    "COPYING.LESSER.txt",
    "LICENCE", "LICENCE.md", "LICENCE.markdown", "LICENCE.txt",
    "LICENSE", "LICENSE.md", "LICENSE.markdown", "LICENSE.txt",
    "LICENSE-2.0.txt", "LICENCE-2.0.txt",
    "LICENSE-APACHE", "LICENCE-APACHE",
    "LICENSE-APACHE-2.0.txt", "LICENCE-APACHE-2.0.txt",
    "LICENSE-MIT", "LICENCE-MIT",
    "LICENSE.MIT", "LICENCE.MIT",
    "LICENSE.code", "LICENCE.code",
    "LICENSE.docs", "LICENCE.docs",
    "LICENSE.rst", "LICENCE.rst",
    "MIT-LICENSE", "MIT-LICENCE",
    "MIT-LICENSE.md", "MIT-LICENCE.md",
    "MIT-LICENSE.markdown", "MIT-LICENCE.markdown",
    "MIT-LICENSE.txt", "MIT-LICENCE.txt",
    "MIT_LICENSE", "MIT_LICENCE",
    "UNLICENSE", "UNLICENCE",
]


standardRedistributableLicenseTypes: List[str] = [
    "AFL-3.0", "AGPL-3.0", "AGPL-3.0-only", "AGPL-3.0-or-later",
    "Apache-1.1", "Apache-2.0", "Artistic-2.0", "BlueOak-1.0.0",
    "0BSD", "BSD-1-Clause", "BSD-2-Clause", "BSD-2-Clause-Patent",
    "BSD-2-Clause-Views", "BSD-3-Clause", "BSD-3-Clause-Clear",
    "BSD-3-Clause-LBNL", "BSD-3-Clause-Open-MPI", "BSD-4-Clause",
    "BSD-4-Clause-UC", "BSL-1.0",
    "CC-BY-3.0", "CC-BY-4.0", "CC-BY-SA-3.0", "CC-BY-SA-4.0",
    "CECILL-2.1", "CC0-1.0",
    "EPL-1.0", "EPL-2.0", "EUPL-1.1", "EUPL-1.2",
    "GPL-2.0", "GPL-2.0-only", "GPL-2.0-or-later",
    "GPL-3.0", "GPL-3.0-only", "GPL-3.0-or-later",
    "HPND", "ICU", "ISC", "JSON",
    "LGPL-2.1", "LGPL-2.1-or-later", "LGPL-3.0", "LGPL-3.0-or-later",
    "MIT", "MIT-0", "MPL-2.0", "MPL-2.0-no-copyleft-exception",
    "MulanPSL-2.0", "NIST-PD", "NIST-PD-fallback", "NCSA",
    "OpenSSL", "OSL-3.0", "PostgreSQL", "Python-2.0",
    "Unlicense", "UPL-1.0", "Zlib",
]


licenseURLOverrides: Dict[str, str] = {
    "HPND": "https://opensource.org/license/historical-php",
}


ignorableLicenseTypes: Dict[str, bool] = {
    "CC-Notice": True,
    "GooglePatentClause": True,
    "GooglePatentsFile": True,
    "blessing": True,
    "OFL-1.1": True,
}


nonOSILicenses: Dict[str, bool] = {
    "AGPL-3.0-only": True, "AGPL-3.0-or-later": True,
    "BlueOak-1.0.0": True,
    "BSD-2-Clause-Views": True, "BSD-3-Clause-Clear": True,
    "BSD-3-Clause-LBNL": True, "BSD-3-Clause-Open-MPI": True,
    "BSD-4-Clause": True,
    "CC-BY-3.0": True, "CC-BY-4.0": True,
    "CC-BY-SA-3.0": True, "CC-BY-SA-4.0": True, "CC0-1.0": True,
    "GPL-2.0-only": True, "GPL-2.0-or-later": True,
    "GPL-3.0-only": True, "GPL-3.0-or-later": True,
    "LGPL-2.1-or-later": True, "LGPL-3.0-or-later": True,
    "MPL-2.0-no-copyleft-exception": True,
    "NIST-PD": True, "NIST-PD-fallback": True,
    "JSON": True, "OpenSSL": True, "UPL-1.0": True,
}


redistributableLicenseTypes: Dict[str, bool] = {}
for _t in standardRedistributableLicenseTypes:
    redistributableLicenseTypes[_t] = True
redistributableLicenseTypes["Freetype"] = True


fileNamesLowercase: Dict[str, bool] = {f.lower(): True for f in FileNames}


OmitExceptions = False


# ---- AcceptedLicenses ----------------------------------------------------


def AcceptedLicenses() -> List[AcceptedLicenseInfo]:
    out: List[AcceptedLicenseInfo] = []
    for ident in standardRedistributableLicenseTypes:
        if ident in licenseURLOverrides:
            link = licenseURLOverrides[ident]
        elif nonOSILicenses.get(ident):
            link = f"https://spdx.org/licenses/{ident}.html"
        else:
            link = f"https://opensource.org/licenses/{ident}"
        out.append(AcceptedLicenseInfo(Name=ident, URL=link))
    out.sort(key=lambda x: x.Name)
    return out


# ---- Redistributable -----------------------------------------------------


def Redistributable(license_types: List[str]) -> bool:
    saw_redist = False
    for t in license_types:
        if ignorableLicenseTypes.get(t):
            continue
        if not redistributableLicenseTypes.get(t):
            return False
        saw_redist = True
    return saw_redist


# ---- isVendoredFile ------------------------------------------------------


def isVendoredFile(name: str) -> bool:
    if name.startswith("vendor/"):
        offset = len("vendor/")
    else:
        idx = name.find("/vendor/")
        if idx < 0:
            return False
        offset = idx + len("/vendor/")
    return "/" in name[offset:]


# ---- Detector ------------------------------------------------------------


@dataclasses.dataclass
class Detector:
    modulePath: str = ""
    version: str = ""
    fsys: Any = None
    logf: Optional[Callable[..., None]] = None
    moduleRedist: bool = False
    moduleLicenses: List[License] = dataclasses.field(default_factory=list)
    allLicenses: Optional[List[License]] = None
    licsByDir: Dict[str, List[License]] = dataclasses.field(default_factory=dict)

    def ModuleIsRedistributable(self) -> bool:
        return self.moduleRedist

    def ModuleLicenses(self) -> List[License]:
        return self.moduleLicenses

    def AllLicenses(self) -> List[License]:
        if self.allLicenses is None:
            self._compute_all_license_info()
        return self.allLicenses or []

    def PackageInfo(self, directory: str) -> Tuple[bool, List[License]]:
        clean = os.path.normpath(directory).replace(os.sep, "/")
        if clean.startswith("/") or clean.startswith(".."):
            return False, []
        if self.allLicenses is None:
            self._compute_all_license_info()
        lics: List[License] = []
        for prefix, plics in self.licsByDir.items():
            if (clean + "/").startswith(prefix + "/"):
                lics.extend(plics)
        ltypes = _types(lics)
        is_redist = self.ModuleIsRedistributable() and (not ltypes or Redistributable(ltypes))
        return is_redist, lics + list(self.moduleLicenses)

    def _compute_module_info(self) -> None:
        self.moduleLicenses = self._detect_files(self._paths(RootFiles))
        self.moduleRedist = Redistributable(_types(self.moduleLicenses))

    def _compute_all_license_info(self) -> None:
        self.allLicenses = list(self.moduleLicenses)
        non_root = self._detect_files(self._paths(NonRootFiles))
        self.allLicenses.extend(non_root)
        self.licsByDir = {}
        for lic in non_root:
            prefix = os.path.dirname(lic.Metadata.FilePath if lic.Metadata else "") or "."
            self.licsByDir.setdefault(prefix, []).append(lic)

    def _paths(self, which: WhichFiles) -> List[str]:
        if self.fsys is None:
            return []
        # ``self.fsys`` is expected to be a directory path string for the
        # Python port; the Go version uses an ``fs.FS``.
        out: List[str] = []
        if not isinstance(self.fsys, str):
            return []
        for root, _dirs, files in os.walk(self.fsys):
            for name in files:
                if not fileNamesLowercase.get(name.lower()):
                    continue
                rel = os.path.relpath(os.path.join(root, name), self.fsys)
                rel = rel.replace(os.sep, "/")
                if ignoreFiles.get(f"{self.modulePath} {rel}"):
                    continue
                if which == RootFiles and "/" in rel:
                    continue
                if which == NonRootFiles and "/" not in rel:
                    continue
                if isVendoredFile(rel):
                    continue
                out.append(rel)
        return sorted(out)

    def _detect_files(self, paths: List[str]) -> List[License]:
        lics: List[License] = []
        for p in paths:
            data, err = self._read_file(p)
            if err is not None:
                if self.logf:
                    self.logf("reading file %s: %v", p, err)
                lics.append(License(
                    Metadata=Metadata(Types=[unknownLicenseType], FilePath=p),
                ))
                continue
            types, cov = DetectFile(data, p, self.logf)
            lics.append(License(
                Metadata=Metadata(Types=types, FilePath=p, Coverage=cov),
                Contents=data,
            ))
        return lics

    def _read_file(self, pathname: str) -> Tuple[bytes, Optional[BaseException]]:
        if not isinstance(self.fsys, str):
            return b"", RuntimeError("Detector.fsys must be a directory path")
        try:
            full = os.path.join(self.fsys, pathname)
            size = os.path.getsize(full)
            if size > maxLicenseSize:
                return b"", RuntimeError(
                    f"file size {size} exceeds max license size {maxLicenseSize}"
                )
            with open(full, "rb") as fh:
                return fh.read(maxLicenseSize), None
        except BaseException as e:
            return b"", e


def NewDetector(modulePath: str, version: str, _zr: Any,
                 logf: Optional[Callable[..., None]]) -> Detector:
    """Deprecated in Go; kept for parity. ``_zr`` is ignored in the Python port."""
    return NewDetectorFS(modulePath, version, None, logf)


def NewDetectorFS(modulePath: str, version: str, fsys: Any,
                   logf: Optional[Callable[..., None]]) -> Detector:
    if logf is None:
        def logf(*_a, **_kw):  # noqa: E306
            return None
    d = Detector(modulePath=modulePath, version=version, fsys=fsys, logf=logf)
    d._compute_module_info()
    return d


def DetectFile(_contents: bytes, filename: str,
               logf: Optional[Callable[..., None]]) -> Tuple[List[str], Coverage]:
    """Classifier is not ported; mirror Go's "unrecognized" path.

    The Go implementation returns ``[unknownLicenseType]`` whenever the
    license classifier cannot match the contents above the coverage
    threshold; we always fall through to that branch.
    """
    if logf is not None:
        logf("%s license classifier is not implemented in the Python port", filename)
    return [unknownLicenseType], Coverage()


def RemoveNonRedistributableData(lic: License) -> None:
    lic.RemoveNonRedistributableData()


def _types(lics: List[License]) -> List[str]:
    out: List[str] = []
    for lic in lics:
        if lic.Metadata:
            out.extend(lic.Metadata.Types)
    return out


def types(lics: List[License]) -> List[str]:
    return _types(lics)
