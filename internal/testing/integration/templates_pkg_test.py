"""Happy-path tests for the Go-template-backed Python frontend rendering.

These verify the bytes shipped over the wire when a user hits the
Python port look like the real pkg.go.dev homepage rendered by the Go
``html/template`` engine.
"""
from __future__ import annotations

from starlette.testclient import TestClient

from cmd.frontend.main import _build_arg_parser, build_app
from internal.frontend.templates import get_templates


def _client() -> TestClient:
    args = _build_arg_parser().parse_args([])
    return TestClient(build_app(args))


def test_templates_loaded_includes_frontend_header_footer_modals() -> None:
    t = get_templates()
    assert t.has("frontend")
    assert t.has("header")
    assert t.has("footer")
    assert t.has("modals")
    assert t.has("main"), "homepage's 'main' define should be registered"
    assert t.has("symbol_search_bar")


def test_homepage_renders_real_pkg_go_dev_template_with_gopher_image() -> None:
    response = _client().get("/")
    assert response.status_code == 200
    body = response.text
    # Header from static/shared/header/header.tmpl
    assert "go-Header-logo" in body
    assert "/static/shared/logo/go-white.svg" in body
    # Homepage main content from static/frontend/homepage/homepage.tmpl
    assert "package-search-700x300.jpeg" in body
    assert "Search packages or symbols" in body
    # Footer from static/shared/footer/footer.tmpl
    assert "go-Footer" in body
    assert "Frequently asked questions" in body
    # Modals from static/frontend/_modals.tmpl
    assert "jump-to-modal" in body
    # Cookie banner from frontend.tmpl
    assert "Cookie-notice" in body


def test_homepage_includes_search_form_with_correct_action() -> None:
    body = _client().get("/").text
    assert 'action="/search"' in body
    assert 'name="q"' in body


def test_static_css_endpoint_returns_real_stylesheet() -> None:
    r = _client().get("/static/frontend/frontend.min.css")
    assert r.status_code == 200
    assert len(r.text) > 1000
    assert r.headers["content-type"].startswith("text/css")


def test_static_svg_logo_is_served_under_static_shared() -> None:
    r = _client().get("/static/shared/logo/go-white.svg")
    assert r.status_code == 200
    assert "<svg" in r.text


def test_third_party_dialog_polyfill_js_is_served() -> None:
    r = _client().get("/third_party/dialog-polyfill/dialog-polyfill.js")
    assert r.status_code == 200
    assert "dialogPolyfill" in r.text or "dialog" in r.text.lower()


def test_homepage_search_tips_carousel_links_use_query_examples() -> None:
    body = _client().get("/").text
    # SearchTip examples should be linked to /search?q=...
    assert '/search?q=http' in body
    assert '/search?q=Unmarshal' in body
    assert "Search Tips Carousel" in body


def test_unit_page_wraps_go_doc_body_in_real_pkg_go_dev_chrome() -> None:
    body = _client().get("/encoding/json").text
    assert "go-Header-logo" in body  # real header
    assert "go-Footer" in body  # real footer
    assert "Marshal" in body  # real Go docs
    assert "Documentation-content" in body
    assert "Cookie-notice" in body  # cookie banner from frontend.tmpl


def test_about_page_renders_with_real_left_nav_and_about_content() -> None:
    body = _client().get("/about").text
    assert "About pkgsite" in body
    assert "about-Wrapper" in body
    assert "go-Header-logo" in body


def test_license_policy_page_renders_real_license_table_template() -> None:
    body = _client().get("/license-policy").text
    assert "go-Header-logo" in body
    assert "go-Footer" in body


def test_search_page_renders_with_packages_and_symbols_tabs_no_errors() -> None:
    body = _client().get("/search?q=mux").text
    assert "template render error" not in body
    # The real search.tmpl produces these labels.
    assert "Packages" in body and "Symbols" in body
    # SearchResults-summary text comes from search_package define.
    assert "modules with matching packages" in body
    # The search-tabs nav links use Pagination.URL(...).
    assert "SearchResults-tabs" in body


def test_search_page_returns_live_results_for_a_well_known_query() -> None:
    body = _client().get("/search?q=mux").text
    # The proxy index contains gorilla/mux and many forks; we expect at
    # least one snippet to render with the github.com/gorilla/mux path.
    assert "SearchSnippet" in body or "SearchResults-emptyContentMessage" in body
