"""Python port of internal/static/config.go."""
from __future__ import annotations

import dataclasses


@dataclasses.dataclass
class Config:
    EntryPoint: str = ""
    Bundle: bool = False
    Watch: bool = False
