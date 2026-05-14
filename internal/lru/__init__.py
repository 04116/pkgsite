"""Re-export from lru.py so callers can use ``from internal import lru``."""
from internal.lru.lru import Cache, New  # noqa: F401
