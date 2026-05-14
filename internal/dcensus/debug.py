"""Python port of internal/dcensus/debug.go.

The Go file wraps an OpenCensus trace exporter to log span data when
exporting fails. There is no equivalent runtime piping in the Python
port, so the helpers are provided as no-op stubs that match the Go
surface for callers.
"""
from __future__ import annotations

import io
import threading
from typing import Any, Dict, Optional

from internal import log as _log


class _debugTraceExporter:
    def __init__(self) -> None:
        self.exp: Any = None
        self._mu = threading.Lock()
        self.err: Optional[BaseException] = None

    def onError(self, err: BaseException) -> None:
        _log.Debugf(None, "trace exporter: onError called with %v", err)
        self.err = err

    def ExportSpan(self, s: Any) -> None:
        with self._mu:
            if self.exp is not None and hasattr(self.exp, "ExportSpan"):
                self.exp.ExportSpan(s)
            err = self.err
            self.err = None
        if err is not None:
            _log.Warningf(None, "trace exporter: %v", err)
            _log.Debugf(None, "trace exporter SpanData:\n%s", dumpSpanData(s))


def dumpSpanData(s: Any) -> str:
    buf = io.StringIO()
    name = getattr(s, "Name", "")
    buf.write(f'Name: "{name}"\n')
    dumpAttributes(buf, getattr(s, "Attributes", {}) or {})
    for a in getattr(s, "Annotations", []) or []:
        buf.write(f'  annotation: "{getattr(a, "Message", "")}"\n')
        dumpAttributes(buf, getattr(a, "Attributes", {}) or {})
    status_msg = getattr(getattr(s, "Status", None), "Message", "")
    buf.write(f'Status.Message: "{status_msg}"\n')
    buf.write("link attrs:\n")
    for link in getattr(s, "Links", []) or []:
        dumpAttributes(buf, getattr(link, "Attributes", {}) or {})
    return buf.getvalue()


def dumpAttributes(w: io.StringIO, m: Dict[str, Any]) -> None:
    for k, v in m.items():
        w.write(f'  "{k}": {v!r}\n')
