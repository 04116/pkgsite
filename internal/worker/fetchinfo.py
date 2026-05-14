"""Python port of internal/worker/fetchinfo.go.

Tracks fetches in progress and provides a snapshot for the worker
home page.
"""
from __future__ import annotations

import copy
import dataclasses
import datetime
import threading
from typing import Any, List, Optional


_DEFAULT_TIME = datetime.datetime.fromtimestamp(0)


@dataclasses.dataclass
class FetchInfo:
    RequestInfo: Any = None
    ModulePath: str = ""
    Version: str = ""
    ZipSize: int = 0
    Start: datetime.datetime = dataclasses.field(default_factory=lambda: _DEFAULT_TIME)
    Finish: datetime.datetime = dataclasses.field(default_factory=lambda: _DEFAULT_TIME)
    Status: int = 0
    Error: Optional[BaseException] = None


_lock = threading.Lock()
_active: "dict[int, FetchInfo]" = {}


def startFetchInfo(fi: FetchInfo) -> None:
    with _lock:
        _active[id(fi)] = fi


def finishFetchInfo(fi: FetchInfo, status: int, err: Optional[BaseException]) -> None:
    with _lock:
        fi.Finish = datetime.datetime.now()
        fi.Status = status
        fi.Error = err


def FetchInfos() -> List[FetchInfo]:
    with _lock:
        snapshot = [copy.copy(fi) for fi in _active.values()]
    snapshot.sort(key=lambda fi: (0 if fi.Status == 0 else 1, fi.Start))
    return snapshot


def _prune(linger_seconds: float = 60.0) -> None:
    cutoff = datetime.datetime.now() - datetime.timedelta(seconds=linger_seconds)
    with _lock:
        for key in list(_active.keys()):
            fi = _active[key]
            if fi.Finish != _DEFAULT_TIME and fi.Finish < cutoff:
                del _active[key]


__all__ = [
    "FetchInfo",
    "FetchInfos",
    "startFetchInfo",
    "finishFetchInfo",
]
