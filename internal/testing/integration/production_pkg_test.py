"""Happy-path tests for the production-grade additions:

- native ``go doc`` rendering via :mod:`internal.godoc.dochtml.dochtml`
- symbol extraction via :mod:`internal.symbol.goapi`
- ``go list``-backed module getters in :mod:`internal.fetch.getters`
- ``/<stdlib-path>`` serves full Go docs end-to-end
- ``python -m cmd.frontend`` CLI is wired up
"""
from __future__ import annotations

import shutil
import subprocess
import sys

import pytest

from starlette.testclient import TestClient


_GO_AVAILABLE = shutil.which("go") is not None
requires_go = pytest.mark.skipif(not _GO_AVAILABLE, reason="requires local `go` toolchain")


# ---- godoc/dochtml --------------------------------------------------------


@requires_go
def test_dochtml_Render_returns_html_body_for_encoding_json() -> None:
    from internal.godoc.dochtml.dochtml import Render, RenderOptions

    class _Pkg:
        ImportPath = "encoding/json"

    parts, err = Render(None, None, _Pkg(), RenderOptions())
    assert err is None and parts is not None
    assert "Documentation-overview" in parts.Body
    assert "Marshal" in parts.Body
    assert "Documentation-functions" in parts.Body


@requires_go
def test_dochtml_Render_returns_outline_with_section_anchors() -> None:
    from internal.godoc.dochtml.dochtml import Render, RenderOptions

    class _Pkg:
        ImportPath = "bytes"

    parts, _err = Render(None, None, _Pkg(), RenderOptions())
    assert parts is not None
    assert 'href="#pkg-functions"' in parts.Outline
    assert 'href="#pkg-types"' in parts.Outline


def test_dochtml_Render_fallback_when_go_doc_fails() -> None:
    from internal.godoc.dochtml.dochtml import Render, RenderOptions

    class _Pkg:
        ImportPath = "this.does.not.exist/never/ever"
        Synopsis = "doesn't matter"

    parts, err = Render(None, None, _Pkg(), RenderOptions())
    # Either go doc fails (returns fallback rendering) or go is not installed
    # (returns fallback). Either way the API must not raise.
    assert err is None
    assert parts is not None
    assert "Documentation-overview" in parts.Body


# ---- symbol extraction ----------------------------------------------------


@requires_go
def test_symbol_Walker_extracts_func_and_type_features_from_encoding_json() -> None:
    from internal.symbol.goapi import Walker

    class _Ctx:
        GOOS = "linux"
        GOARCH = "amd64"

    w = Walker(context=_Ctx(), pkg_path="encoding/json", pkg_dir="", goroot="")
    w.Import("encoding/json")
    features = w.Features()
    assert "func Marshal" in features
    assert "func Unmarshal" in features
    assert any(f.startswith("type ") for f in features)
    assert any(f.startswith("method ") for f in features)


@requires_go
def test_symbol_GenerateFeatureContexts_returns_features_with_context_keys() -> None:
    from internal.symbol.generate import GenerateFeatureContexts

    ctxs, err = GenerateFeatureContexts(None, "io", "")
    assert err is None
    assert "func Copy" in ctxs
    contexts = ctxs["func Copy"]
    assert "linux-amd64" in contexts


def test_symbol_FeaturesForVersion_finds_only_new_features_against_prev() -> None:
    from internal.symbol.generate import FeaturesForVersion, _build_contexts

    contexts = _build_contexts()
    feature_ctx = {
        "func Marshal": {f"{goos}-{goarch}": True for goos, goarch in contexts},
    }
    new, full = FeaturesForVersion(feature_ctx, prev_feature_set=set())
    assert new == ["func Marshal"]
    assert full == {"func Marshal"}


# ---- fetch.getters (go/packages-based) ------------------------------------


@requires_go
def test_NewStdlibZipModuleGetter_locates_GOROOT_via_go_env() -> None:
    from internal.fetch.getters import NewStdlibZipModuleGetter

    g = NewStdlibZipModuleGetter()
    s = g.String()
    assert s.startswith("StdlibZip(")
    assert "/src" in g.SourceFS()[0] or g.SourceFS()[0].endswith("/src")


@requires_go
def test_NewModCacheGetter_resolves_to_directory_path() -> None:
    from internal.fetch.getters import NewModCacheGetter

    g = NewModCacheGetter()
    assert g.String().startswith("ModCache(")


# ---- end-to-end: stdlib doc page ------------------------------------------


@requires_go
def test_frontend_serves_full_go_docs_for_encoding_json_via_subprocess() -> None:
    from cmd.frontend.main import _build_arg_parser, build_app

    args = _build_arg_parser().parse_args([])
    app = build_app(args)
    client = TestClient(app)
    r = client.get("/encoding/json", follow_redirects=False)
    assert r.status_code == 200
    body = r.text
    assert "Documentation-content" in body
    assert "Marshal" in body
    assert "Unmarshal" in body


# ---- CLI launcher ---------------------------------------------------------


def test_python_dash_m_cmd_frontend_prints_help() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "cmd.frontend", "--help"],
        capture_output=True, text=True, timeout=15.0, check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "frontend runs a service" in proc.stdout
    assert "--production" in proc.stdout
    assert "--uvicorn_workers" in proc.stdout
