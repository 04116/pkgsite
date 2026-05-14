"""Happy-path tests for internal/frontend/urlinfo and serrors."""
from __future__ import annotations

import pytest

from internal.frontend.serrors import (
    DatasourceNotSupportedError,
    ErrUnitNotFoundWithoutFetch,
    InvalidVersionError,
    ServerError,
)
from internal.frontend.urlinfo import (
    ExtractURLPathInfo,
    IsSupportedVersion,
    IsValidPath,
    URLPathInfo,
    UserError,
)


def test_ExtractURLPathInfo_returns_latest_for_versionless_external_path():
    info = ExtractURLPathInfo("/github.com/foo/bar")
    assert info.FullPath == "github.com/foo/bar"
    assert info.RequestedVersion == "latest"


def test_ExtractURLPathInfo_parses_trailing_version_suffix():
    info = ExtractURLPathInfo("/github.com/foo/bar@v1.2.3")
    assert info.RequestedVersion == "v1.2.3"


def test_ExtractURLPathInfo_parses_canonical_module_version_subpath():
    info = ExtractURLPathInfo("/github.com/foo/bar@v1.2.3/sub")
    assert info.FullPath == "github.com/foo/bar/sub"
    assert info.ModulePath == "github.com/foo/bar"


def test_ExtractURLPathInfo_marks_stdlib_module_path_as_std():
    info = ExtractURLPathInfo("/fmt")
    assert info.ModulePath == "std"


def test_ExtractURLPathInfo_raises_user_error_for_literal_latest_version():
    with pytest.raises(UserError):
        ExtractURLPathInfo("/github.com/foo/bar@latest")


def test_IsValidPath_accepts_typical_module_paths():
    assert IsValidPath("github.com/foo/bar") is True
    assert IsValidPath("example.com/m") is True


def test_IsValidPath_rejects_invalid_or_short_paths():
    assert IsValidPath("") is False
    assert IsValidPath("github.com/foo") is False
    assert IsValidPath("golang.org/x") is False
    assert IsValidPath("golang.org/dl") is True


def test_IsSupportedVersion_recognises_latest_and_semver_inputs():
    assert IsSupportedVersion("github.com/foo/bar", "latest") is True
    assert IsSupportedVersion("github.com/foo/bar", "v1.2.3") is True
    assert IsSupportedVersion("github.com/foo/bar", "garbage") is False


def test_ServerError_includes_status_and_wrapped_error_in_message():
    inner = ValueError("oops")
    err = ServerError(Status=500, Err=inner)
    assert "500" in str(err) and "oops" in str(err)
    assert err.Unwrap() is inner


def test_DatasourceNotSupportedError_returns_424_failed_dependency():
    err = DatasourceNotSupportedError()
    assert err.Status == 424 and err.Epage is not None


def test_InvalidVersionError_returns_400_with_path_and_version_in_message_data():
    err = InvalidVersionError("foo/bar", "vbad")
    assert err.Status == 400
    assert err.Epage is not None
    assert err.Epage.MessageData == {"Path": "foo/bar", "Version": "vbad"}


def test_ErrUnitNotFoundWithoutFetch_returns_404_with_default_status_text():
    assert ErrUnitNotFoundWithoutFetch.Status == 404
    assert "Not Found" in (ErrUnitNotFoundWithoutFetch.Epage.MessageData or {}).get(
        "StatusText", "")


def test_pkg_redirect_route_returns_301_to_stripped_path():
    from starlette.testclient import TestClient
    import sys
    sys.path.insert(0, "cmd/frontend")
    from main import _build_arg_parser, build_app
    ns = _build_arg_parser().parse_args([])
    client = TestClient(build_app(ns))
    r = client.get("/pkg/example.com/m", follow_redirects=False)
    assert r.status_code == 301
    assert r.headers["location"] == "/example.com/m"


def test_mod_redirect_route_returns_301_to_stripped_path():
    from starlette.testclient import TestClient
    import sys
    sys.path.insert(0, "cmd/frontend")
    from main import _build_arg_parser, build_app
    ns = _build_arg_parser().parse_args([])
    client = TestClient(build_app(ns))
    r = client.get("/mod/std", follow_redirects=False)
    assert r.status_code == 301
    assert r.headers["location"] == "/std"
