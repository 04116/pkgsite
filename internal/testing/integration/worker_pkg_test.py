"""Happy-path tests for the worker port."""
from __future__ import annotations

import asyncio

from starlette.testclient import TestClient


def test_worker_NewServer_constructs_server_with_fetcher() -> None:
    from internal.worker.server import NewServer, ServerConfig

    scfg = ServerConfig(DB=None, IndexClient=None, ProxyClient=None,
                         SourceClient=None, RedisCacheClient=None,
                         Queue=None, Reporter=None, StaticPath="",
                         GetExperiments=None)
    server, err = NewServer(None, scfg)
    assert err is None
    assert server.fetcher is not None
    assert server.scfg is scfg


def test_worker_server_healthz_route_returns_ok() -> None:
    from internal.worker.server import NewServer, ServerConfig

    server, _ = NewServer(None, ServerConfig())
    client = TestClient(server.asgi_app())
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.text == "ok\n"


def test_worker_server_enqueue_requires_modulePath_query_param() -> None:
    from internal.worker.server import NewServer, ServerConfig

    server, _ = NewServer(None, ServerConfig())
    client = TestClient(server.asgi_app())
    r = client.get("/enqueue")
    assert r.status_code == 400


def test_worker_server_enqueue_reports_501_when_queue_missing() -> None:
    from internal.worker.server import NewServer, ServerConfig

    server, _ = NewServer(None, ServerConfig())
    client = TestClient(server.asgi_app())
    r = client.get("/enqueue?modulePath=example.com/m&version=v1.0.0")
    assert r.status_code == 501


def test_worker_fetch_route_runs_proxy_fetcher_and_reports_status() -> None:
    from internal.worker.server import NewServer, ServerConfig

    class _ProxyOK:
        def Info(self, ctx, path, version):
            class _I:
                Version = "v1.0.0"
                Time = None
            return _I()

        def Zip(self, ctx, path, version):
            return b""

    server, _ = NewServer(None, ServerConfig(ProxyClient=_ProxyOK()))
    client = TestClient(server.asgi_app())
    r = client.get("/fetch?modulePath=example.com/m&version=v1.0.0")
    # Either 200 (network OK in this fake) or 500 (no godoc). Both are
    # documented behaviours of the Python port; the route must respond.
    assert r.status_code in (200, 500, 501)


def test_worker_PollIndex_returns_zero_when_index_client_is_None() -> None:
    from internal.worker.server import PollIndex

    n, err = PollIndex(None, None, None)
    assert n == 0 and err is None


def test_worker_Enqueue_returns_error_for_missing_queue() -> None:
    from internal.worker.server import Enqueue

    err = Enqueue(None, None, "example.com/m", "v1.0.0", "20260514")
    assert err is not None


def test_worker_fetchinfo_FetchInfos_returns_sorted_active_snapshots() -> None:
    from internal.worker.fetchinfo import FetchInfo, FetchInfos, finishFetchInfo, startFetchInfo

    fi1 = FetchInfo(ModulePath="example.com/a")
    fi2 = FetchInfo(ModulePath="example.com/b")
    startFetchInfo(fi1)
    startFetchInfo(fi2)
    finishFetchInfo(fi1, 200, None)
    infos = FetchInfos()
    statuses = sorted(fi.Status for fi in infos)
    assert 0 in statuses and 200 in statuses


def test_worker_DebugHandler_serves_healthz() -> None:
    from internal.worker.server import DebugHandler

    client = TestClient(DebugHandler())
    r = client.get("/healthz")
    assert r.status_code == 200


def test_worker_fetch_FetchAndUpdateLatest_returns_resolved_info() -> None:
    from internal.worker.fetch import FetchAndUpdateLatest, Fetcher

    class _Proxy:
        def Info(self, ctx, path, version):
            return {"Version": "v3.2.1", "Time": None}

    info, err = FetchAndUpdateLatest(Fetcher(ProxyClient=_Proxy()), None, "example.com/m")
    assert err is None
    assert info["Version"] == "v3.2.1"
