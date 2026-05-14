"""Aggregator for the ``internal.static`` package."""
from __future__ import annotations

from internal.static.config import Config
from internal.static.static import Build, _get_entry


__all__ = ["Build", "Config", "_get_entry"]
