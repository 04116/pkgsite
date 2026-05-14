"""Happy-path tests for the htmlcheck, proxytest and testhelper ports."""
from __future__ import annotations

import io
import os
import zipfile
from typing import List

import pytest


# --- internal.testing.htmlcheck --------------------------------------------


def test_htmlcheck_In_with_id_class_attr_selectors_finds_anchor() -> None:
    from internal.testing.htmlcheck import HasHref, HasText, In, NotIn, Run

    html = '<div id="foo" class="hello world"><a href="/about">About</a></div>'
    assert Run(html, In("#foo a", HasText("About"), HasHref("/about"))) is None
    assert Run(html, In("div.world a")) is None
    assert Run(html, NotIn("h1")) is None


def test_htmlcheck_HasAttr_matches_attribute_value_regex() -> None:
    from internal.testing.htmlcheck import HasAttr, In, Run

    html = '<a class="btn primary" href="/x">go</a>'
    assert Run(html, In("a", HasAttr("class", r"^btn"))) is None
    err = Run(html, In("a", HasAttr("data-x", r".*")))
    assert err is not None


def test_htmlcheck_nth_of_type_pseudo_class_picks_second_anchor() -> None:
    from internal.testing.htmlcheck import HasText, In, Run

    html = "<ul><a>one</a><a>two</a><a>three</a></ul>"
    assert Run(html, In("a:nth-of-type(2)", HasText("two"))) is None


# --- internal.proxy.proxytest ----------------------------------------------


def test_proxytest_Module_AddFile_returns_copy_with_new_entry() -> None:
    from internal.proxy.proxytest import Module

    m = Module(ModulePath="example.com/m", Version="v1", Files={"a.txt": "hello"})
    m2 = m.AddFile("b.txt", "world")
    assert "b.txt" not in m.Files
    assert m2.Files["b.txt"] == "world"


def test_proxytest_NewServer_serves_info_mod_zip_for_a_module() -> None:
    from internal.proxy.proxytest import Module, NewServer

    mod = Module(
        ModulePath="example.com/foo",
        Version="v1.2.3",
        Files={"go.mod": "module example.com/foo\n", "main.go": "package foo"},
    )
    s = NewServer([mod])

    info, status, _ = s._handle("/example.com/foo/@v/v1.2.3.info", {})
    assert status == 200 and b'"Version": "v1.2.3"' in info

    mod_body, _, _ = s._handle("/example.com/foo/@v/v1.2.3.mod", {})
    assert mod_body and b"module example.com/foo" in mod_body

    zip_body, _, _ = s._handle("/example.com/foo/@v/v1.2.3.zip", {})
    assert zip_body
    zf = zipfile.ZipFile(io.BytesIO(zip_body))
    assert "example.com/foo@v1.2.3/go.mod" in zf.namelist()

    latest, _, _ = s._handle("/example.com/foo/@latest", {})
    assert b'"Version": "v1.2.3"' in latest

    listing, _, _ = s._handle("/example.com/foo/@v/list", {})
    assert b"v1.2.3" in listing


def test_proxytest_LoadTestModules_reads_txtar_files_and_computes_latest_version(
    tmp_path: object,
) -> None:
    from internal.proxy.proxytest import FindModule, LoadTestModules

    p = tmp_path / "foo@v1.0.0.txtar"  # type: ignore[operator]
    p.write_text("-- go.mod --\nmodule example.com/foo\n-- main.go --\npackage foo\n")
    q = tmp_path / "foo@v1.2.0.txtar"  # type: ignore[operator]
    q.write_text("-- go.mod --\nmodule example.com/foo\n-- main.go --\npackage foo\n")

    mods = LoadTestModules(str(tmp_path))  # type: ignore[arg-type]
    assert len(mods) == 2
    for m in mods:
        assert m.ModulePath == "example.com/foo"
        assert m.LatestVersion == "v1.2.0"

    assert FindModule(mods, "example.com/foo", "v1.2.0") is not None
    assert FindModule(mods, "example.com/foo", "v9.9.9") is None


# --- internal.testing.testhelper -------------------------------------------


def test_testhelper_ZipContents_round_trips_a_file_map() -> None:
    from internal.testing.testhelper import ZipContents

    body, err = ZipContents({"a.txt": "hello", "sub/b.txt": "world"})
    assert err is None
    zf = zipfile.ZipFile(io.BytesIO(body))
    assert set(zf.namelist()) == {"a.txt", "sub/b.txt"}
    assert zf.read("sub/b.txt") == b"world"


def test_testhelper_WriteTxtarToTempDir_unpacks_archive_into_filesystem() -> None:
    from internal.testing.testhelper import WriteTxtarToTempDir

    data = "-- a.txt --\nhello\n-- b/c.txt --\nworld\n"
    tmp, files = WriteTxtarToTempDir(None, data)
    try:
        assert files["a.txt"].startswith("hello")
        assert files["b/c.txt"].startswith("world")
        with open(os.path.join(tmp, "b", "c.txt"), encoding="utf-8") as fh:
            assert fh.read().strip() == "world"
    finally:
        import shutil

        shutil.rmtree(tmp, ignore_errors=True)


# --- internal.postgres.searchdoc -------------------------------------------


def test_SearchDocumentSections_splits_synopsis_and_readme_into_three_sections() -> None:
    from internal.postgres.searchdoc import SearchDocumentSections

    b, c, d = SearchDocumentSections(
        "logger package", "README.md",
        "This is the first sentence. Then more readme content with details.",
    )
    assert "logger" in b and "log" in b  # logger → ["logger", "log"]
    assert "first" in c
    assert d  # tail of readme present


def test_SearchDocumentSections_uses_readme_first_sentence_as_b_when_no_synopsis() -> None:
    from internal.postgres.searchdoc import SearchDocumentSections

    b, c, _ = SearchDocumentSections(
        "", "README.md", "Standalone description. More text follows."
    )
    assert "standalone" in b
    assert c == ""
