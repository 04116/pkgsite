"""Happy-path tests for the Python port of internal/fetch/readme.go."""
from __future__ import annotations

import io
import os
import tempfile
import zipfile

from internal import fetch


def test_isReadme_recognises_README_basename():
    assert fetch.isReadme("README") is True
    assert fetch.isReadme("readme") is True
    assert fetch.isReadme("path/to/README.md") is True


def test_isReadme_excludes_go_source_files_named_readme():
    assert fetch.isReadme("README.go") is False
    assert fetch.isReadme("readme.vendor") is False


def test_isReadme_rejects_unrelated_filenames():
    assert fetch.isReadme("LICENSE") is False
    assert fetch.isReadme("README_OLD") is False


def test_extractReadme_reads_README_md_from_directory():
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "README.md"), "w") as fh:
            fh.write("# hello\n")
        readme, err = fetch.extractReadme(
            "example.com/m", "example.com/m", "v1.0.0", d,
        )
        assert err is None and readme is not None
        assert readme.Contents.startswith("# hello")
        assert readme.Filepath.endswith("README.md")


def test_extractReadme_prefers_markdown_when_multiple_readmes_present():
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "README"), "w") as fh:
            fh.write("plain")
        with open(os.path.join(d, "README.md"), "w") as fh:
            fh.write("# md")
        readme, err = fetch.extractReadme(
            "example.com/m", "example.com/m", "v1.0.0", d,
        )
        assert err is None
        assert readme.Filepath.endswith("README.md")


def test_extractReadme_works_with_zipfile_containing_readme():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("example.com/m@v1.0.0/README.md", "# zipped readme")
    zf = zipfile.ZipFile(buf)
    readme, err = fetch.extractReadme(
        "example.com/m", "example.com/m@v1.0.0", "v1.0.0", zf,
    )
    assert err is None and readme is not None
    assert readme.Contents == "# zipped readme"


def test_extractReadme_returns_none_when_no_readme_exists():
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "LICENSE"), "w") as fh:
            fh.write("MIT")
        readme, err = fetch.extractReadme(
            "example.com/m", "example.com/m", "v1.0.0", d,
        )
        assert err is None and readme is None
