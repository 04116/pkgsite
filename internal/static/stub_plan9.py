"""Python port of internal/static/stub_plan9.go.

Inactive on non-plan9 hosts; preserved for 1:1 file parity.
"""
from __future__ import annotations

from internal.static.config import Config


def Build_plan9(_config: Config) -> None:
    raise NotImplementedError("This functionality is not supported on plan9")
