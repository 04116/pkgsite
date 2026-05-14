"""Python port of internal/queue/pgqueue/queue.go.

Postgres-backed implementation of the ``Queue`` interface using the
``internal.database`` Python port.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional, Tuple

from internal import database as _db_pkg
from internal import log as _log
from internal.queue import queue as _queue


pollInterval = 5.0  # seconds, mirrors ``5 * time.Second``

ProcessFunc = Callable[[Any, str, str], Tuple[int, Optional[BaseException]]]


_createTableQuery = """
CREATE TABLE IF NOT EXISTS queue_tasks (
    id          BIGSERIAL PRIMARY KEY,
    task_name   TEXT UNIQUE NOT NULL,
    module_path TEXT NOT NULL,
    version     TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    started_at  TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_queue_tasks_started_created
ON queue_tasks (started_at, created_at);"""


_dequeueQuery = """
WITH next_task AS (
    SELECT id
    FROM queue_tasks
    WHERE started_at IS NULL
       OR started_at + INTERVAL '5 minutes' < NOW()
    ORDER BY created_at ASC
    LIMIT 1
    FOR UPDATE SKIP LOCKED
)
UPDATE queue_tasks
SET started_at = NOW()
WHERE id = (SELECT id FROM next_task)
RETURNING id, module_path, version, started_at"""


@dataclass
class Queue:
    """Implements the queue.Queue interface, backed by Postgres."""

    db: "_db_pkg.DB"

    def ScheduleFetch(self, ctx: Any, modulePath: str, version: str,
                      opts: Optional[_queue.Options]) -> Tuple[bool, Optional[BaseException]]:
        task_name = f"{modulePath}@{version}"
        if opts is not None and opts.Suffix:
            task_name += "-" + opts.Suffix
        n, err = self.db.Exec(
            ctx,
            "INSERT INTO queue_tasks (task_name, module_path, version) "
            "VALUES ($1, $2, $3) ON CONFLICT (task_name) DO NOTHING",
            task_name, modulePath, version,
        )
        if err is not None:
            return False, RuntimeError(f"pgqueue.ScheduleFetch({modulePath!r}, {version!r}): {err}")
        return n == 1, None

    def Poll(self, ctx: Any, workers: int, process_func: ProcessFunc,
              stop_event: Optional[threading.Event] = None) -> None:
        stop = stop_event or threading.Event()
        threads = []
        for _ in range(max(1, workers)):
            t = threading.Thread(target=self._worker_loop, args=(ctx, process_func, stop), daemon=True)
            t.start()
            threads.append(t)
        for t in threads:
            t.join()

    def _worker_loop(self, ctx: Any, process_func: ProcessFunc, stop: threading.Event) -> None:
        while not stop.is_set():
            time.sleep(pollInterval)
            self.claimAndProcess(ctx, process_func)

    def claimAndProcess(self, ctx: Any, process_func: ProcessFunc) -> None:
        rows, err = self.db.Query(ctx, _dequeueQuery)
        if err is not None:
            _log.Errorf(ctx, "pgqueue: dequeue: %v", err)
            return
        try:
            if not rows.Next():
                return
            row = rows.Values()
        finally:
            rows.Close()
        id_, module_path, version, started_at = row
        _log.Infof(ctx, "pgqueue: processing %s@%s (task %d)", module_path, version, id_)
        try:
            code, err = process_func(ctx, module_path, version)
        except BaseException as e:
            code, err = -1, e
        if err is not None:
            _log.Errorf(ctx, "pgqueue: processing %s@%s: status=%d err=%v",
                         module_path, version, code, err)
        _, derr = self.db.Exec(ctx,
            "DELETE FROM queue_tasks WHERE id = $1 AND started_at = $2",
            id_, started_at)
        if derr is not None:
            _log.Errorf(ctx, "pgqueue: deleting task %d: %v", id_, derr)


def New(ctx: Any, db: "_db_pkg.DB") -> Tuple[Optional[Queue], Optional[BaseException]]:
    _, err = db.Exec(ctx, _createTableQuery)
    if err is not None:
        return None, RuntimeError(f"pgqueue.New: creating table: {err}")
    return Queue(db=db), None
