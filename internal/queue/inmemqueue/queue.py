"""Python port of internal/queue/inmemqueue/queue.go.

In-memory ``Queue`` implementation using ``threading`` + ``queue.Queue`` and
a fixed-size worker pool. Mirrors Go's ``InMemory`` semantics for local
development.
"""
from __future__ import annotations

import dataclasses
import queue as _stdq
import threading
from typing import Any, Callable, List, Optional, Tuple

from internal import experiment as _experiment
from internal import log as _log
from internal.queue import queue as _queue


# A "Modver" stand-in: Go uses ``internal.Modver``; the Python port has a
# Modver dataclass under internal.* but importing it here would form a cycle.
# We just keep a (path, version) tuple internally.

InMemoryProcessFunc = Callable[[Any, str, str], Tuple[int, Optional[BaseException]]]


@dataclasses.dataclass
class InMemory:
    """In-process queue with a worker pool."""

    _q: "_stdq.Queue[Optional[Tuple[str, str]]]" = dataclasses.field(default_factory=_stdq.Queue)
    _workers: List[threading.Thread] = dataclasses.field(default_factory=list)
    _experiments: List[str] = dataclasses.field(default_factory=list)
    _shutdown: threading.Event = dataclasses.field(default_factory=threading.Event)

    def ScheduleFetch(self, ctx: Any, modulePath: str, version: str,
                       opts: Optional[_queue.Options]) -> Tuple[bool, Optional[BaseException]]:
        try:
            self._q.put((modulePath, version))
            return True, None
        except BaseException as e:
            return False, e

    def WaitForTesting(self, ctx: Any) -> None:
        for _ in self._workers:
            self._q.put(None)
        for w in self._workers:
            w.join()


def New(ctx: Any, worker_count: int, experiments: List[str],
        process_func: InMemoryProcessFunc) -> InMemory:
    q = InMemory(_experiments=list(experiments))

    def worker_loop() -> None:
        while True:
            item = q._q.get()
            if item is None:
                return
            mod, ver = item
            _log.Infof(ctx, "Fetch requested: %s@%s (workerCount = %d)", mod, ver, worker_count)
            fetch_ctx = _experiment.NewContext(ctx, *q._experiments)
            try:
                _, err = process_func(fetch_ctx, mod, ver)
                if err is not None:
                    _log.Error(fetch_ctx, err)
            except BaseException as e:
                _log.Error(fetch_ctx, e)

    for _ in range(max(1, worker_count)):
        t = threading.Thread(target=worker_loop, daemon=True)
        t.start()
        q._workers.append(t)
    return q
