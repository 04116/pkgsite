"""Happy-path tests for pure logic in the Python port of internal/postgres."""
from __future__ import annotations

from internal import postgres


def test_excludes_matches_path_with_trailing_slash_pattern():
    assert postgres.excludes("bad/", "bad/ness", "") is True


def test_excludes_matches_path_with_plain_prefix_pattern():
    assert postgres.excludes("bad", "bad/ness", "") is True


def test_excludes_does_not_match_unrelated_prefix():
    assert postgres.excludes("bad", "badness", "") is False


def test_excludes_case_insensitive_by_default():
    assert postgres.excludes("foo", "FOO/bar", "") is True


def test_excludes_with_exact_prefix_is_case_sensitive():
    assert postgres.excludes("exact:Foo", "foo", "") is False
    assert postgres.excludes("exact:Foo", "Foo", "") is True


def test_excludes_with_versioned_pattern_matches_exact_version_only():
    assert postgres.excludes("mod@v1.0.0", "mod", "v1.0.0") is True
    assert postgres.excludes("mod@v1.0.0", "mod", "v1.1.0") is False


def test_excludes_versioned_pattern_is_case_insensitive_for_module_path():
    assert postgres.excludes("Mod@v1.0.0", "mod", "v1.0.0") is True


def test_excludes_exact_versioned_pattern_is_case_sensitive_for_module_path():
    assert postgres.excludes("exact:Mod@v1.0.0", "mod", "v1.0.0") is False
    assert postgres.excludes("exact:Mod@v1.0.0", "Mod", "v1.0.0") is True


def test_getExcludedPatterns_returns_empty_for_none_db():
    assert postgres.getExcludedPatterns(None, None) == []


def test_DB_methods_installed_from_excluded_module():
    db = postgres.DB()
    assert hasattr(db, "IsExcluded")
    assert hasattr(db, "InsertExcludedPattern")
    assert hasattr(db, "GetExcludedPatterns")
