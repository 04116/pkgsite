"""Python port of internal/frontend/main.go.

The full Go implementation depends on Go's AST tooling
(``internal/godoc/dochtml``) which has no Python equivalent. The
Python port provides the ``MainDetails`` data class and the helper
``cleanDocumentation``/``readmeContent`` plumbing, with the parts that
require AST rendering surfaced as :class:`NotImplementedError`.
"""
from __future__ import annotations

import dataclasses
import logging
from typing import Any, List, Optional

import internal as _internal
from internal.frontend.breadcrumb import link
from internal.frontend.directory import Directory
from internal.frontend.doc import File, sourceFiles
from internal.frontend.license import LicenseMetadata, transformLicenseMetadata
from internal.frontend.markdown import ProcessReadme, processReadme
from internal.frontend.readme import Heading, Readme
from internal.frontend.versions import LinkVersion
from internal import version as _version


_log = logging.getLogger("pkgsite.frontend.main")


@dataclasses.dataclass
class MainDetails:
    Directories: List[Directory] = dataclasses.field(default_factory=list)
    Licenses: List[LicenseMetadata] = dataclasses.field(default_factory=list)
    NumImports: str = ""
    CommitTime: str = ""
    Readme: str = ""
    ReadmeOutline: List[Heading] = dataclasses.field(default_factory=list)
    ReadmeLinks: List[link] = dataclasses.field(default_factory=list)
    DocLinks: List[link] = dataclasses.field(default_factory=list)
    ModuleReadmeLinks: List[link] = dataclasses.field(default_factory=list)
    ImportedByCount: str = ""
    DocBody: str = ""
    DocOutline: str = ""
    MobileOutline: str = ""
    IsPackage: bool = False
    DocSynopsis: str = ""
    GOOS: str = ""
    GOARCH: str = ""
    BuildContexts: List[Any] = dataclasses.field(default_factory=list)
    SourceFiles: List[File] = dataclasses.field(default_factory=list)
    RepositoryURL: str = ""
    SourceURL: str = ""
    ExpandReadme: bool = False
    ModFileURL: str = ""
    IsTaggedVersion: bool = False
    IsStableVersion: bool = False
    IsRedistributable: bool = False


def cleanDocumentation(docs: Optional[List[Any]]) -> List[Any]:
    if not docs:
        return docs or []
    build_all = getattr(_internal, "BuildContextAll", None)
    if len(docs) > 1 and build_all is not None:
        try:
            if docs[0].BuildContext() == build_all:
                return docs[:1]
        except BaseException:
            pass
    if len(docs) == 1 and getattr(docs[0], "GOOS", "") == "linux" and getattr(docs[0], "GOARCH", "") == "amd64":
        all_const = getattr(_internal, "All", "all")
        try:
            docs[0].GOOS = all_const
            docs[0].GOARCH = all_const
        except (AttributeError, dataclasses.FrozenInstanceError):
            pass
    return docs


def readmeContent(ctx: Any, unit: Any) -> Readme:
    if not getattr(unit, "IsRedistributable", True):
        return Readme()
    r, err = ProcessReadme(ctx, unit)
    if err is not None:
        _log.warning("readmeContent: %s", err)
        return Readme()
    return r


def fetchMainDetails(ctx: Any, ds: Any, um: Any, requestedVersion: str,
                       expandReadme: bool, bc: Any) -> MainDetails:
    """Render a unit's main page details.

    Native Go-doc rendering is delegated to :func:`getHTML`, which
    shells out to the locally-installed ``go`` toolchain. README,
    directory tree and import metadata are fully populated from the
    DataSource.
    """
    if not hasattr(ds, "GetUnit"):
        # Without a DataSource we can still render via ``go doc``.
        doc_parts = getHTML(ctx, um, None, {}, bc)
        return MainDetails(
            ExpandReadme=expandReadme,
            IsRedistributable=bool(getattr(um, "IsRedistributable", False)),
            DocBody=getattr(doc_parts, "Body", "") if doc_parts else "",
            DocOutline=getattr(doc_parts, "Outline", "") if doc_parts else "",
            MobileOutline=getattr(doc_parts, "MobileOutline", "") if doc_parts else "",
        )
    fieldset = getattr(_internal, "WithMain", 0)
    unit = ds.GetUnit(ctx, um, fieldset, bc)
    from internal.frontend.directory import (
        getNestedModules, getSubdirectories, unitDirectories,
    )
    subdirs = getSubdirectories(um, getattr(unit, "Subdirectories", []), requestedVersion)
    nested = getNestedModules(ctx, ds, um, subdirs)
    readme = readmeContent(ctx, unit)
    docs = cleanDocumentation(list(getattr(unit, "Documentation", []) or []))
    doc = docs[0] if docs else None
    synopsis = ""
    goos = goarch = ""
    if doc is not None:
        synopsis = getattr(doc, "Synopsis", "")
        goos = getattr(doc, "GOOS", "")
        goarch = getattr(doc, "GOARCH", "")
    files = sourceFiles(unit, None)
    mod_links: List[link] = []
    if getattr(unit, "Path", "") != getattr(unit, "ModulePath", "") and getattr(unit, "IsRedistributable", False):
        if hasattr(ds, "GetModuleReadme"):
            try:
                mod_readme = ds.GetModuleReadme(ctx, unit.ModulePath, unit.Version)
            except BaseException as e:
                _log.warning("fetchMainDetails: GetModuleReadme: %s", e)
                mod_readme = None
            if mod_readme is not None:
                rm = processReadme(ctx, mod_readme, getattr(um, "SourceInfo", None))
                mod_links = rm.Links
    is_tagged = True
    is_stable = False
    try:
        ver_type = _version.ParseType(getattr(um, "Version", ""))
        is_tagged = ver_type != getattr(_version, "TypePseudo", "pseudo")
    except BaseException:
        is_tagged = True
    repo_url = ""
    source_url = ""
    mod_file_url = ""
    src_info = getattr(um, "SourceInfo", None)
    if src_info is not None:
        try:
            repo_url = src_info.RepoURL()
            source_url = src_info.DirectoryURL(
                _internal.Suffix(getattr(um, "Path", ""), getattr(um, "ModulePath", "")) if hasattr(_internal, "Suffix") else ""
            )
            mod_file_url = src_info.ModuleURL() + "/go.mod"
        except BaseException:
            pass
    doc_parts = getHTML(ctx, unit if unit is not None else um, None, {}, bc)
    doc_body = getattr(doc_parts, "Body", "") if doc_parts else ""
    doc_outline = getattr(doc_parts, "Outline", "") if doc_parts else ""
    mobile_outline = getattr(doc_parts, "MobileOutline", "") if doc_parts else ""
    return MainDetails(
        ExpandReadme=expandReadme,
        DocBody=doc_body,
        DocOutline=doc_outline,
        MobileOutline=mobile_outline,
        Directories=unitDirectories(list(subdirs) + list(nested)),
        Licenses=transformLicenseMetadata(getattr(unit, "Licenses", []) or []),
        CommitTime=str(getattr(um, "CommitTime", "")),
        Readme=readme.HTML,
        ReadmeOutline=readme.Outline,
        ReadmeLinks=readme.Links,
        ModuleReadmeLinks=mod_links,
        DocSynopsis=synopsis,
        GOOS=goos,
        GOARCH=goarch,
        BuildContexts=list(getattr(unit, "BuildContexts", []) or []),
        SourceFiles=files,
        RepositoryURL=repo_url,
        SourceURL=source_url,
        NumImports=str(getattr(unit, "NumImports", 0)),
        ImportedByCount=str(getattr(unit, "NumImportedBy", 0)),
        IsPackage=bool(getattr(unit, "IsPackage", lambda: False)()),
        ModFileURL=mod_file_url,
        IsTaggedVersion=is_tagged,
        IsStableVersion=is_stable,
        IsRedistributable=bool(getattr(unit, "IsRedistributable", False)),
    )


def getHTML(ctx: Any, unit: Any, docPkg: Any, nameToVersion: dict, bc: Any) -> Any:
    """Render Go documentation HTML.

    Native Go AST parsing is not available in Python, so this implementation
    shells out to the locally-installed ``go doc`` toolchain via
    :func:`internal.godoc.dochtml.Render`. If ``go`` is not on ``PATH`` the
    rendered HTML degrades to the synopsis only.
    """
    from internal.godoc.dochtml.dochtml import Render, RenderOptions

    class _Pkg:
        ImportPath = (
            getattr(unit, "Path", "")
            or getattr(getattr(unit, "ModuleInfo", None), "ModulePath", "")
        )
        Synopsis = (
            getattr(unit, "Synopsis", "")
            or (getattr(getattr(unit, "Documentation", [None])[0], "Synopsis", "") if getattr(unit, "Documentation", None) else "")
        )

    parts, err = Render(ctx, None, _Pkg(), RenderOptions())
    if err is not None or parts is None:
        _log.warning("getHTML: %s", err)
        return None
    return parts


missingDocReplacement = "<p>Documentation is missing.</p>"


__all__ = [
    "MainDetails",
    "File",
    "cleanDocumentation",
    "readmeContent",
    "fetchMainDetails",
    "getHTML",
    "missingDocReplacement",
]
