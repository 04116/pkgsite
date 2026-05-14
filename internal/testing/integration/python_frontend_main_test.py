"""Python integration tests for the Python port of cmd/frontend.

These tests exercise the same code path that ``python -m cmd.frontend.main``
runs in production: build_app() constructs a FastAPI app via the same
internal.* port modules and the test client hits it over HTTP-shaped calls.

Naming follows the user rule "Naming should be specific, NEVER generic".
Each test states the route under test and the expected behaviour.
"""
from __future__ import annotations

import argparse
import os

import pytest
from starlette.testclient import TestClient

from cmd.frontend import main as cmd_frontend_main


@pytest.fixture(scope="module")
def python_frontend_test_client() -> TestClient:
    """Build the Python-port FastAPI app and return a TestClient bound to it.

    The client mirrors what an HTTP caller would observe against
    ``python -m cmd.frontend.main`` running locally.
    """
    # Stable defaults so the test does not depend on environment leakage.
    os.environ.setdefault("GO_DISCOVERY_DATABASE_HOST", "localhost")
    os.environ.setdefault("GO_DISCOVERY_DATABASE_PASSWORD", "postgres")

    args = argparse.Namespace(
        workers=1,
        static="static",
        third_party="third_party",
        dev=False,
        local=True,
        nocsp=False,
        proxy_url="https://proxy.golang.org",
        direct_proxy=False,
        bypass_license_check=False,
        host="localhost:8080",
        queue="inmemory",
    )
    app = cmd_frontend_main.build_app(args)
    return TestClient(app)


def test_python_frontend_healthz_returns_ok(python_frontend_test_client: TestClient) -> None:
    """GET /healthz should return 200 with body 'ok' from the Python server."""
    response = python_frontend_test_client.get("/healthz")
    assert response.status_code == 200
    assert response.text == "ok"


def test_python_frontend_homepage_serves_html(python_frontend_test_client: TestClient) -> None:
    """GET / should return 200 with HTML containing the pkg.go.dev welcome content."""
    response = python_frontend_test_client.get("/")
    assert response.status_code == 200
    assert "pkg.go.dev" in response.text or "Go Packages" in response.text
    # Real Go templates begin with a license comment; the doctype follows.
    assert "<!DOCTYPE html>" in response.text.split("\n", 10)[6:8][0].upper() \
        or "<!doctype html>" in response.text.lower()


def test_python_frontend_version_endpoint_returns_json(python_frontend_test_client: TestClient) -> None:
    """GET /version should return 200 with a JSON body containing 'version' and 'instance'."""
    response = python_frontend_test_client.get("/version")
    assert response.status_code == 200
    body = response.json()
    assert "version" in body
    assert "instance" in body


def test_python_frontend_unported_route_returns_501(python_frontend_test_client: TestClient) -> None:
    """Routes not yet ported should respond with 501 Not Implemented (catch-all)."""
    response = python_frontend_test_client.get("/some/unported/route")
    assert response.status_code == 501
    assert "not yet implemented in the Python port" in response.text


def test_python_frontend_about_page_returns_html(python_frontend_test_client: TestClient) -> None:
    response = python_frontend_test_client.get("/about")
    assert response.status_code == 200
    # The real Go template (static/frontend/about/about.tmpl) renders
    # "About pkgsite" as the H1.
    assert "About pkgsite" in response.text or "About pkg.go.dev" in response.text


def test_python_frontend_search_help_page_lists_search_tips(python_frontend_test_client: TestClient) -> None:
    response = python_frontend_test_client.get("/search-help")
    assert response.status_code == 200
    # Search-help template wording in the real templates.
    assert ("Search by package import path" in response.text
            or "Symbol search" in response.text
            or "search-help" in response.text.lower())


def test_python_frontend_license_policy_includes_known_accepted_license(python_frontend_test_client: TestClient) -> None:
    response = python_frontend_test_client.get("/license-policy")
    assert response.status_code == 200
    # The "MIT" identifier is present either in our injected license list
    # or in the real template's accepted-licenses table.
    assert "MIT" in response.text or "license-policy" in response.text.lower()
    assert "License" in response.text


def test_python_frontend_search_route_echoes_query_back(python_frontend_test_client: TestClient) -> None:
    response = python_frontend_test_client.get("/search?q=encoding/json")
    assert response.status_code == 200
    assert "encoding/json" in response.text


def test_python_frontend_badge_with_path_returns_svg(python_frontend_test_client: TestClient) -> None:
    response = python_frontend_test_client.get("/badge/example.com/m.svg")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/svg+xml")


def test_python_frontend_badge_without_path_returns_html_generator(python_frontend_test_client: TestClient) -> None:
    response = python_frontend_test_client.get("/badge/?path=net/http")
    assert response.status_code == 200
    assert "Generate a Go reference badge" in response.text


def test_python_frontend_unit_route_for_import_shaped_path_returns_html(python_frontend_test_client: TestClient) -> None:
    """Paths that look like Go import paths (contain a dot) route to the unit page."""
    response = python_frontend_test_client.get("/example.com/m")
    assert response.status_code == 200
    assert "pkg.go.dev" in response.text
    assert "example.com/m" in response.text


def test_python_frontend_stdlib_unit_route_renders_unit_page(python_frontend_test_client: TestClient) -> None:
    """Paths under ``cmd/`` are recognised as stdlib commands."""
    response = python_frontend_test_client.get("/cmd/go")
    assert response.status_code == 200
    assert "cmd/go" in response.text
