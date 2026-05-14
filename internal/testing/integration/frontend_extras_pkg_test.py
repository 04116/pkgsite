"""Happy-path tests for overview / doc / directory / playground ports."""
from __future__ import annotations

import asyncio
import dataclasses

from internal.frontend.directory import (
    Directory,
    DirectoryInfo,
    getSubdirectories,
    unitDirectories,
)
from internal.frontend.doc import File, fileSource, sourceFiles
from internal.frontend.overview import isMarkdown, translateHTML, translateLink


class _Readme:
    def __init__(self, filepath: str) -> None:
        self.Filepath = filepath


class _Info:
    def RawURL(self, p: str) -> str:
        return f"https://example.com/raw/{p}"

    def FileURL(self, p: str) -> str:
        return f"https://example.com/file/{p}"


def test_overview_isMarkdown_matches_md_and_markdown_extensions():
    assert isMarkdown("README.md") is True
    assert isMarkdown("README.markdown") is True
    assert isMarkdown("README") is False


def test_translateLink_rewrites_github_blob_to_raw_for_images():
    out = translateLink("https://github.com/o/r/blob/main/x.svg", _Info(), True,
                        _Readme("README.md"))
    assert out == "https://github.com/o/r/raw/main/x.svg"


def test_translateLink_joins_relative_paths_with_readme_directory():
    out = translateLink("img.png", _Info(), True, _Readme("docs/README.md"))
    assert out == "https://example.com/raw/docs/img.png"


def test_translateLink_returns_fragment_for_anchor_only_links():
    out = translateLink("#sec", _Info(), False, _Readme("README.md"))
    assert out == "#readme-sec"


def test_translateLink_returns_empty_for_non_github_absolute_urls():
    out = translateLink("https://example.com/foo.png", _Info(), True,
                        _Readme("README.md"))
    assert out == ""


def test_translateHTML_rewrites_img_src_attributes():
    out, err = translateHTML(b"<p><img src=\"a.png\" alt=\"a\"></p>", _Info(),
                              _Readme("docs/README.md"))
    assert err is None
    assert b"https://example.com/raw/docs/a.png" in out


def test_fileSource_returns_module_version_path_for_external_module():
    assert (
        fileSource("example.com/m", "v1.2.3", "main.go")
        == "example.com/m@v1.2.3/main.go"
    )


def test_fileSource_returns_go_googlesource_path_for_stdlib():
    out = fileSource("std", "v1.21.0", "src/fmt/print.go")
    assert "go.googlesource.com/go" in out and "src/fmt/print.go" in out


def test_sourceFiles_returns_empty_list_without_godoc_package():
    assert sourceFiles(None, None) == []


def test_File_dataclass_initialises_with_default_empty_strings():
    f = File()
    assert f.Name == "" and f.URL == ""


def test_unitDirectories_returns_empty_for_no_input():
    assert unitDirectories([]) == []


def test_unitDirectories_groups_subdirectories_under_common_prefix():
    items = [
        DirectoryInfo(Suffix="cmd/tool"),
        DirectoryInfo(Suffix="cmd/util"),
    ]
    out = unitDirectories(items)
    assert len(out) == 1
    assert out[0].Prefix == "cmd"
    suffixes = sorted(d.Suffix for d in out[0].Subdirectories)
    assert suffixes == ["tool", "util"]


def test_unitDirectories_marks_internal_directories_as_internal():
    items = [DirectoryInfo(Suffix="internal/util")]
    out = unitDirectories(items)
    assert out[0].Subdirectories[0].IsInternal is True


@dataclasses.dataclass
class _UM:
    Path: str = "example.com/m"
    ModulePath: str = "example.com/m"
    Version: str = "v1.0.0"


@dataclasses.dataclass
class _PM:
    Path: str = ""
    Name: str = ""
    Synopsis: str = ""


def test_getSubdirectories_omits_unit_path_itself():
    um = _UM()
    pkgs = [_PM(Path="example.com/m"), _PM(Path="example.com/m/sub", Name="x")]
    out = getSubdirectories(um, pkgs, "v1.0.0")
    suffixes = [d.Suffix for d in out]
    assert suffixes == ["sub"]


def test_getSubdirectories_marks_main_packages_as_commands():
    um = _UM()
    pkgs = [_PM(Path="example.com/m/cli", Name="main")]
    out = getSubdirectories(um, pkgs, "v1.0.0")
    assert out[0].IsCommand is True


# --- playground ---
def test_handleFmt_returns_body_and_error_keys_in_response():
    from internal.frontend.playground import handleFmt

    class _Form:
        def __init__(self):
            self._data = {"body": "package main\n"}

        def get(self, k, default=None):
            return self._data.get(k, default)

    class _Req:
        async def form(self):
            return _Form()

    resp = asyncio.run(handleFmt(_Req()))
    assert resp.status_code == 200
    payload = resp.body.decode()
    assert "Body" in payload and "Error" in payload
