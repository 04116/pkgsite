"""Happy-path tests for additional ported middleware: iapheader, quota,
errorreporting, requests."""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, List, Optional

from internal import middleware


# ---- helpers --------------------------------------------------------------


def _scope(path: str = "/", headers: Optional[List[tuple]] = None) -> dict:
    return {
        "type": "http",
        "method": "GET",
        "path": path,
        "query_string": b"",
        "headers": headers or [],
    }


def _capture():
    sent: List[dict] = []

    async def send(message: dict) -> None:
        sent.append(message)

    return sent, send


async def _noop_app(scope, receive, send):
    await send({"type": "http.response.start", "status": 200,
                "headers": [(b"content-type", b"text/plain")]})
    await send({"type": "http.response.body", "body": b"ok"})


# ---- iapheader ------------------------------------------------------------


def test_ValidateIAPHeader_rejects_request_missing_token():
    wrapper = middleware.ValidateIAPHeader("aud")
    app = wrapper(_noop_app)
    sent, send = _capture()
    asyncio.run(app(_scope("/foo"), None, send))
    assert sent[0]["status"] == 401


def test_ValidateIAPHeader_allows_healthz_without_token():
    wrapper = middleware.ValidateIAPHeader("aud")
    app = wrapper(_noop_app)
    sent, send = _capture()
    asyncio.run(app(_scope("/healthz"), None, send))
    assert sent[0]["status"] == 200


def test_ValidateIAPHeader_allows_request_with_any_token():
    wrapper = middleware.ValidateIAPHeader("aud")
    app = wrapper(_noop_app)
    sent, send = _capture()
    asyncio.run(app(
        _scope("/foo", [(b"x-goog-iap-jwt-assertion", b"opaque-token")]),
        None, send,
    ))
    assert sent[0]["status"] == 200


# ---- quota ---------------------------------------------------------------


def test_quota_ipKey_zeroes_last_octet_for_ipv4():
    assert middleware.ipKey("203.0.113.5") == "203.0.113.0"


def test_quota_ipKey_returns_empty_for_unparseable_input():
    assert middleware.ipKey("not-an-ip") == ""


def test_quota_enforceQuota_returns_no_header_when_input_empty():
    blocked, reason = middleware.enforceQuota(None, None, 10, "", b"key")
    assert blocked is False and reason == "no header"


def test_quota_enforceQuota_returns_bad_header_when_ip_malformed():
    blocked, reason = middleware.enforceQuota(None, None, 10, "garbage,xx", b"k")
    assert blocked is False and reason == "bad header"


# ---- errorreporting ------------------------------------------------------


def test_ErrorReporting_does_not_call_reporter_on_success():
    @dataclass
    class _R:
        called: bool = False

        def Report(self, *_a, **_kw):
            self.called = True

    r = _R()
    app = middleware.ErrorReporting(r)(_noop_app)
    asyncio.run(app(_scope("/x"), None, _capture()[1]))
    assert not r.called


def test_ErrorReporting_calls_reporter_on_500_response():
    @dataclass
    class _R:
        called: bool = False

        def Report(self, *_a, **_kw):
            self.called = True

    async def boom(scope, receive, send):
        await send({"type": "http.response.start", "status": 500,
                    "headers": []})
        await send({"type": "http.response.body", "body": b"err"})

    r = _R()
    app = middleware.ErrorReporting(r)(boom)
    asyncio.run(app(_scope("/x"), None, _capture()[1]))
    assert r.called


# ---- requests ------------------------------------------------------------


def test_RequestInfo_registers_active_trace_during_request():
    seen: List[str] = []

    async def app(scope, receive, send):
        seen.extend(t for t in (scope.get("request_info").TraceID,))
        active = middleware.ActiveRequests()
        seen.append(f"active={len(active)}")
        await _noop_app(scope, receive, send)

    wrapped = middleware.RequestInfo()(app)
    asyncio.run(wrapped(
        _scope("/x", [(b"x-cloud-trace-context", b"trace-1")]),
        None, _capture()[1],
    ))
    assert seen[0] == "trace-1"
    assert seen[1] == "active=1"
    assert middleware.ActiveRequests() == []


def test_RequestForTraceID_returns_request_during_handler():
    captured: List[Any] = []

    async def app(scope, receive, send):
        captured.append(middleware.RequestForTraceID("trace-2"))
        await _noop_app(scope, receive, send)

    wrapped = middleware.RequestInfo()(app)
    asyncio.run(wrapped(
        _scope("/x", [(b"x-cloud-trace-context", b"trace-2")]),
        None, _capture()[1],
    ))
    assert captured[0] is not None and captured[0].TraceID == "trace-2"
