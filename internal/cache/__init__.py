"""Re-export from cache.py so callers can use ``from internal import cache``."""
from internal.cache.cache import Cache, New, scanCount  # noqa: F401
