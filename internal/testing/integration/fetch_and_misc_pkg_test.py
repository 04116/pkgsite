"""Happy-path tests for fetch.largefork, fetch.latest, worker.excluded,
templates.templateFuncs, and postgres.delete helpers."""
from __future__ import annotations

import hashlib
import io

from internal.fetch.largefork import FSSignature, forkedFrom
from internal.fetch.latest import hasGoModFile
from internal.frontend.templates.templates import (
    add,
    capitalize,
    commaseparate,
    pluralize,
    queryescape,
    stripscheme,
    subtract,
)
from internal.worker.excluded import readExcludedLines


def test_FSSignature_returns_stable_sha256_for_inmemory_filesystem():
    sig1, err = FSSignature({"a.txt": b"hello"})
    sig2, _ = FSSignature({"a.txt": b"hello"})
    assert err is None
    assert sig1 == sig2 and len(sig1) == 64


def test_FSSignature_differs_for_different_contents():
    sig1, _ = FSSignature({"a.txt": b"hello"})
    sig2, _ = FSSignature({"a.txt": b"world"})
    assert sig1 != sig2


def test_forkedFrom_returns_empty_when_signature_unknown():
    fork, err = forkedFrom({"x.txt": b"x"}, "example.com/m", "v1.0.0")
    assert err is None and fork == ""


def test_hasGoModFile_detects_go_mod_in_dict_filesystem():
    assert hasGoModFile({"go.mod": b"module x"}) is True
    assert hasGoModFile({"other": b""}) is False


def test_template_helpers_add_and_subtract_return_arithmetic_results():
    assert add(2, 3) == 5
    assert subtract(5, 2) == 3


def test_template_pluralize_appends_s_only_when_count_is_not_one():
    assert pluralize(1, "package") == "package"
    assert pluralize(3, "package") == "packages"


def test_template_commaseparate_joins_with_comma_space():
    assert commaseparate(["a", "b", "c"]) == "a, b, c"


def test_template_stripscheme_drops_protocol_prefix_when_present():
    assert stripscheme("https://example.com") == "example.com"
    assert stripscheme("no-scheme") == "no-scheme"


def test_template_capitalize_titlecases_the_input():
    assert capitalize("hello world") == "Hello World"


def test_template_queryescape_percent_encodes_special_characters():
    assert queryescape("a b/c") == "a%20b%2Fc"


def test_readExcludedLines_skips_blank_and_comment_lines():
    src = "# header\n\nfoo bar reason\n"
    lines, err = readExcludedLines(io.StringIO(src))
    assert err is None
    assert len(lines) == 1
    assert lines[0].pattern == "foo" and "bar reason" in lines[0].reason


def test_readExcludedLines_reports_missing_reason_as_error():
    lines, err = readExcludedLines(io.StringIO("just-a-pattern\n"))
    assert err is not None
