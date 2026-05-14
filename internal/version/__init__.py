"""Re-export from version.py so callers can use ``from internal import version``."""
from internal.version.version import (  # noqa: F401
    ForSorting,
    HasGoModFunc,
    IsIncompatible,
    IsPseudo,
    Latest,
    LatestOf,
    LatestVersion,
    Later,
    Main,
    Master,
    ParseType,
    RemoveIf,
    TypePrerelease,
    TypePseudo,
    TypeRelease,
)
