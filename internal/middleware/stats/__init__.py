"""Re-export from stats.py so callers can use ``from internal.middleware import stats``."""
from internal.middleware.stats.stats import (  # noqa: F401
    Elapsed,
    PageStats,
    Stats,
)
