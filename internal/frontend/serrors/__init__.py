"""Aggregator for the ``internal.frontend.serrors`` package."""
from __future__ import annotations

from internal.frontend.serrors.serrors import (
    DatasourceNotSupportedError,
    ErrUnitNotFoundWithoutFetch,
    InvalidVersionError,
    ServerError,
)


__all__ = [
    "DatasourceNotSupportedError",
    "ErrUnitNotFoundWithoutFetch",
    "InvalidVersionError",
    "ServerError",
]
