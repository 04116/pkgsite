"""Python port of internal/testing/sample/sample.go.

Builds sample values of the types in :mod:`internal` for use in tests.
Mirrors the Go API surface. Documentation rendering requires Go AST
tooling that has no direct Python analogue; the Python port returns
plain ``Documentation`` placeholders that still satisfy callers that
only care about the metadata fields.
"""
from __future__ import annotations

import datetime
import os
from typing import Any, Dict, List, Optional


ModulePath = "github.com/valid/module_name"
RepositoryURL = "https://github.com/valid/module_name"
VersionString = "v1.0.0"
LicenseType = "MIT"
LicenseFilePath = "LICENSE"
PackageName = "foo"
Suffix = "foo"
PackagePath = f"{ModulePath}/{Suffix}"
V1Path = PackagePath
ReadmeFilePath = "README.md"
ReadmeContents = "readme"


try:
    from internal import All as _All
except ImportError:
    _All = "all"


GOOS = _All
GOARCH = _All


DocContents = (
    "// Package p is a package.\n"
    "//\n"
    "// Links\n"
    "//\n"
    "// - pkg.go.dev, https://pkg.go.dev\n"
    "package p\n"
    "var V int\n"
)


def NowTruncated() -> datetime.datetime:
    """``time.Now()`` truncated to microsecond precision (matches Postgres)."""
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=(
        datetime.datetime.now(datetime.timezone.utc).microsecond
    ))


CommitTime = NowTruncated()


# ----------------------------------------------------------------------
# Symbol fixtures
# ----------------------------------------------------------------------


def _SymbolMeta(**kw: Any) -> Any:
    try:
        from internal import SymbolMeta  # type: ignore
        return SymbolMeta(**kw)
    except (ImportError, TypeError):
        return type("SymbolMeta", (), {**kw})()


def _Symbol(SymbolMeta: Any, GOOS: str, GOARCH: str, Children: Optional[List[Any]] = None) -> Any:
    try:
        from internal import Symbol  # type: ignore
        s = Symbol(SymbolMeta=SymbolMeta, GOOS=GOOS, GOARCH=GOARCH)
        if Children:
            try:
                s.Children = list(Children)
            except AttributeError:
                pass
        return s
    except (ImportError, TypeError):
        return type("Symbol", (), {
            "SymbolMeta": SymbolMeta, "GOOS": GOOS, "GOARCH": GOARCH,
            "Children": list(Children or []),
        })()


Constant = _Symbol(
    _SymbolMeta(Name="Constant", Synopsis="const Constant",
                 Section="Constants", Kind="Constant"),
    GOOS, GOARCH,
)
Variable = _Symbol(
    _SymbolMeta(Name="Variable", Synopsis="var Variable",
                 Section="Variables", Kind="Variable"),
    GOOS, GOARCH,
)
Function = _Symbol(
    _SymbolMeta(Name="Function", Synopsis="func Function() error",
                 Section="Functions", Kind="Function"),
    GOOS, GOARCH,
)
FunctionNew = _Symbol(
    _SymbolMeta(Name="New", Synopsis="func New() *Type",
                 Section="Types", Kind="Function", ParentName="Type"),
    GOOS, GOARCH,
)
Field = _SymbolMeta(Name="Type.Field", Synopsis="field",
                    Section="Types", Kind="Field", ParentName="Type")
Method = _SymbolMeta(Name="Type.Method", Synopsis="method",
                     Section="Types", Kind="Method", ParentName="Type")
Type = _Symbol(
    _SymbolMeta(Name="Type", Synopsis="type Type struct",
                 Section="Types", Kind="Type"),
    GOOS, GOARCH,
    Children=[FunctionNew.SymbolMeta if hasattr(FunctionNew, "SymbolMeta") else FunctionNew,
                Field, Method],
)


API = [Constant, Variable, Function, Type]


# ----------------------------------------------------------------------
# Module + Unit builders
# ----------------------------------------------------------------------


def _new(name: str, **kw: Any) -> Any:
    """Create an :mod:`internal` type if available, else a struct-like stand-in."""
    try:
        import internal as _internal
        cls = getattr(_internal, name)
        return cls(**kw)
    except (ImportError, AttributeError, TypeError):
        return type(name, (), kw)()


def Documentation(goos: str, goarch: str, file_contents: str) -> Any:
    return DocumentationWithTest(goos, goarch, file_contents, "")


def DocumentationWithTest(goos: str, goarch: str, file_contents: str,
                              test_file_contents: str) -> Any:
    files: Dict[str, str] = {"sample.go": file_contents}
    if test_file_contents:
        files["sample_test.go"] = test_file_contents
    return _new(
        "Documentation",
        GOOS=goos, GOARCH=goarch,
        Synopsis=f"This is a package synopsis for GOOS={goos}, GOARCH={goarch}",
        Source=b"",
    )


Doc = Documentation(GOOS, GOARCH, DocContents)


def LicenseMetadata() -> List[Any]:
    return [_new(
        "LicenseMetadata",
        Types=[LicenseType], FilePath=LicenseFilePath,
        Coverage=type("Coverage", (), {"Percent": 100.0, "Match": []})(),
    )]


def Licenses() -> List[Any]:
    return [_new(
        "License",
        Metadata=LicenseMetadata()[0],
        Contents=b"Lorem Ipsum",
        FilePath=LicenseFilePath,
        Types=[LicenseType],
    )]


def Imports() -> List[str]:
    return ["fmt", "path/to/bar"]


def NonRedistributableLicense() -> Any:
    return _new(
        "License",
        Metadata=_new(
            "LicenseMetadata",
            FilePath="NONREDIST_LICENSE", Types=["UNKNOWN"],
        ),
        Contents=b"unknown",
        FilePath="NONREDIST_LICENSE", Types=["UNKNOWN"],
    )


def ModuleInfo(module_path: str, version_string: str) -> Any:
    return _new(
        "ModuleInfo",
        ModulePath=module_path, Version=version_string,
        CommitTime=CommitTime, IsRedistributable=True, HasGoMod=True,
        LatestVersion=version_string,
    )


def UnitMeta(path: str, module_path: str, version: str, name: str,
              module_is_redistributable: bool) -> Any:
    return _new(
        "UnitMeta",
        Path=path, Name=name,
        ModulePath=module_path, Version=version,
        CommitTime=NowTruncated(), IsRedistributable=module_is_redistributable,
        LatestVersion=version,
    )


def UnitEmpty(path: str, module_path: str, version: str) -> Any:
    return _new(
        "Unit",
        UnitMeta=UnitMeta(path, module_path, version, "", True),
        IsRedistributable=True, Licenses=LicenseMetadata(),
        Path=path, Name="",
    )


def UnitForPackage(path: str, module_path: str, version: str, name: str,
                       is_redistributable: bool) -> Any:
    imps = Imports()
    return _new(
        "Unit",
        UnitMeta=UnitMeta(path, module_path, version, name, is_redistributable),
        IsRedistributable=is_redistributable, Licenses=LicenseMetadata(),
        Documentation=[Documentation(GOOS, GOARCH, DocContents)],
        LicenseContents=Licenses(),
        Imports=imps, NumImports=len(imps),
        Path=path, Name=name,
    )


def UnitForModuleRoot(m: Any) -> Any:
    u = _new(
        "Unit",
        UnitMeta=UnitMeta(getattr(m, "ModulePath", ""),
                            getattr(m, "ModulePath", ""),
                            getattr(m, "Version", ""), "",
                            bool(getattr(m, "IsRedistributable", True))),
        IsRedistributable=bool(getattr(m, "IsRedistributable", True)),
        Licenses=LicenseMetadata(), LicenseContents=Licenses(),
        Path=getattr(m, "ModulePath", ""),
    )
    try:
        u.Readme = _new("Readme", Filepath=ReadmeFilePath, Contents=ReadmeContents)
    except AttributeError:
        pass
    return u


def AddUnit(m: Any, u: Any) -> None:
    units = getattr(m, "Units", None)
    if units is None:
        m.Units = [u]
        return
    for e in units:
        if getattr(e, "Path", "") == getattr(u, "Path", ""):
            raise ValueError(f"module already has path {e.Path!r}")
    units.append(u)


def AddPackage(m: Any, pkg: Any) -> Any:
    AddUnit(m, UnitForPackage(pkg.Path, m.ModulePath, m.Version, pkg.Name,
                                  pkg.IsRedistributable))
    min_len = len(m.ModulePath)
    pth = pkg.Path
    while len(pth) > min_len:
        if not any(getattr(u, "Path", "") == pth for u in m.Units):
            AddUnit(m, UnitEmpty(pth, m.ModulePath, m.Version))
        pth = os.path.dirname(pth)
    return m


def AddLicense(m: Any, lic: Any) -> None:
    licenses_list = getattr(m, "Licenses", []) or []
    licenses_list.append(lic)
    m.Licenses = licenses_list
    file_path = getattr(lic, "FilePath", "") or getattr(getattr(lic, "Metadata", None), "FilePath", "")
    folder = os.path.dirname(file_path)
    for u in getattr(m, "Units", []):
        suffix = (u.Path or "")[len(m.ModulePath) + 1:] if u.Path.startswith(m.ModulePath + "/") else u.Path
        if suffix == folder:
            u.Licenses = (u.Licenses or []) + [getattr(lic, "Metadata", lic)]
            u.LicenseContents = (getattr(u, "LicenseContents", []) or []) + [lic]


def ReplaceLicense(m: Any, lic: Any) -> None:
    def _replace(lst: List[Any]) -> None:
        for i, l in enumerate(lst):
            if getattr(l, "FilePath", "") == getattr(lic, "FilePath", ""):
                lst[i] = lic
    _replace(getattr(m, "Licenses", []) or [])
    for u in getattr(m, "Units", []):
        for i, lm in enumerate(getattr(u, "Licenses", []) or []):
            if getattr(lm, "FilePath", "") == getattr(lic, "FilePath", ""):
                u.Licenses[i] = getattr(lic, "Metadata", lic)
        _replace(getattr(u, "LicenseContents", []) or [])


def PackageMeta(full_path: str) -> Any:
    return _new(
        "PackageMeta",
        Path=full_path, IsRedistributable=True,
        Name=os.path.basename(full_path),
        Synopsis=getattr(Doc, "Synopsis", ""),
        Licenses=LicenseMetadata(),
    )


def DefaultVersionMap() -> Any:
    return _new(
        "VersionMap",
        ModulePath=ModulePath,
        RequestedVersion=VersionString,
        ResolvedVersion=VersionString,
        Status=200, GoModPath="", Error="",
    )


def _construct_full_path(module_path: str, suffix: str) -> str:
    try:
        from internal.stdlib import ModulePath as _StdlibMP
    except (ImportError, AttributeError):
        _StdlibMP = "std"
    if module_path != _StdlibMP:
        return os.path.join(module_path, suffix).replace("\\", "/")
    return suffix


def Module(module_path: str, version: str, *suffixes: str) -> Any:
    mi = ModuleInfo(module_path, version)
    try:
        from internal import Module as _Module
        m = _Module(ModuleInfo=mi, Licenses=Licenses())
    except (ImportError, TypeError):
        m = type("Module", (), {
            "ModulePath": module_path, "Version": version,
            "IsRedistributable": True, "ModuleInfo": mi,
            "Licenses": Licenses(),
        })()
    m.Units = [UnitForModuleRoot(mi)]
    for s in suffixes:
        fp = _construct_full_path(module_path, s)
        lp = UnitForPackage(fp, module_path, VersionString, os.path.basename(fp),
                                 getattr(m, "IsRedistributable", True))
        if s:
            AddPackage(m, lp)
        else:
            u = UnitForPackage(lp.Path, module_path, version, lp.Name,
                                  getattr(lp, "IsRedistributable", True))
            m.Units[0].Documentation = u.Documentation
            m.Units[0].Name = u.Name
    for u in m.Units:
        u.LicenseContents = m.Licenses
    return m


def DefaultModule() -> Any:
    fp = _construct_full_path(ModulePath, Suffix)
    return AddPackage(Module(ModulePath, VersionString),
                          UnitForPackage(fp, ModulePath, VersionString,
                                              os.path.basename(fp), True))


LicenseCmpOpts: List[Any] = []  # not meaningful without go-cmp


__all__ = [
    "ModulePath", "RepositoryURL", "VersionString", "CommitTime",
    "LicenseType", "LicenseFilePath", "PackageName", "Suffix",
    "PackagePath", "V1Path", "ReadmeFilePath", "ReadmeContents",
    "GOOS", "GOARCH", "Doc", "API", "DocContents",
    "Constant", "Variable", "Function", "FunctionNew", "Type",
    "Field", "Method",
    "LicenseCmpOpts",
    "NowTruncated", "DefaultModule", "Module",
    "UnitForModuleRoot", "UnitForPackage", "AddPackage", "PackageMeta",
    "ModuleInfo", "DefaultVersionMap", "AddUnit",
    "NonRedistributableLicense", "AddLicense", "ReplaceLicense",
    "UnitEmpty", "UnitMeta", "Documentation", "DocumentationWithTest",
    "LicenseMetadata", "Licenses", "Imports",
]
