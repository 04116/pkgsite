"""Python port of internal/database/logging.go.

Provides ``QueryLoggingDisabled`` (toggle), ``logQuery`` (returns a
``done(err)`` callback), and ``generateLoggingID``.
"""
from __future__ import annotations

import threading
import time
import unicodedata
from dataclasses import dataclass
from typing import Any, Callable, List, Optional

from internal import derrors as _derrors
from internal import log as _log


# Toggle for tests; not concurrency-safe (matches Go).
QueryLoggingDisabled: bool = False

_query_counter = 0
_query_counter_lock = threading.Lock()


@dataclass
class _QueryEndLogEntry:
    ID: str
    Query: str
    Args: str
    DurationSeconds: float
    Error: str = ""

    def __str__(self) -> str:
        base = f"id={self.ID} query={self.Query!r} args={self.Args!r} dur={self.DurationSeconds:.3f}s"
        if self.Error:
            return base + f" err={self.Error}"
        return base


def _is_space(ch: str) -> bool:
    return ch.isspace() or unicodedata.category(ch).startswith("Z")


def logQuery(ctx: Any, query: str, args: List[Any], instance_id: str,
             retryable: bool) -> Callable[[Optional[BaseException]], None]:
    """Log the start of a query and return a ``done(err)`` callback.

    Unlike Go's ``func(*error)``, the Python callback receives the error
    value directly (or ``None``).
    """
    if QueryLoggingDisabled:
        return lambda err: None

    maxlen = 300

    out: List[str] = []
    for c in query:
        if c == "\n":
            c = " "
        if not out or not _is_space(out[-1]) or not _is_space(c):
            out.append(c)
    cleaned = "".join(out)
    if len(cleaned) > maxlen:
        cleaned = cleaned[:maxlen] + "..."

    uid = generateLoggingID(instance_id)

    max_args = 20
    max_arg_len = 50
    arg_strings: List[str] = []
    args = list(args or [])
    for i, a in enumerate(args[:max_args]):
        s = repr(a) if not isinstance(a, str) else a
        if len(s) > max_arg_len:
            s = s[:max_arg_len] + "..."
        arg_strings.append(s)
    if len(args) > max_args:
        arg_strings.append("...")
    arg_string = ", ".join(arg_strings)

    _log.Debugf(ctx, "%s %s args=%s", uid, cleaned, arg_string)
    start = time.monotonic()

    def done(err: Optional[BaseException]) -> None:
        dur = time.monotonic() - start
        entry = _QueryEndLogEntry(
            ID=uid,
            Query=cleaned,
            Args=arg_string,
            DurationSeconds=dur,
        )
        if err is None:
            _log.Debug(ctx, str(entry))
            return

        entry.Error = str(err)
        msg = entry.Error
        # Hide noisy cancellation errors at debug level (mirrors Go).
        is_canceled = "context canceled" in msg or "canceling statement due to user request" in msg
        from internal.database.database import isSerializationFailure
        if is_canceled or (retryable and isSerializationFailure(err)):
            _log.Debug(ctx, str(entry))
        else:
            _log.Error(ctx, str(entry))

    return done


def logTransaction(db: Any, ctx: Any) -> Callable[[Optional[BaseException]], None]:
    """Mirror of ``DB.logTransaction``."""
    if QueryLoggingDisabled:
        return lambda err: None
    uid = generateLoggingID(getattr(db, "instanceID", "local"))
    iso = getattr(db, "_tx_iso", "DEFAULT") or "DEFAULT"
    _log.Debugf(ctx, "%s transaction (isolation %s) started", uid, iso)
    start = time.monotonic()

    def done(err: Optional[BaseException]) -> None:
        _log.Debugf(ctx, "%s transaction (isolation %s) finished in %s with error %v",
                     uid, iso, time.monotonic() - start, err)

    return done


def generateLoggingID(instance_id: str) -> str:
    global _query_counter
    if not instance_id:
        instance_id = "local"
    elif len(instance_id) > 8:
        instance_id = instance_id[-4:]
    with _query_counter_lock:
        _query_counter += 1
        n = _query_counter
    return f"{instance_id}-{n}"
