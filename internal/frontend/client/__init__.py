"""Aggregator for the ``internal.frontend.client`` package."""
from __future__ import annotations

from internal.frontend.client.client import (
    Client,
    GetVersions,
    New,
    Search,
)

__all__ = ["Client", "GetVersions", "New", "Search"]
