"""Happy-path tests for leaf-package Python ports.

Each test name describes the specific behaviour under check (per the
"Naming should be specific, NEVER generic" project rule).
"""
from __future__ import annotations

import os

from internal import (
    auth,
    browser,
    cache,
    cookie,
    fuzzy,
    lru,
    memory,
    natural,
    poller,
    secrets,
    version,
    xcontext,
)


# ---- internal/lru -----------------------------------------------------------


def test_lru_get_returns_inserted_value() -> None:
    c = lru.New(2)
    c.Put("k", 7)
    val, ok = c.Get("k")
    assert ok is True and val == 7


def test_lru_evicts_least_recently_used_when_full() -> None:
    c = lru.New(2)
    c.Put("a", 1)
    c.Put("b", 2)
    c.Get("a")  # bump a so b is LRU
    c.Put("c", 3)
    val_b, ok_b = c.Get("b")
    val_a, ok_a = c.Get("a")
    assert ok_b is False and val_b is None
    assert ok_a is True and val_a == 1


# ---- internal/natural -------------------------------------------------------


def test_natural_compare_orders_uint_types_numerically() -> None:
    assert natural.Compare("uint8", "uint16") < 0
    assert natural.Compare("uint16", "uint32") < 0
    assert natural.Less("a1", "a10")


# ---- internal/version -------------------------------------------------------


def test_version_is_pseudo_recognises_pseudo_version() -> None:
    assert version.IsPseudo("v0.0.0-20191109021931-daa7c04131f5")
    assert not version.IsPseudo("v1.0.0")


def test_version_is_incompatible_detects_plus_incompatible() -> None:
    assert version.IsIncompatible("v2.0.0+incompatible")
    assert not version.IsIncompatible("v1.0.0")


def test_version_parse_type_release_for_simple_version() -> None:
    t, err = version.ParseType("v1.2.3")
    assert err is None and t == version.TypeRelease


def test_version_for_sorting_release_ends_with_tilde() -> None:
    assert version.ForSorting("v1.0.0").endswith("~")


def test_version_later_prefers_release_over_prerelease() -> None:
    assert version.Later("v1.0.0", "v1.0.0-rc1")


# ---- internal/fuzzy --------------------------------------------------------


def test_fuzzy_symbol_matcher_finds_substring_match() -> None:
    m = fuzzy.NewSymbolMatcher("foo")
    idx, score = m.Match(["example.com/foo/bar.Foo"])
    assert idx >= 0
    assert score > 0.0


def test_fuzzy_symbol_matcher_returns_minus_one_for_no_match() -> None:
    m = fuzzy.NewSymbolMatcher("zzzzzz")
    idx, score = m.Match(["example.com/foo"])
    assert idx == -1 and score == 0.0


# ---- internal/memory --------------------------------------------------------


def test_memory_format_uses_b_k_m_g_suffixes() -> None:
    assert memory.Format(0) == "0 B"
    assert memory.Format(2048).endswith(" K")
    assert memory.Format(2 * 1024 * 1024).endswith(" M")
    assert memory.Format(2 * 1024 * 1024 * 1024).endswith(" G")


# ---- internal/xcontext -----------------------------------------------------


def test_xcontext_detach_returns_no_deadline_no_error() -> None:
    dctx = xcontext.Detach(None)
    deadline, ok = dctx.Deadline()
    assert deadline is None and ok is False
    assert dctx.Done() is None
    assert dctx.Err() is None


# ---- internal/cookie -------------------------------------------------------


def test_cookie_base64_value_roundtrips_text() -> None:
    val, err = cookie.Base64Value("aGVsbG8=")
    assert err is None and val == "hello"


# ---- internal/secrets ------------------------------------------------------


def test_secrets_get_reads_value_from_env_proxy() -> None:
    os.environ["GOOGLE_CLOUD_PROJECT"] = "test-project"
    os.environ["GO_DISCOVERY_SECRET__MY_KEY"] = "topsecret"
    try:
        val, err = secrets.Get(None, "my-key")
        assert err is None
        assert val == "topsecret"
    finally:
        del os.environ["GO_DISCOVERY_SECRET__MY_KEY"]


# ---- internal/cache --------------------------------------------------------


class _FakeRedis:
    """Tiny in-memory shim that implements just the redis-py methods cache uses."""

    def __init__(self) -> None:
        self.store: dict[str, bytes] = {}

    def get(self, key: str):
        return self.store.get(key)

    def set(self, key: str, val, ex=None):
        self.store[key] = val if isinstance(val, bytes) else str(val).encode()

    def unlink(self, *keys):
        for k in keys:
            self.store.pop(k, None)

    def flushall(self):
        self.store.clear()

    def scan_iter(self, match: str, count: int):
        prefix = match.rstrip("*")
        for k in list(self.store.keys()):
            if k.startswith(prefix):
                yield k


def test_cache_put_then_get_returns_stored_bytes() -> None:
    import datetime
    c = cache.New(_FakeRedis())
    err = c.Put(None, "k", b"v", datetime.timedelta(seconds=10))
    assert err is None
    val, err = c.Get(None, "k")
    assert err is None and val == b"v"


def test_cache_get_returns_none_for_missing_key() -> None:
    c = cache.New(_FakeRedis())
    val, err = c.Get(None, "nope")
    assert err is None and val is None


# ---- internal/auth ----------------------------------------------------------


def test_auth_new_client_bearer_sets_authorization_header() -> None:
    client = auth.NewClientBearer("abc123")
    transport = client._transport
    assert isinstance(transport, auth.HeadersTransport)
    assert transport.Headers["Authorization"] == "Bearer abc123"


# ---- internal/poller --------------------------------------------------------


def test_poller_current_returns_initial_then_updated() -> None:
    state = {"v": 1}

    def getter(ctx):
        return state["v"], None

    errs: list[BaseException] = []
    p = poller.New("init", getter, errs.append)
    assert p.Current() == "init"
    p.Poll(None)
    assert p.Current() == 1
    assert errs == []


# ---- internal/browser -------------------------------------------------------


def test_browser_commands_returns_at_least_chrome_and_firefox() -> None:
    cmds = browser.Commands()
    flat = [argv[0] for argv in cmds]
    assert "chrome" in flat
    assert "firefox" in flat
