"""Happy-path tests for internal/frontend/markdown.py and friends."""
from __future__ import annotations

from internal.frontend.markdown import ProcessReadme, isMarkdown, processReadme
from internal.frontend.readme import Heading, Readme, sanitizeHTML
from internal.frontend.tabs import (
    TabSettings,
    tabImportedBy,
    tabImports,
    tabLicenses,
    tabMain,
    tabVersions,
    unitTabLookup,
    unitTabs,
)


class _ReadmeStub:
    def __init__(self, filepath: str, contents: str) -> None:
        self.Filepath = filepath
        self.Contents = contents


class _UnitStub:
    def __init__(self, readme=None) -> None:
        self.Readme = readme
        self.SourceInfo = None


def test_isMarkdown_recognises_md_and_markdown_extensions():
    assert isMarkdown("README.md") is True
    assert isMarkdown("README.markdown") is True
    assert isMarkdown("README") is False
    assert isMarkdown("LICENSE") is False


def test_processReadme_renders_plain_text_in_pre_block_when_not_markdown():
    r = _ReadmeStub("README", "hello & <world>")
    out = processReadme(None, r, None)
    assert "<pre" in out.HTML and "hello &amp; &lt;world&gt;" in out.HTML


def test_processReadme_returns_empty_readme_for_missing_input():
    out = processReadme(None, None, None)
    assert out.HTML == "" and out.Outline == [] and out.Links == []


def test_processReadme_converts_markdown_to_sanitized_html():
    r = _ReadmeStub("README.md", "# Title\n\nbody text\n")
    out = processReadme(None, r, None)
    assert "<h3" in out.HTML and "Title" in out.HTML
    assert "<script>" not in out.HTML


def test_processReadme_extracts_outline_from_markdown_headings():
    r = _ReadmeStub("README.md", "# Title\n\n## Sub\n\n## Links\n")
    out = processReadme(None, r, None)
    assert len(out.Outline) == 1
    titles = [h.Text for h in out.Outline[0].Children]
    assert titles == ["Sub", "Links"]


def test_processReadme_collects_links_from_links_section():
    r = _ReadmeStub(
        "README.md",
        "# Title\n\nbody\n\n## Links\n\n- [Go](https://golang.org/)\n- [Docs](https://pkg.go.dev/)\n",
    )
    out = processReadme(None, r, None)
    assert [(l.Href, l.Body) for l in out.Links] == [
        ("https://golang.org/", "Go"),
        ("https://pkg.go.dev/", "Docs"),
    ]


def test_ProcessReadme_wraps_unit_and_returns_readme_and_no_error():
    unit = _UnitStub(_ReadmeStub("README.md", "# heading\n"))
    out, err = ProcessReadme(None, unit)
    assert err is None and "<h3" in out.HTML


def test_sanitizeHTML_strips_unsafe_tags_and_attributes():
    out = sanitizeHTML(b"<script>bad()</script><p onclick=x>ok</p>")
    assert "<script>" not in out
    assert "onclick" not in out
    assert "ok" in out


def test_unitTabs_contains_all_named_tabs():
    names = [t.Name for t in unitTabs]
    assert tabMain in names and tabVersions in names and tabImports in names
    assert tabImportedBy in names and tabLicenses in names


def test_unitTabLookup_maps_each_tab_name_to_its_settings():
    assert unitTabLookup[tabVersions].TemplateName == "unit/versions"
    assert isinstance(unitTabLookup[tabMain], TabSettings)
