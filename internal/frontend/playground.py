"""Python port of internal/frontend/playground.go.

Implements the ``/play`` proxy and the ``/fmt`` endpoint. The proxy
forwards requests to play.golang.org via ``httpx``; the formatter
shells out to ``gofmt`` because Go formatting is not available in
Python.
"""
from __future__ import annotations

import json
import logging
import shutil
import subprocess
from typing import Any

import httpx
from starlette.responses import JSONResponse, PlainTextResponse, Response


_log = logging.getLogger("pkgsite.frontend.playground")
playgroundURL = "https://play.golang.org"


async def proxyPlayground(request: Any) -> Response:
    """Proxy a request to play.golang.org, stripping the ``/play`` prefix."""
    method = request.method
    path = request.url.path
    if path.startswith("/play"):
        path = path[len("/play"):] or "/"
    target = playgroundURL + path
    if request.url.query:
        target = target + "?" + request.url.query
    body = await request.body() if method in ("POST", "PUT", "PATCH") else b""
    headers = dict(request.headers)
    headers.pop("host", None)
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            r = await client.request(method, target, content=body, headers=headers)
    except httpx.HTTPError as e:
        _log.error("playground proxy error: %s", e)
        return PlainTextResponse("Internal Server Error", status_code=500)
    return Response(content=r.content, status_code=r.status_code,
                    headers={k: v for k, v in r.headers.items()
                              if k.lower() not in ("content-encoding", "transfer-encoding")})


async def handleFmt(request: Any) -> Response:
    """Format Go source using ``gofmt``.

    The Go implementation calls ``go/format.Source`` directly; the
    Python port falls back to invoking ``gofmt`` from the system PATH.
    """
    form = await request.form()
    body = form.get("body") or ""
    if isinstance(body, str):
        body_bytes = body.encode("utf-8")
    else:
        body_bytes = bytes(body)
    formatted = body_bytes
    error = ""
    if not shutil.which("gofmt"):
        error = "gofmt is not available"
    else:
        try:
            proc = subprocess.run(
                ["gofmt"],
                input=body_bytes,
                capture_output=True,
                timeout=10,
            )
            if proc.returncode != 0:
                error = proc.stderr.decode("utf-8", errors="replace").strip()
            else:
                formatted = proc.stdout
        except (subprocess.SubprocessError, OSError) as e:
            error = str(e)
    return JSONResponse(
        {"Body": formatted.decode("utf-8", errors="replace"), "Error": error},
        headers={"Content-Type": "application/json; charset=utf-8"},
    )


def install(server_cls):
    server_cls.proxyPlayground = lambda self, r: proxyPlayground(r)
    server_cls.handleFmt = lambda self, r: handleFmt(r)


__all__ = ["playgroundURL", "proxyPlayground", "handleFmt", "install"]
