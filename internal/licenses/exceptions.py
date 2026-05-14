"""Python port of internal/licenses/exceptions.go."""
from __future__ import annotations

from typing import Dict


ignoreFiles: Dict[str, bool] = {
    "gioui.org COPYING": True,
}
