"""Re-export from flash.py so callers can use ``from internal import cookie``."""
from internal.cookie.flash import (  # noqa: F401
    AlternativeModuleFlash,
    Base64Value,
    Extract,
    Set,
)
