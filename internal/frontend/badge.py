"""Python port of internal/frontend/badge.go.

Serves the SVG badge under ``/badge/<path>`` and a small HTML page that
generates badge URLs at ``/badge/?path=...``.
"""
from __future__ import annotations

import dataclasses
import html
import os
from typing import Any

from starlette.responses import HTMLResponse, Response


_BADGE_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" width="105" height="20">'
    b'<linearGradient id="b" x2="0" y2="100%">'
    b'<stop offset="0" stop-color="#bbb" stop-opacity=".1"/>'
    b'<stop offset="1" stop-opacity=".1"/></linearGradient>'
    b'<rect rx="3" width="105" height="20" fill="#555"/>'
    b'<rect rx="3" x="65" width="40" height="20" fill="#007d9c"/>'
    b'<rect rx="3" width="105" height="20" fill="url(#b)"/>'
    b'<g fill="#fff" text-anchor="middle" '
    b'font-family="DejaVu Sans,Verdana,Geneva,sans-serif" font-size="11">'
    b'<text x="32.5" y="14">Go</text>'
    b'<text x="85" y="14">Reference</text></g></svg>'
)


@dataclasses.dataclass
class BadgePage:
    LinkPath: str = ""
    BadgePath: str = ""


def _strip_path(path: str) -> str:
    path = path.removeprefix("https://pkg.go.dev/")
    idx = path.find("://")
    if idx > -1:
        path = path[idx + 3:]
    return path


def _badge_html(page: BadgePage) -> bytes:
    safe_link = html.escape(page.LinkPath or "")
    safe_badge = html.escape(page.BadgePath or "")
    return (
        b"<!doctype html><html><head><title>Badge</title></head>"
        b"<body><h1>Generate a Go reference badge</h1>"
        b"<form method='get'><input name='path' placeholder='import path' "
        b"size='40'/><button type='submit'>Generate</button></form>"
        + (
            f"<p>Link: <code>{safe_link}</code></p>"
            f"<p>Badge: <code>{safe_badge}</code></p>"
            f"<p><img src='/{safe_badge}'/></p>"
        ).encode()
        + b"</body></html>"
    )


def _serve_badge_svg(server: Any, request: Any) -> Response:
    """Serve the badge SVG. Tries ``server.staticFS`` first, falls back."""
    static_fs = getattr(server, "staticFS", None)
    if isinstance(static_fs, str):
        try:
            with open(os.path.join(static_fs, "frontend/badge/badge.svg"), "rb") as fh:
                return Response(fh.read(), media_type="image/svg+xml")
        except FileNotFoundError:
            pass
    return Response(_BADGE_SVG, media_type="image/svg+xml")


async def badgeHandler(server: Any, request: Any) -> Response:
    path = request.url.path.removeprefix("/badge/")
    if path:
        return _serve_badge_svg(server, request)
    raw_path = request.query_params.get("path", "") if hasattr(request, "query_params") else ""
    cleaned = _strip_path(raw_path)
    page = BadgePage(LinkPath=cleaned, BadgePath=(f"badge/{cleaned}.svg" if cleaned else ""))
    return HTMLResponse(_badge_html(page).decode("utf-8"))


def _install(Server: Any) -> None:
    Server.badgeHandler = staticmethod(badgeHandler)


from internal.frontend.server import Server as _Server  # noqa: E402
_install(_Server)
