"""Python port of internal/testing/pagecheck/pagecheck.go.

HTML checkers for the discovery site pages, built on top of
:mod:`internal.testing.htmlcheck`.
"""
from __future__ import annotations

import dataclasses
import os
import re
from typing import Optional

from internal.testing.htmlcheck import (
    Checker,
    HasAttr as attr,
    HasExactText as exactText,
    HasHref as href,
    HasText as text,
    In as _in,
    NotIn as _notIn,
)


@dataclasses.dataclass
class Page:
    ModulePath: str = ""
    Suffix: str = ""
    Version: str = ""
    FormattedVersion: str = ""
    Title: str = ""
    LicenseType: str = ""
    LicenseFilePath: str = ""
    IsLatestMinor: bool = False
    MissingInMinor: bool = False
    IsLatestMajor: bool = False
    LatestLink: str = ""
    LatestMajorVersion: str = ""
    LatestMajorVersionLink: str = ""
    UnitURLFormat: str = ""
    ModuleURL: str = ""
    CommitTime: str = ""


def UnitHeader(p: Page, versioned_url: bool, is_package: bool) -> Checker:
    url_path = _unit_url_path(p, versioned_url)
    cur_breadcrumb = os.path.basename(p.Suffix) if p.Suffix else p.ModulePath
    license_text = p.LicenseType or "not legal advice"
    license_link = url_path + "?tab=licenses" if p.LicenseType else "/license-policy"

    imports_details: Optional[Checker] = None
    if is_package:
        imports_details = _in(
            "",
            _in(
                '[data-test-id="UnitHeader-imports"]',
                _in(
                    "a",
                    href(url_path + "?tab=imports"),
                    text(r"Imports: [0-9]+\+?"),
                ),
            ),
            _in(
                '[data-test-id="UnitHeader-importedby"]',
                _in(
                    "a",
                    href(url_path + "?tab=importedby"),
                    text(r"Imported by: [0-9]+\+?"),
                ),
            ),
        )

    if p.IsLatestMajor:
        major_banner: Checker = _notIn('[data-test-id="UnitHeader-majorVersionBanner"]')
    else:
        major_banner = _in(
            '[data-test-id="UnitHeader-majorVersionBanner"]',
            text("The highest tagged major version is"),
            _in("a", href(p.LatestMajorVersionLink), text(p.LatestMajorVersion)),
        )

    return _in(
        "",
        _version_badge(p),
        _in('[data-test-id="UnitHeader-breadcrumbCurrent"]', text(cur_breadcrumb)),
        _in('[data-test-id="UnitHeader-title"]', text(p.Title)),
        major_banner,
        _in(
            '[data-test-id="UnitHeader-version"]',
            _in("a", href("?tab=versions"),
                  text(r"Version:\s+" + re.escape(p.FormattedVersion))),
        ),
        _in('[data-test-id="UnitHeader-commitTime"]', text(p.CommitTime)),
        _in(
            '[data-test-id="UnitHeader-licenses"]',
            _in("a", href(license_link), text(license_text)),
        ),
        imports_details,
    )


def UnitReadme() -> Checker:
    return _in(".UnitReadme",
                _in('[data-test-id="Unit-readmeContent"]', text("readme")))


def UnitDoc() -> Checker:
    return _in(".Documentation", text("Overview"))


def UnitDirectories(first_href: str = "", first_text: str = "") -> Checker:
    link: Optional[Checker] = None
    if first_href:
        link = _in('[data-test-id="UnitDirectories-table"] a',
                     href(first_href), exactText(first_text))
    return _in(
        "",
        _in("th:nth-child(1)", text("^Path$")),
        _in("th:nth-child(2)", text("^Synopsis$")),
        link,
    )


def CanonicalURLPath(path_str: str) -> Checker:
    return _in(".js-canonicalURLPath", attr("data-canonical-url-path", path_str))


def SubdirectoriesDetails(first_href: str = "", first_text: str = "") -> Checker:
    link: Optional[Checker] = None
    if first_href:
        link = _in("table.Directories a", href(first_href), exactText(first_text))
    return _in(
        "",
        _in("th:nth-child(1)", text("^Path$")),
        _in("th:nth-child(2)", text("^Synopsis$")),
        link,
    )


def LicenseDetails(ltype: str, body_substring: str, source: str) -> Checker:
    return _in(
        "",
        _in(
            ".License",
            text(re.escape(ltype)),
            text("This is not legal advice"),
            _in("a", href("/license-policy"), exactText("Read disclaimer.")),
            _in(".License-contents", text(re.escape(body_substring))),
        ),
        _in(".License-source", exactText("Source: " + source)),
    )


def _version_badge(p: Page) -> Checker:
    cls = "DetailsHeader-badge"
    if p.MissingInMinor:
        cls += "--notAtLatest"
    elif p.IsLatestMinor:
        cls += "--latest"
    else:
        cls += "--goToLatest"
    return _in(
        '[data-test-id="UnitHeader-minorVersionBanner"]',
        attr("class", r"\b" + re.escape(cls) + r"\b"),
        _in("a", href(p.LatestLink), text("Go to latest")),
    )


def _unit_url_path(p: Page, versioned: bool) -> str:
    v = f"@{p.Version}" if versioned else ""
    return p.UnitURLFormat % v if "%" in p.UnitURLFormat else p.UnitURLFormat + v


__all__ = [
    "Page",
    "UnitHeader",
    "UnitReadme",
    "UnitDoc",
    "UnitDirectories",
    "CanonicalURLPath",
    "SubdirectoriesDetails",
    "LicenseDetails",
]
