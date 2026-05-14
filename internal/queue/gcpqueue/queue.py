"""Python port of internal/queue/gcpqueue/queue.go.

The Go implementation depends on the Google Cloud Tasks v2 client and gRPC
stack, which is well outside the scope of a local-first port. We expose the
public surface (``New``, ``newGCP``, ``newTaskID``, ``maxCloudTasksTimeout``)
with a working ``newTaskID`` (pure function — easy to validate) and a
``NotImplementedError``-raising ``New`` so the rest of the codebase still
type-checks.
"""
from __future__ import annotations

import datetime
import zlib
from dataclasses import dataclass
from typing import Any, Optional, Tuple

from internal import config as _config
from internal.queue import queue as _queue


maxCloudTasksTimeout = datetime.timedelta(minutes=30)
_MAX_UINT16 = 0xFFFF


@dataclass
class _GCP:
    """Internal GCP-backed Queue stub (no live gcloud client)."""

    queue_name: str = ""
    queue_url: str = ""
    project_id: str = ""

    def ScheduleFetch(self, ctx: Any, modulePath: str, version: str,
                      opts: Optional[_queue.Options]) -> Tuple[bool, Optional[BaseException]]:
        return False, NotImplementedError(
            "gcpqueue.ScheduleFetch requires the cloudtasks client which is not ported"
        )


def New(ctx: Any, cfg: "_config.Config", queue_name: str,
        num_workers: int) -> Tuple[Optional[Any], Optional[BaseException]]:
    return None, NotImplementedError(
        "gcpqueue.New requires the cloudtasks client which is not ported"
    )


def newGCP(cfg: "_config.Config", client: Any, queue_id: str) -> Tuple[Optional[_GCP], Optional[BaseException]]:
    if not queue_id:
        return None, ValueError("empty queueID")
    if not getattr(cfg, "ProjectID", ""):
        return None, ValueError("empty ProjectID")
    if not getattr(cfg, "LocationID", ""):
        return None, ValueError("empty LocationID")
    if not getattr(cfg, "QueueURL", ""):
        return None, ValueError("empty QueueURL")
    if not getattr(cfg, "ServiceAccount", ""):
        return None, ValueError("empty ServiceAccount")
    if not getattr(cfg, "QueueAudience", ""):
        return None, ValueError("empty QueueAudience")
    return _GCP(
        queue_name=f"projects/{cfg.ProjectID}/locations/{cfg.LocationID}/queues/{queue_id}",
        queue_url=cfg.QueueURL,
        project_id=cfg.ProjectID,
    ), None


def newTaskID(modulePath: str, version: str) -> str:
    """Build a deterministic task ID matching Go's ``newTaskID`` format."""
    mv = f"{modulePath}@{version}"
    # Match Go's hash/fnv FNV-1, 32-bit, mod MaxUint16.
    hasher_value = _fnv1_32(mv.encode())
    hash_prefix = hasher_value % _MAX_UINT16
    chunks = []
    for ch in mv:
        if ch.isascii() and (ch.isalnum() or ch == "-"):
            chunks.append(ch)
        elif ch == "_":
            chunks.append("__")
        elif ch == "/":
            chunks.append("_-")
        elif ch == "@":
            chunks.append("_v")
        elif ch == ".":
            chunks.append("_o")
        else:
            chunks.append(f"_{ord(ch):04x}")
    return f"{hash_prefix:04x}-" + "".join(chunks)


def _fnv1_32(data: bytes) -> int:
    """FNV-1 32-bit hash (matches Go's hash/fnv.New32)."""
    hash_value = 0x811C9DC5
    for byte in data:
        hash_value = (hash_value * 0x01000193) & 0xFFFFFFFF
        hash_value ^= byte
    return hash_value
