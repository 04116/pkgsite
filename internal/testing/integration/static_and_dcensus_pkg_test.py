"""Happy-path tests for the Python ports of internal/static and internal/dcensus."""
from __future__ import annotations

import os
import tempfile

from internal import dcensus, static


def test_static_Config_defaults_to_unbundled_unwatched():
    cfg = static.Config(EntryPoint="/tmp")
    assert cfg.Bundle is False and cfg.Watch is False


def test_static_get_entry_collects_ts_and_skips_partials_and_tests():
    with tempfile.TemporaryDirectory() as d:
        for name in ("a.ts", "_b.ts", "c.test.ts", "d.css", "e.min.css"):
            with open(os.path.join(d, name), "w") as fh:
                fh.write("")
        files, err = static._get_entry(d, bundle=True)
        names = {os.path.basename(p) for p in files}
        assert err is None
        assert names == {"a.ts", "d.css"}


def test_static_get_entry_excludes_css_when_not_bundling():
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "a.ts"), "w") as fh:
            fh.write("")
        with open(os.path.join(d, "b.css"), "w") as fh:
            fh.write("")
        files, err = static._get_entry(d, bundle=False)
        assert err is None
        assert [os.path.basename(p) for p in files] == ["a.ts"]


def test_dcensus_NewRouter_uses_default_tagger_when_none_provided():
    r = dcensus.NewRouter(None)
    assert r.tagger("/foo/", None) == "foo"


def test_dcensus_Router_records_handlers_under_their_routes():
    r = dcensus.NewRouter(None)

    def handler(*_args, **_kw):
        return "ok"

    r.Handle("/x", handler)
    r.HandleFunc("/y", handler)
    routes = r.Routes()
    assert set(routes.keys()) == {"/x", "/y"}
    assert routes["/x"] is handler


def test_dcensus_MDur_returns_measurement_carrying_value():
    m = dcensus.MDur(dcensus.CodeWikiClickCount, 1.5)
    assert m.value == 1.5 and m.measure is dcensus.CodeWikiClickCount


def test_dcensus_Init_returns_none_with_no_views():
    assert dcensus.Init(None) is None


def test_dcensus_RecordWithTag_does_not_raise_on_default_logger():
    dcensus.RecordWithTag(None, dcensus.KeyStatus, "ok",
                          dcensus.MDur(dcensus.CodeWikiClickCount, 1))


def test_dcensus_RecordClick_does_not_raise_on_default_logger():
    dcensus.RecordClick(None, "https://x", "https://y", "m", "p")
