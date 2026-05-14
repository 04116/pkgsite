"""Python port of internal/index/test_helper.go.

Builds a fake module-index server (FastAPI ``TestClient``) returning the
provided versions as newline-delimited JSON. Returns ``(client, teardown)``.
"""
from __future__ import annotations

import json
from typing import Any, Callable, List, Tuple

import httpx
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from internal.index.index import Client, IndexVersion


def SetupTestIndex(t: Any, versions: List[IndexVersion]) -> Tuple[Client, Callable[[], None]]:
    async def handler(request: Request) -> Response:
        limit = len(versions)
        limit_param = request.query_params.get("limit")
        if limit_param:
            try:
                limit = int(limit_param)
            except ValueError:
                return Response("invalid limit", status_code=400)
        body = "\n".join(
            json.dumps({"Path": v.Path, "Version": v.Version,
                        "Timestamp": v.Timestamp.isoformat() if v.Timestamp else ""})
            for v in versions[:limit]
        )
        return Response(body, media_type="application/json")

    app = Starlette(routes=[Route("/", endpoint=handler)])
    transport = httpx.WSGITransport(app=app) if hasattr(httpx, "WSGITransport") else httpx.ASGITransport(app=app)
    base_url = "http://testindex"
    client = Client(base_url)
    client.httpClient = httpx.Client(transport=transport, base_url=base_url)

    def teardown() -> None:
        client.httpClient.close()

    return client, teardown
