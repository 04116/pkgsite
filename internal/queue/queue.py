"""Python port of internal/queue/queue.go.

Defines the ``Queue`` interface (Python ``Protocol``) and ``Options``
dataclass plus the constants used to thread queue parameters through
HTTP requests.
"""
from __future__ import annotations

import dataclasses
from typing import Any, Optional, Protocol, Tuple


@dataclasses.dataclass
class Options:
    DisableProxyFetch: bool = False
    Suffix: str = ""
    Source: str = ""


class Queue(Protocol):
    """Asynchronous fetch-task scheduling interface."""

    def ScheduleFetch(
        self, ctx: Any, modulePath: str, version: str, opts: Optional[Options]
    ) -> Tuple[bool, Optional[BaseException]]:
        ...


DisableProxyFetchParam = "proxyfetch"
DisableProxyFetchValue = "off"
SourceParam = "source"
SourceFrontendValue = "frontend"
SourceWorkerValue = "worker"
